"""
Task Agent - Claude Agent SDK 独立封装

提供异步任务执行、会话管理、钩子系统。

使用方式：
    from task_agent import TaskAgent, ConsoleHook, CLIApprovalHook
    
    agent = TaskAgent()
    await agent.start()
    
    # 添加钩子
    agent.add_hook(ConsoleHook())
    agent.add_hook(CLIApprovalHook())
    
    # 提交任务
    task_id, future = await agent.submit_async(
        prompt="帮我查询天气",
        session_id="user_123",
        continue_session=True,
    )
    
    # 等待结果
    result = await future
    print(result.content)
    
    await agent.stop()
"""

# 核心类
from .agent import (
    TaskAgent,
    get_task_agent,
    start_task_agent,
    stop_task_agent,
)

# 数据模型
from .models import (
    SessionStatus,
    SessionState,
    TaskStatus,
    TaskResult,
    ToolCallRequest,
    AgentMessage,
    generate_task_id,
    generate_session_id,
)

# 配置
from .config import (
    TaskAgentConfig,
    get_config,
    reload_config,
    set_config,
)

# 会话管理
from .session_manager import (
    SessionManager,
    get_session_manager,
    start_session_manager,
    stop_session_manager,
)

# 钩子
from .hooks import (
    AgentHook,
    LoggingHook,
    ConsoleHook,
    CLIApprovalHook,
    CallbackHook,
    HookManager,
)

__all__ = [
    # Agent
    "TaskAgent",
    "get_task_agent",
    "start_task_agent",
    "stop_task_agent",
    # Models
    "SessionStatus",
    "SessionState",
    "TaskStatus",
    "TaskResult",
    "ToolCallRequest",
    "AgentMessage",
    "generate_task_id",
    "generate_session_id",
    # Config
    "TaskAgentConfig",
    "get_config",
    "reload_config",
    "set_config",
    # Session Manager
    "SessionManager",
    "get_session_manager",
    "start_session_manager",
    "stop_session_manager",
    # Hooks
    "AgentHook",
    "LoggingHook",
    "ConsoleHook",
    "CLIApprovalHook",
    "CallbackHook",
    "HookManager",
]

__version__ = "0.1.0"