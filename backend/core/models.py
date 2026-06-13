"""
Task Agent 数据模型

定义会话状态、任务结果等核心数据结构。
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Any, Dict, List
import time
import uuid


class SessionStatus(Enum):
    """会话状态枚举"""
    NOT_EXISTS = "not_exists"       # 会话不存在
    IDLE = "idle"                   # 空闲，可接收新任务
    RUNNING = "running"             # 运行中
    WAITING_APPROVAL = "waiting_approval"  # 等待审批


@dataclass
class TaskResult:
    """任务执行结果"""
    task_id: str
    success: bool
    content: str = ""
    panel_html: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    # 执行统计
    duration_ms: float = 0.0
    num_turns: int = 0
    total_cost_usd: float = 0.0

    # SDK 返回的原始信息
    session_id: Optional[str] = None
    stop_reason: Optional[str] = None

    # 取消标记
    cancelled: bool = False

    @classmethod
    def success_result(
        cls,
        task_id: str,
        content: str,
        panel_html: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> "TaskResult":
        """创建成功结果"""
        return cls(
            task_id=task_id,
            success=True,
            content=content,
            panel_html=panel_html,
            **kwargs
        )
    
    @classmethod
    def error_result(
        cls,
        task_id: str,
        error: str,
        **kwargs
    ) -> "TaskResult":
        """创建错误结果"""
        return cls(
            task_id=task_id,
            success=False,
            error=error,
            **kwargs
        )

    @classmethod
    def cancelled_result(
        cls,
        task_id: str,
        session_id: Optional[str] = None,
        **kwargs
    ) -> "TaskResult":
        """创建取消结果"""
        return cls(
            task_id=task_id,
            success=False,
            content="",
            error="用户取消了任务",
            session_id=session_id,
            cancelled=True,
            **kwargs
        )

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "task_id": self.task_id,
            "success": self.success,
            "content": self.content,
            "panel_html": self.panel_html,
            "error": self.error,
            "metadata": self.metadata,
            "duration_ms": self.duration_ms,
            "num_turns": self.num_turns,
            "total_cost_usd": self.total_cost_usd,
            "session_id": self.session_id,
            "stop_reason": self.stop_reason,
            "cancelled": self.cancelled,
        }




def generate_task_id() -> str:
    """生成任务 ID"""
    return str(uuid.uuid4())
