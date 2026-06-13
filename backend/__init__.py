"""
Task Agent - Claude Agent SDK 独立封装

提供异步任务执行、会话管理、钩子系统。

使用方式：
    from task_agent import TaskAgent, LoggingHook
    
    agent = TaskAgent()
    await agent.start()
    
    # 添加钩子
    agent.add_hook(LoggingHook())
    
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
from backend.core.agent import (
    TaskAgent,
    get_task_agent,
    start_task_agent,
    stop_task_agent,
)

# 数据模型
from backend.core.models import (
    SessionStatus,
    TaskResult,
    generate_task_id,
)

# 配置
from backend.core.config import (
    TaskAgentConfig,
    get_config,
    reload_config,
    set_config,
)

# 钩子
from backend.core.hooks import (
    AgentHook,
    LoggingHook,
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
    "TaskResult",
    "generate_task_id",
    # Config
    "TaskAgentConfig",
    "get_config",
    "set_config",
    # Hooks
    "AgentHook",
    "LoggingHook",
    "HookManager",
]

__version__ = "0.1.0"