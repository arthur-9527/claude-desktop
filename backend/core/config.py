"""
Task Agent 配置管理

从 .claude/settings.json 和环境变量读取配置。
完全参考 Claude Code 的配置结构。
"""

import json
import os
import importlib
from pathlib import Path
from typing import Optional, List, Dict, Any, Callable
from dataclasses import dataclass, field

from loguru import logger


# ===== MCP 服务注册表 =====
# 格式: { mcp_name: (module_path, factory_function_name) }
_MCP_SERVER_REGISTRY: Dict[str, tuple] = {
    "skills":         ("skill_tools",         "create_skills_mcp_server"),
    "context_memory": ("context_memory",      "create_context_memory_server"),
    "user_prefs":     ("user_prefs",          "create_user_prefs_server"),
    "session_tools":  ("session_tools",       "create_session_mcp_server"),
    "desktop":        ("desktop_tools",       "create_desktop_mcp_server"),
    "image":          ("image_tools",         "create_image_mcp_server"),
    "skill_creator":  ("skill_creator_tools", "create_skill_creator_server"),
}


def _inject_mcp_servers(mcp_servers: Dict[str, Any]) -> None:
    """注册模式：自动注入所有内置 MCP 服务
    
    遍历 _MCP_SERVER_REGISTRY，动态导入工厂函数并创建服务器。
    新增加 MCP 服务只需在注册表中添加一条记录即可。
    """
    for name, (module_name, factory_name) in _MCP_SERVER_REGISTRY.items():
        try:
            mod = importlib.import_module(f".tools.{module_name}", package="backend")
            factory = getattr(mod, factory_name)
            server = factory()
            if server:
                mcp_servers[name] = server
                logger.debug(f"[Config] {name} MCP 已注册")
        except Exception as e:
            logger.warning(f"[Config] {name} MCP 注入失败: {e}")


@dataclass
class TaskAgentConfig:
    """Task Agent 配置
    
    配置优先级：
    1. 环境变量（最高）
    2. .claude/settings.json
    3. 默认值
    """
    
    # ===== 基础配置 =====
    enabled: bool = True
    
    # ===== API 配置 =====
    api_key: str = ""               # ANTHROPIC_API_KEY (x-api-key header)
    auth_token: str = ""            # ANTHROPIC_AUTH_TOKEN
    base_url: str = ""              # 自定义 API 端点
    
    # ===== 模型配置 =====
    model: str = ""                 # 模型名（空则用 SDK 默认）
    max_turns: int = 30             # 最大 agent 循环轮数
    timeout: float = 300.0          # 单任务超时（秒）
    effort: str = "medium"          # low / medium / high / max
    
    # ===== 权限配置 =====
    permission_mode: str = "acceptEdits"  # 权限模式
    
    # ===== 工具配置 =====
    allowed_tools: List[str] = field(default_factory=list)
    
    # ===== 文件系统配置 =====
    setting_sources: List[str] = field(default_factory=lambda: ["project"])
    cwd: str = ""
    
    # ===== MCP 服务器配置 =====
    mcp_servers: Dict[str, Any] = field(default_factory=dict)
    
    # ===== 系统提示 =====
    system_prompt: str = ""
    
    # ===== 会话配置 =====
    session_idle_timeout: float = 1800.0
    max_sessions: int = 100
    
    # ===== 路径配置 =====
    claude_dir: str = ""
    
    # ===== 审批配置 =====
    auto_approve_tools: bool = False
    approval_timeout: float = 60.0

    # ===== Skills 配置 =====
    skills_config: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        """初始化后加载配置"""
        if not self.claude_dir:
            self.claude_dir = self._detect_claude_dir()
        self._bootstrap_settings()
        self._load_from_settings_file()
        self._load_from_env()
    
    def _bootstrap_settings(self) -> None:
        """如果 settings.json 不存在，从 settings_default.json 复制模板"""
        settings_path = self.settings_file_path
        if not settings_path.exists():
            default_path = settings_path.parent / "settings_default.json"
            if default_path.exists():
                import shutil
                shutil.copy2(default_path, settings_path)
                logger.info(f"[Config] 从模板创建 settings.json: {default_path}")
    
    def _detect_claude_dir(self) -> str:
        """获取 .claude 目录"""
        env_dir = os.getenv("CLAUDE_CONFIG_DIR")
        if env_dir:
            return env_dir
        # config.py 在 backend/core/ 下，需上溯两级到 backend/.claude/
        backend_claude = Path(__file__).parent.parent / ".claude"
        return str(backend_claude)
    
    def _load_from_env(self) -> None:
        """从环境变量加载配置"""
        if os.getenv("ANTHROPIC_API_KEY"):
            self.api_key = os.getenv("ANTHROPIC_API_KEY")
        if os.getenv("ANTHROPIC_AUTH_TOKEN"):
            self.auth_token = os.getenv("ANTHROPIC_AUTH_TOKEN")
        if os.getenv("ANTHROPIC_BASE_URL"):
            self.base_url = os.getenv("ANTHROPIC_BASE_URL")
        
        if os.getenv("TASK_AGENT_ENABLED"):
            self.enabled = os.getenv("TASK_AGENT_ENABLED", "true").lower() in ("true", "1", "yes")
        if os.getenv("TASK_AGENT_MODEL"):
            self.model = os.getenv("TASK_AGENT_MODEL")
        if os.getenv("TASK_AGENT_MAX_TURNS"):
            self.max_turns = int(os.getenv("TASK_AGENT_MAX_TURNS"))
        if os.getenv("TASK_AGENT_TIMEOUT"):
            self.timeout = float(os.getenv("TASK_AGENT_TIMEOUT"))
        if os.getenv("TASK_AGENT_EFFORT"):
            self.effort = os.getenv("TASK_AGENT_EFFORT")
        if os.getenv("TASK_AGENT_PERMISSION_MODE"):
            self.permission_mode = os.getenv("TASK_AGENT_PERMISSION_MODE")
        if os.getenv("TASK_AGENT_CWD"):
            self.cwd = os.getenv("TASK_AGENT_CWD")
        if os.getenv("TASK_AGENT_AUTO_APPROVE"):
            self.auto_approve_tools = os.getenv("TASK_AGENT_AUTO_APPROVE", "false").lower() in ("true", "1", "yes")
    
    def _load_from_settings_file(self) -> None:
        """从 .claude/settings.json 加载配置"""
        settings_path = Path(self.claude_dir) / "settings.json"
        
        if not settings_path.exists():
            return
        
        try:
            settings = json.loads(settings_path.read_text())
            
            env_settings = settings.get("env", {})
            if env_settings:
                if env_settings.get("ANTHROPIC_API_KEY"):
                    self.api_key = env_settings["ANTHROPIC_API_KEY"]
                if env_settings.get("ANTHROPIC_AUTH_TOKEN"):
                    self.auth_token = env_settings["ANTHROPIC_AUTH_TOKEN"]
                if env_settings.get("ANTHROPIC_BASE_URL"):
                    self.base_url = env_settings["ANTHROPIC_BASE_URL"]
                if env_settings.get("ANTHROPIC_MODEL"):
                    self.model = env_settings["ANTHROPIC_MODEL"]
            
            agent_settings = settings.get("taskAgent", {})
            
            if agent_settings.get("enabled") is not None:
                self.enabled = agent_settings["enabled"]
            if agent_settings.get("model"):
                self.model = agent_settings["model"]
            if agent_settings.get("maxTurns"):
                self.max_turns = agent_settings["maxTurns"]
            if agent_settings.get("timeout"):
                self.timeout = float(agent_settings["timeout"])
            if agent_settings.get("effort"):
                self.effort = agent_settings["effort"]
            if agent_settings.get("permissionMode"):
                self.permission_mode = agent_settings["permissionMode"]
            if agent_settings.get("allowedTools"):
                self.allowed_tools = agent_settings["allowedTools"]
            if agent_settings.get("settingSources"):
                self.setting_sources = agent_settings["settingSources"]
            if agent_settings.get("cwd"):
                self.cwd = agent_settings["cwd"]
            if agent_settings.get("systemPrompt"):
                self.system_prompt = agent_settings["systemPrompt"]
            if agent_settings.get("mcpServers"):
                self.mcp_servers = agent_settings["mcpServers"]
            if agent_settings.get("sessionIdleTimeout"):
                self.session_idle_timeout = float(agent_settings["sessionIdleTimeout"])
            if agent_settings.get("autoApproveTools") is not None:
                self.auto_approve_tools = agent_settings["autoApproveTools"]
            
            if agent_settings.get("skillsConfig") is not None:
                self.skills_config = agent_settings["skillsConfig"]
                
        except (json.JSONDecodeError, IOError):
            pass
    
    # ===== 路径属性 =====
    
    @property
    def claude_dir_path(self) -> Path:
        return Path(self.claude_dir)
    
    @property
    def skills_dir_path(self) -> Path:
        return self.claude_dir_path / "skills"
    
    @property
    def settings_file_path(self) -> Path:
        return self.claude_dir_path / "settings.json"
    
    @property
    def persona_file_path(self) -> Path:
        return self.claude_dir_path / "persona.md"
    
    @property
    def preferences_file_path(self) -> Path:
        return self.claude_dir_path / "preferences.md"
    
    @staticmethod
    def _read_md_body(path: Path) -> str:
        if not path.exists():
            return ""
        try:
            content = path.read_text(encoding="utf-8")
        except Exception:
            return ""
        
        if content.startswith("---"):
            end_idx = content.find("---", 3)
            if end_idx != -1:
                return content[end_idx + 3:].strip()
        return content.strip()
    
    def _load_persona_prompt(self) -> str:
        return self._read_md_body(self.persona_file_path)
    
    def _load_preferences_prompt(self) -> str:
        return self._read_md_body(self.preferences_file_path)
    
    @property
    def effective_cwd(self) -> str:
        return self.cwd or str(self.claude_dir_path.parent)
    
    # ===== SDK Options 构建 =====
    
    def to_sdk_options(
        self,
        can_use_tool: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """转换为 SDK ClaudeAgentOptions 参数"""
        options: Dict[str, Any] = {
            "max_turns": self.max_turns,
            "permission_mode": self.permission_mode,
            "setting_sources": self.setting_sources,
            "allowed_tools": list(self.allowed_tools),
            "effort": self.effort,
            "cwd": self.effective_cwd,
        }
        
        if self.model:
            options["model"] = self.model
        
        # MCP 服务器（注册模式：自动注入所有内置 MCP 服务）
        mcp_servers = dict(self.mcp_servers) if self.mcp_servers else {}
        _inject_mcp_servers(mcp_servers)
        
        if mcp_servers:
            options["mcp_servers"] = mcp_servers

        if can_use_tool:
            options["can_use_tool"] = can_use_tool

        # 系统提示
        prompt_parts = []
        if self.system_prompt:
            prompt_parts.append(self.system_prompt)
        
        persona_prompt = self._load_persona_prompt()
        if persona_prompt:
            prompt_parts.append(persona_prompt)
        
        preferences_prompt = self._load_preferences_prompt()
        if preferences_prompt:
            prompt_parts.append(preferences_prompt)
        
        try:
            from backend.services.skill_manager import get_skill_manager_safe, init_skill_manager
            manager = get_skill_manager_safe()
            if not manager:
                manager = init_skill_manager(
                    skills_dir=self.skills_dir_path,
                    config_dir=self.claude_dir_path,
                )
            skills_prompt = manager.build_skills_prompt()
            if skills_prompt:
                prompt_parts.append(skills_prompt)
        except Exception as e:
            logger.warning(f"[Config] Skills 提示词注入失败: {e}")
        
        try:
            model_capability_prompt = self._build_model_capability_prompt()
            if model_capability_prompt:
                prompt_parts.append(model_capability_prompt)
        except Exception as e:
            logger.warning(f"[Config] 模型能力提示词注入失败: {e}")
        
        if prompt_parts:
            options["system_prompt"] = {
                "type": "preset",
                "preset": "claude_code",
                "append": "\n\n".join(prompt_parts),
                "exclude_dynamic_sections": True,
            }
        
        return options
    
    def _build_model_capability_prompt(self) -> str:
        """构建图片处理提示词"""
        model_name = self.model
        if not model_name:
            return ""

        vision = None
        try:
            from backend.services.model_capabilities import ModelCapabilities
            cap = ModelCapabilities.get(model_name)
            if cap:
                vision = cap.get("vision")
        except Exception:
            pass

        lines = ["\n## Image Handling\n"]
        lines.append("- User-uploaded images and screenshots are cached with an **image_id**.")
        lines.append("- Use `read_image(image_id)` to retrieve the image.")
        lines.append("- Return format: `{\"image_id\": str, \"resolution\": str, \"width\": int, \"height\": int, \"image_type\": str, \"size_kb\": float, \"file_path\": str}`")
        lines.append("- **Do not ask the user to describe images** -- always call `read_image` first.")
        lines.append("")
        if vision is True:
            lines.append("**Your model supports multimodal (vision) input.**")
            lines.append("- Call `read_image(image_id)` to get the file path and read it directly.")
            lines.append("")
        elif vision is False:
            lines.append("**Your model does NOT support vision input.**")
            lines.append("- Call `read_image(image_id)` to get the file path, then use the vision service if available.")
            lines.append("")
        else:
            lines.append("**Vision capability is unknown. Call `read_image(image_id)` to check.**")
            lines.append("")

        return "\n".join(lines)
    
    def setup_env(self) -> None:
        """设置环境变量（供 SDK 读取）"""
        os.environ["CLAUDE_CONFIG_DIR"] = str(self.claude_dir_path.absolute())
        
        try:
            from backend.tools.user_prefs import init_prefs
            init_prefs()
        except Exception as e:
            logger.warning(f"[Config] 用户偏好初始化失败: {e}")
        
        try:
            from backend.tools.skill_creator_tools import init_skill_creator
            init_skill_creator(str(self.skills_dir_path))
        except Exception as e:
            logger.warning(f"[Config] Skill Creator 初始化失败: {e}")
        
        if self.auth_token:
            os.environ["ANTHROPIC_AUTH_TOKEN"] = self.auth_token
        elif self.api_key:
            os.environ["ANTHROPIC_API_KEY"] = self.api_key
        
        if self.base_url:
            os.environ["ANTHROPIC_BASE_URL"] = self.base_url


# ===== 全局配置实例 =====
_config: Optional[TaskAgentConfig] = None


def get_config() -> TaskAgentConfig:
    global _config
    if _config is None:
        _config = TaskAgentConfig()
    return _config


def reload_config() -> TaskAgentConfig:
    global _config
    _config = TaskAgentConfig()
    return _config


def set_config(config: TaskAgentConfig) -> None:
    global _config
    _config = config