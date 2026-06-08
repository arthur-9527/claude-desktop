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
    allowed_tools: List[str] = field(default_factory=lambda: [
        "Skill", "Read", "Write", "Edit", "Bash", 
        "Grep", "Glob", "WebSearch", "WebFetch"
    ])
    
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
    
    def __post_init__(self):
        """初始化后加载配置"""
        # 自动检测 .claude 目录
        if not self.claude_dir:
            self.claude_dir = self._detect_claude_dir()
        self._load_from_settings_file()  # 先加载配置文件（包含 env）
        self._load_from_env()            # 环境变量优先级最高
    
    def _detect_claude_dir(self) -> str:
        """自动检测 .claude 目录
        
        检测顺序：
        1. backend/.claude（当前模块目录）
        2. .claude（当前工作目录）
        3. ~/.claude（用户主目录）
        """
        # 1. backend/.claude
        backend_dir = Path(__file__).parent
        backend_claude = backend_dir / ".claude"
        if backend_claude.exists():
            logger.info(f"[Config] 使用 backend/.claude: {backend_claude}")
            return str(backend_claude)
        
        # 2. .claude（当前工作目录）
        cwd_claude = Path.cwd() / ".claude"
        if cwd_claude.exists():
            logger.info(f"[Config] 使用 cwd/.claude: {cwd_claude}")
            return str(cwd_claude)
        
        # 3. ~/.claude
        home_claude = Path.home() / ".claude"
        if home_claude.exists():
            logger.info(f"[Config] 使用 ~/.claude: {home_claude}")
            return str(home_claude)
        
        # 默认使用 backend/.claude（即使不存在）
        logger.info(f"[Config] 使用默认 backend/.claude: {backend_claude}")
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
    def effective_cwd(self) -> str:
        """有效工作目录"""
        return self.cwd or os.getcwd()
    
    # ===== SDK Options 构建 =====
    
    def to_sdk_options(self) -> Dict[str, Any]:
        """转换为 SDK ClaudeAgentOptions 参数"""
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
        
        if mcp_servers:
            options["mcp_servers"] = mcp_servers
        
        # 系统提示
        prompt_parts = []
        if self.system_prompt:
            prompt_parts.append(self.system_prompt)
        
        # 注入 skills 系统提示
        skills_prompt = self._build_skills_prompt()
        if skills_prompt:
            prompt_parts.append(skills_prompt)
        
        if prompt_parts:
            options["system_prompt"] = {
                "type": "preset",
                "preset": "claude_code",
                "append": "\n\n".join(prompt_parts),
            }
        
        return options
    
    def _inject_skills_mcp(self, mcp_servers: Dict[str, Any], options: Dict[str, Any]) -> None:
        """注入 skills MCP 工具
        
        如果 skills 目录存在且 SDK 可用，创建 MCP server 并注册工具。
        """
        try:
            from .skill_tools import create_skills_mcp_server
            skill_server = create_skills_mcp_server()
            if skill_server:
                mcp_servers["skills"] = skill_server
                # 自动批准 skills 工具
                skill_tool_names = [
                    "mcp__skills__skills_list",
                    "mcp__skills__skill_view",
                ]
                for name in skill_tool_names:
                    if name not in options["allowed_tools"]:
                        options["allowed_tools"].append(name)
                logger.debug("[Config] Skills MCP 工具已注入")
        except Exception as e:
            logger.warning(f"[Config] Skills MCP 注入失败: {e}")
    
    def _build_skills_prompt(self) -> str:
        """构建 skills 系统提示"""
        try:
            from .skill_tools import build_skills_system_prompt
            return build_skills_system_prompt()
        except Exception:
            return ""
    
    def setup_env(self) -> None:
        """设置环境变量（供 SDK 读取）"""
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