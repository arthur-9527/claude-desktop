"""
Task Agent 配置管理

从 .claude/settings.json 和环境变量读取配置。
完全参考 Claude Code 的配置结构。
"""

import json
import os
from pathlib import Path
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field

from loguru import logger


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
    # 默认空列表 = 所有工具都需要经过 can_use_tool 回调审批
    # 用户可在 settings.json 中配置 allowedTools 来豁免某些常用工具
    allowed_tools: List[str] = field(default_factory=list)
    
    # ===== 文件系统配置 =====
    # 配置源: user, project, local（逗号分隔）
    setting_sources: List[str] = field(default_factory=lambda: ["project"])
    
    # 工作目录（skills 发现路径）
    cwd: str = ""
    
    # ===== MCP 服务器配置 =====
    mcp_servers: Dict[str, Any] = field(default_factory=dict)
    
    # ===== 系统提示 =====
    system_prompt: str = ""         # 额外系统提示（追加到 preset 后）
    
    # ===== 会话配置 =====
    session_idle_timeout: float = 1800.0  # 会话空闲超时（秒）
    max_sessions: int = 100         # 最大会话数
    
    # ===== 路径配置 =====
    claude_dir: str = ""            # Claude Code 配置目录（空则自动检测）
    
    # ===== 审批配置 =====
    auto_approve_tools: bool = False  # 自动批准工具调用
    approval_timeout: float = 60.0     # 审批超时（秒）

    # ===== Skills 配置 =====
    skills_config: Dict[str, Any] = field(default_factory=dict)  # skills 启用/禁用/参数配置
    
    def __post_init__(self):
        """初始化后加载配置"""
        # 自动检测 .claude 目录
        if not self.claude_dir:
            self.claude_dir = self._detect_claude_dir()
        self._bootstrap_settings()       # 首次运行从模板创建 settings.json
        self._load_from_settings_file()  # 先加载配置文件（包含 env）
        self._load_from_env()            # 环境变量优先级最高
    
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
        """获取 .claude 目录
        
        优先级：
        1. 环境变量 CLAUDE_CONFIG_DIR（打包后由 Electron 注入）
        2. backend/.claude（开发环境 / PyInstaller 内部回退）
        """
        env_dir = os.getenv("CLAUDE_CONFIG_DIR")
        if env_dir:
            env_path = Path(env_dir)
            logger.info(f"[Config] 使用环境变量 CLAUDE_CONFIG_DIR: {env_dir}")
            logger.info(f"[Config]   - 路径是否存在: {env_path.exists()}")
            logger.info(f"[Config]   - 是否为目录: {env_path.is_dir() if env_path.exists() else 'N/A'}")
            # 列出目录内容
            if env_path.exists() and env_path.is_dir():
                try:
                    items = list(env_path.iterdir())
                    logger.info(f"[Config]   - 目录内容({len(items)}项): {[i.name for i in items[:20]]}")
                except Exception as e:
                    logger.error(f"[Config]   - 无法列出目录: {e}")
            return env_dir
        
        # 回退到 backend/.claude
        backend_claude = Path(__file__).parent / ".claude"
        abs_path = backend_claude.absolute()
        logger.info(f"[Config] 配置目录（回退）: {abs_path}")
        logger.info(f"[Config]   - 路径是否存在: {abs_path.exists()}")
        logger.info(f"[Config]   - __file__: {__file__}")
        if abs_path.exists() and abs_path.is_dir():
            try:
                items = list(abs_path.iterdir())
                logger.info(f"[Config]   - 目录内容({len(items)}项): {[i.name for i in items[:20]]}")
            except Exception as e:
                logger.error(f"[Config]   - 无法列出目录: {e}")
        return str(backend_claude)
    
    def _load_from_env(self) -> None:
        """从环境变量加载配置"""
        # API 配置
        if os.getenv("ANTHROPIC_API_KEY"):
            self.api_key = os.getenv("ANTHROPIC_API_KEY")
        if os.getenv("ANTHROPIC_AUTH_TOKEN"):
            self.auth_token = os.getenv("ANTHROPIC_AUTH_TOKEN")
        if os.getenv("ANTHROPIC_BASE_URL"):
            self.base_url = os.getenv("ANTHROPIC_BASE_URL")
        
        # Task Agent 专用环境变量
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
            
            # 读取 env 配置段（Claude Code 格式）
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
            
            # 读取 taskAgent 配置段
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
            
            # 读取 skillsConfig（SkillManager 统一管理）
            if agent_settings.get("skillsConfig") is not None:
                self.skills_config = agent_settings["skillsConfig"]
                
        except (json.JSONDecodeError, IOError) as e:
            # 配置文件解析失败，使用默认值
            pass
    
    # ===== 路径属性 =====
    
    @property
    def claude_dir_path(self) -> Path:
        """Claude 配置目录路径"""
        return Path(self.claude_dir)
    
    @property
    def skills_dir_path(self) -> Path:
        """Skills 目录路径"""
        return self.claude_dir_path / "skills"
    
    @property
    def settings_file_path(self) -> Path:
        """settings.json 路径"""
        return self.claude_dir_path / "settings.json"
    
    @property
    def persona_file_path(self) -> Path:
        """persona.md 角色定义文件路径"""
        return self.claude_dir_path / "persona.md"
    
    @property
    def preferences_file_path(self) -> Path:
        """preferences.md 用户喜好文件路径"""
        return self.claude_dir_path / "preferences.md"
    
    @staticmethod
    def _read_md_body(path: Path) -> str:
        """读取 Markdown 文件的正文部分（跳过 YAML frontmatter）
        
        如果文件不存在或读取失败，返回空字符串。
        """
        if not path.exists():
            return ""
        try:
            content = path.read_text(encoding="utf-8")
        except Exception:
            return ""
        
        # 跳过 YAML frontmatter（--- ... ---）
        if content.startswith("---"):
            end_idx = content.find("---", 3)
            if end_idx != -1:
                return content[end_idx + 3:].strip()
        return content.strip()
    
    def _load_persona_prompt(self) -> str:
        """加载 persona.md 角色提示词"""
        return self._read_md_body(self.persona_file_path)
    
    def _load_preferences_prompt(self) -> str:
        """加载 preferences.md 用户喜好提示词"""
        return self._read_md_body(self.preferences_file_path)
    
    @property
    def effective_cwd(self) -> str:
        """有效工作目录 - 使用 CLAUDE_CONFIG_DIR 的父目录
        
        SDK 的 list_sessions / get_session_messages 等函数需要 directory 参数
        来定位 session 文件所在的 project 子目录。指向 claude_dir 的父目录确保
        与 CLAUDE_CONFIG_DIR (.claude/) 同级，SDK 能正确找到 sessions/ 目录。
        """
        return self.cwd or str(self.claude_dir_path.parent)
    
    # ===== SDK Options 构建 =====
    
    def to_sdk_options(
        self,
        can_use_tool: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """转换为 SDK ClaudeAgentOptions 参数

        Args:
            can_use_tool: SDK can_use_tool 回调（由 WebSocketHook 提供，
                          用于处理 CLI 评估为 "ask" 的权限请求）
        """
        options: Dict[str, Any] = {
            "max_turns": self.max_turns,
            "permission_mode": self.permission_mode,
            "setting_sources": self.setting_sources,
            "allowed_tools": list(self.allowed_tools),
            "effort": self.effort,
            "cwd": self.effective_cwd,
        }
        
        # 模型
        if self.model:
            options["model"] = self.model
        
        # MCP 服务器
        mcp_servers = dict(self.mcp_servers) if self.mcp_servers else {}
        
        # 注入 skills MCP 服务器
        self._inject_skills_mcp(mcp_servers, options)
        # 注入 context_memory MCP 服务器（跨 session 记忆检索）
        self._inject_context_memory_mcp(mcp_servers, options)
        # 注入 user_prefs MCP 服务器（用户偏好记录）
        self._inject_user_prefs_mcp(mcp_servers, options)
        # 注入 session_tools MCP 服务器（数据库记忆查询）
        self._inject_session_tools_mcp(mcp_servers, options)
        # 注入 desktop MCP 服务器（桌面控制）
        self._inject_desktop_mcp(mcp_servers, options)
        # 注入 image MCP 服务器（read_image 按需获取图片）
        self._inject_image_mcp(mcp_servers, options)
        # 注入 skill_creator MCP 服务器（元技能：创建新的 skill）
        self._inject_skill_creator_mcp(mcp_servers, options)
        
        if mcp_servers:
            options["mcp_servers"] = mcp_servers

        # 注入 can_use_tool 回调（统一审核入口，由 WebSocketHook 提供）
        if can_use_tool:
            options["can_use_tool"] = can_use_tool

        # 系统提示
        prompt_parts = []
        if self.system_prompt:
            prompt_parts.append(self.system_prompt)
        
        # 注入 persona.md 角色定义（最高优先级）
        persona_prompt = self._load_persona_prompt()
        if persona_prompt:
            prompt_parts.append(persona_prompt)
            logger.info(f"[Config] 已加载 persona.md ({len(persona_prompt)} 字符)")
        
        # 注入 preferences.md 用户喜好
        preferences_prompt = self._load_preferences_prompt()
        if preferences_prompt:
            prompt_parts.append(preferences_prompt)
            logger.info(f"[Config] 已加载 preferences.md ({len(preferences_prompt)} 字符)")
        
        # 注入 skills 系统提示（使用 SkillManager 动态构建）
        try:
            from .skill_manager import get_skill_manager_safe, init_skill_manager
            manager = get_skill_manager_safe()
            if not manager:
                # 首次初始化：扫描 skills 目录，加载配置
                manager = init_skill_manager(
                    skills_dir=self.skills_dir_path,
                    config_dir=self.claude_dir_path,
                )
            skills_prompt = manager.build_skills_prompt()
            if skills_prompt:
                prompt_parts.append(skills_prompt)
                logger.info(f"[Config] 已注入 skills 提示词 ({len(skills_prompt)} 字符, {len(manager.get_enabled_skills())} 个 skills)")
        except Exception as e:
            logger.warning(f"[Config] Skills 提示词注入失败: {e}")
        
        # 注入模型能力提示词（让 AI 知道当前模型的视觉能力）
        try:
            model_capability_prompt = self._build_model_capability_prompt()
            if model_capability_prompt:
                prompt_parts.append(model_capability_prompt)
                logger.info(f"[Config] 已注入模型能力提示词 ({len(model_capability_prompt)} 字符)")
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
    
    def _inject_skills_mcp(self, mcp_servers: Dict[str, Any], options: Dict[str, Any]) -> None:
        """注入 skills MCP 工具"""
        try:
            from .skill_tools import create_skills_mcp_server
            skill_server = create_skills_mcp_server()
            if skill_server:
                mcp_servers["skills"] = skill_server
                logger.debug("[Config] Skills MCP 工具已注入（权限由 can_use_tool 统一管理）")
        except Exception as e:
            logger.warning(f"[Config] Skills MCP 注入失败: {e}")
    
    def _inject_context_memory_mcp(self, mcp_servers: Dict[str, Any], options: Dict[str, Any]) -> None:
        """注入 context_memory MCP 工具"""
        try:
            from .context_memory import create_context_memory_server
            memory_server = create_context_memory_server()
            if memory_server:
                mcp_servers["context_memory"] = memory_server
                logger.debug("[Config] ContextMemory MCP 工具已注入（权限由 can_use_tool 统一管理）")
        except Exception as e:
            logger.warning(f"[Config] ContextMemory MCP 注入失败: {e}")
    
    def _inject_user_prefs_mcp(self, mcp_servers: Dict[str, Any], options: Dict[str, Any]) -> None:
        """注入 user_prefs MCP 工具"""
        try:
            from .user_prefs import create_user_prefs_server
            prefs_server = create_user_prefs_server()
            if prefs_server:
                mcp_servers["user_prefs"] = prefs_server
                logger.debug("[Config] UserPrefs MCP 工具已注入（权限由 can_use_tool 统一管理）")
        except Exception as e:
            logger.warning(f"[Config] UserPrefs MCP 注入失败: {e}")
    
    def _inject_session_tools_mcp(self, mcp_servers: Dict[str, Any], options: Dict[str, Any]) -> None:
        """注入 session_tools MCP 工具（数据库记忆查询）

        提供 6 个工具让 AI 自主查询会话记忆数据库：
        - db_get_current_session: 获取当前会话
        - db_get_session: 获取指定会话
        - db_list_sessions: 列出所有会话
        - db_search_content: 搜索消息内容
        - db_extract_summary: 提取会话摘要
        - db_save_summary: 保存摘要
        """
        try:
            from .session_tools import create_session_mcp_server
            session_server = create_session_mcp_server()
            if session_server:
                mcp_servers["session_tools"] = session_server
                logger.info(
                    f"[Config] 🗄️ SessionTools MCP 已注册 6 个工具, "
                    f"权限由 can_use_tool 统一管理"
                )
        except Exception as e:
            logger.warning(f"[Config] SessionTools MCP 注入失败: {e}")

    def _inject_desktop_mcp(self, mcp_servers: Dict[str, Any], options: Dict[str, Any]) -> None:
        """注入 desktop MCP 工具（桌面控制）

        暴露桌面控制工具（截图、鼠标、键盘操作），让 AI 可以操控本机桌面。
        注意：桌面控制工具涉及系统级操作，需要用户手动批准。
        不再加入 allowed_tools，由 can_use_tool 统一管理审批。
        """
        try:
            from .desktop_tools import create_desktop_mcp_server
            desktop_server = create_desktop_mcp_server()
            if desktop_server:
                mcp_servers["desktop"] = desktop_server
                logger.info(
                    f"[Config] 🖥️ Desktop MCP 已注册 13 个桌面控制工具, "
                    f"权限由 can_use_tool 统一管理"
                )
        except Exception as e:
            logger.warning(f"[Config] Desktop MCP 注入失败: {e}")
    
    def _inject_image_mcp(self, mcp_servers: Dict[str, Any], options: Dict[str, Any]) -> None:
        """注入 image MCP 工具（read_image 按需获取图片）

        提供 read_image(image_id) 工具，让 LLM 可以按需查看图片。
        不再需要将 base64 图片数据嵌入用户消息中。
        """
        try:
            from .image_tools import create_image_mcp_server
            image_server = create_image_mcp_server()
            if image_server:
                mcp_servers["image"] = image_server
                logger.info(
                    f"[Config] Image MCP 已注册 1 个工具 (read_image), "
                    f"权限由 can_use_tool 统一管理"
                )
        except Exception as e:
            logger.warning(f"[Config] Image MCP 注入失败: {e}")

    def _inject_skill_creator_mcp(self, mcp_servers: Dict[str, Any], options: Dict[str, Any]) -> None:
        """注入 skill_creator MCP 工具（元技能：创建新的 skill）

        提供 3 个工具让 AI 自主创建和管理 skills：
        - skill_create: 创建新 skill
        - skill_validate: 验证 skill 格式
        - skill_template: 获取模板列表
        """
        try:
            from .skill_creator_tools import create_skill_creator_server
            creator_server = create_skill_creator_server()
            if creator_server:
                mcp_servers["skill_creator"] = creator_server
                logger.info(
                    f"[Config] 🛠️ SkillCreator MCP 已注册 3 个工具, "
                    f"权限由 can_use_tool 统一管理"
                )
        except Exception as e:
            logger.warning(f"[Config] SkillCreator MCP 注入失败: {e}")
    
    def _build_model_capability_prompt(self) -> str:
        """构建图片处理提示词

        根据模型视觉能力告知模型如何处理图片数据。
        """
        model_name = self.model
        if not model_name:
            return ""

        # 检测模型视觉能力
        vision = None
        try:
            from .model_capabilities import ModelCapabilities
            cap = ModelCapabilities.get(model_name)
            if cap:
                vision = cap.get("vision")
        except Exception:
            pass

        lines = ["\n## Image Handling\n"]
        lines.append("- User-uploaded images and screenshots are cached with an **image_id**.")
        lines.append("- Use `read_image(image_id)` to retrieve the image.")
        lines.append("- The tool decodes the image to a temp file and returns a JSON with `file_path`.")
        lines.append("- Return format: `{\"image_id\": str, \"resolution\": str, \"width\": int, \"height\": int, \"image_type\": str, \"size_kb\": float, \"file_path\": str}`")
        lines.append("- **Do not ask the user to describe images** -- always call `read_image` first.")
        lines.append("")
        if vision is True:
            lines.append("**Your model supports multimodal (vision) input.**")
            lines.append("- Call `read_image(image_id)` to get the file path.")
            lines.append("- Read the file directly to process the image data.")
            lines.append("")
        elif vision is False:
            lines.append("**Your model does NOT support vision input.**")
            lines.append("- Call `read_image(image_id)` to get the file path.")
            lines.append("- If a **vision service** is available, use Bash to read")
            lines.append("  the file and send it to the vision service API.")
            lines.append("- Example: read the file with `base64.b64encode(open(path, 'rb').read())`")
            lines.append("  and pass the base64 to the vision service.")
            lines.append("- If no vision service is available, inform the user")
            lines.append("  that they need to enable the vision skill to process images.")
            lines.append("")
        else:
            lines.append("**Vision capability is unknown.**")
            lines.append("- Call `read_image(image_id)` to get the file path.")
            lines.append("- If you can process the image file, do so; otherwise inform the user.")
            lines.append("")

        return "\n".join(lines)

    def _build_skills_prompt(self) -> str:
        """构建 skills 系统提示"""
        try:
            from .skill_tools import build_skills_system_prompt
            return build_skills_system_prompt()
        except Exception:
            return ""
    
    def setup_env(self) -> None:
        """设置环境变量（供 SDK 读取）"""
        os.environ["CLAUDE_CONFIG_DIR"] = str(self.claude_dir_path.absolute())
        
        try:
            from .user_prefs import init_prefs
            init_prefs()
            logger.info("[Config] 用户偏好缓存已初始化")
        except Exception as e:
            logger.warning(f"[Config] 用户偏好初始化失败: {e}")
        
        try:
            from .skill_creator_tools import init_skill_creator
            init_skill_creator(str(self.skills_dir_path))
            logger.info("[Config] Skill Creator 已初始化")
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
    """获取配置实例"""
    global _config
    if _config is None:
        _config = TaskAgentConfig()
    return _config


def reload_config() -> TaskAgentConfig:
    """重新加载配置"""
    global _config
    _config = TaskAgentConfig()
    return _config


def set_config(config: TaskAgentConfig) -> None:
    """设置配置实例（用于测试）"""
    global _config
    _config = config