"""
Task Agent 钩子系统

提供 Agent 执行过程中的回调机制：
- 日志打印
- 工具调用审批
- 进度通知
- 自定义处理

使用方式：
    agent = TaskAgent()
    
    # 添加钩子
    agent.add_hook(LoggingHook())
    
    # 或自定义钩子
    class MyHook(AgentHook):
        async def on_text(self, text: str) -> None:
            print(f"[输出] {text}")
        
        async def on_tool_use(self, tool_name: str, tool_input: dict) -> bool:
            return True  # 批准
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Callable
import asyncio
import json

from loguru import logger

from .models import TaskResult


class AgentHook(ABC):
    """Agent 钩子基类
    
    钩子方法在 Agent 执行过程中被调用，可用于：
    - 监控执行过程
    - 日志记录
    - 工具调用审批
    - 结果处理
    
    所有方法都是异步的，返回 None 或 bool（审批钩子）。
    """
    
    # ===== 生命周期钩子 =====
    
    @abstractmethod
    async def on_task_start(self, task_id: str, prompt: str) -> None:
        """任务开始
        
        Args:
            task_id: 任务 ID
            prompt: 用户输入
        """
        pass
    
    @abstractmethod
    async def on_task_complete(
        self,
        task_id: str,
        result: TaskResult,
    ) -> None:
        """任务完成
        
        Args:
            task_id: 任务 ID
            result: 执行结果
        """
        pass
    
    # ===== 消息钩子 =====
    
    @abstractmethod
    async def on_thinking(self, thinking: str) -> None:
        """思考过程
        
        Args:
            thinking: 思考内容
        """
        pass
    
    @abstractmethod
    async def on_text(self, text: str) -> None:
        """文本输出
        
        Args:
            text: 文本内容
        """
        pass
    
    # ===== 工具调用钩子 =====
    
    @abstractmethod
    async def on_tool_use(
        self,
        tool_name: str,
        tool_input: Dict[str, Any],
        tool_id: str,
    ) -> bool:
        """工具调用审批
        
        Args:
            tool_name: 工具名称
            tool_input: 工具参数
            tool_id: 工具调用 ID
        
        Returns:
            bool: True 批准，False 拒绝
        """
        pass
    
    @abstractmethod
    async def on_tool_result(
        self,
        tool_name: str,
        tool_result: Any,
        tool_id: str,
    ) -> None:
        """工具调用结果
        
        Args:
            tool_name: 工具名称
            tool_result: 工具返回结果
            tool_id: 工具调用 ID
        """
        pass
    
    # ===== 错误钩子 =====
    
    async def on_error(self, task_id: str, error: str) -> None:
        """任务错误
        
        Args:
            task_id: 任务 ID
            error: 错误信息
        """
        pass


# ===== 内置钩子实现 =====


class LoggingHook(AgentHook):
    """日志打印钩子
    
    将 Agent 执行过程输出到日志。
    """
    
    def __init__(self, verbose: bool = False):
        """初始化
        
        Args:
            verbose: 是否打印详细内容（如完整工具参数）
        """
        self.verbose = verbose
    
    async def on_task_start(self, task_id: str, prompt: str) -> None:
        logger.info(f"[TaskAgent] 任务开始: {task_id[:8]}...")
        logger.debug(f"[TaskAgent] Prompt: {prompt[:100]}...")
    
    async def on_task_complete(self, task_id: str, result: TaskResult) -> None:
        if result.success:
            logger.info(
                f"[TaskAgent] 任务完成: {task_id[:8]}..., "
                f"turns={result.num_turns}, duration={result.duration_ms:.0f}ms"
            )
        else:
            logger.warning(
                f"[TaskAgent] 任务失败: {task_id[:8]}..., error={result.error}"
            )
    
    async def on_thinking(self, thinking: str) -> None:
        if self.verbose:
            logger.debug(f"[TaskAgent] Thinking: {thinking[:100]}...")
        else:
            logger.info(f"[TaskAgent] Thinking...")
    
    async def on_text(self, text: str) -> None:
        if self.verbose:
            logger.info(f"[TaskAgent] Text: {text}")
        else:
            logger.info(f"[TaskAgent] Text: {text[:50]}...")
    
    async def on_tool_use(
        self,
        tool_name: str,
        tool_input: Dict[str, Any],
        tool_id: str,
    ) -> bool:
        if self.verbose:
            input_str = json.dumps(tool_input, ensure_ascii=False)[:200]
            logger.info(f"[TaskAgent] Tool: {tool_name}({input_str})")
        else:
            logger.info(f"[TaskAgent] Tool: {tool_name}")
        return True  # 自动批准
    
    async def on_tool_result(
        self,
        tool_name: str,
        tool_result: Any,
        tool_id: str,
    ) -> None:
        if self.verbose:
            result_str = str(tool_result)[:200]
            logger.debug(f"[TaskAgent] Tool Result: {tool_name} -> {result_str}")
        else:
            logger.debug(f"[TaskAgent] Tool Result: {tool_name}")
    
    async def on_error(self, task_id: str, error: str) -> None:
        logger.error(f"[TaskAgent] Error: {task_id[:8]}... - {error}")


class CallbackHook(AgentHook):
    """回调钩子
    
    将钩子事件转发到自定义回调函数。
    """
    
    def __init__(
        self,
        on_task_start: Optional[Callable[[str, str], None]] = None,
        on_task_complete: Optional[Callable[[str, TaskResult], None]] = None,
        on_thinking: Optional[Callable[[str], None]] = None,
        on_text: Optional[Callable[[str], None]] = None,
        on_tool_use: Optional[Callable[[str, Dict, str], bool]] = None,
        on_tool_result: Optional[Callable[[str, Any, str], None]] = None,
        on_error: Optional[Callable[[str, str], None]] = None,
    ):
        """初始化
        
        Args:
            on_task_start: 任务开始回调
            on_task_complete: 任务完成回调
            on_thinking: 思考回调
            on_text: 文本回调
            on_tool_use: 工具调用审批回调（返回 bool）
            on_tool_result: 工具结果回调
            on_error: 错误回调
        """
        self._callbacks = {
            'on_task_start': on_task_start,
            'on_task_complete': on_task_complete,
            'on_thinking': on_thinking,
            'on_text': on_text,
            'on_tool_use': on_tool_use,
            'on_tool_result': on_tool_result,
            'on_error': on_error,
        }
    
    async def _call(self, name: str, *args) -> None:
        callback = self._callbacks.get(name)
        if callback:
            result = callback(*args)
            if asyncio.iscoroutine(result):
                await result
    
    async def on_task_start(self, task_id: str, prompt: str) -> None:
        await self._call('on_task_start', task_id, prompt)
    
    async def on_task_complete(self, task_id: str, result: TaskResult) -> None:
        await self._call('on_task_complete', task_id, result)
    
    async def on_thinking(self, thinking: str) -> None:
        await self._call('on_thinking', thinking)
    
    async def on_text(self, text: str) -> None:
        await self._call('on_text', text)
    
    async def on_tool_use(
        self,
        tool_name: str,
        tool_input: Dict[str, Any],
        tool_id: str,
    ) -> bool:
        callback = self._callbacks.get('on_tool_use')
        if callback:
            result = callback(tool_name, tool_input, tool_id)
            if asyncio.iscoroutine(result):
                result = await result
            return bool(result)
        return True
    
    async def on_tool_result(
        self,
        tool_name: str,
        tool_result: Any,
        tool_id: str,
    ) -> None:
        await self._call('on_tool_result', tool_name, tool_result, tool_id)
    
    async def on_error(self, task_id: str, error: str) -> None:
        await self._call('on_error', task_id, error)


# ===== 钩子管理器 =====


class HookManager:
    """钩子管理器
    
    管理多个钩子，按顺序调用。
    """
    
    def __init__(self):
        self._hooks: List[AgentHook] = []
    
    def add_hook(self, hook: AgentHook) -> None:
        """添加钩子"""
        self._hooks.append(hook)
    
    def remove_hook(self, hook: AgentHook) -> None:
        """移除钩子"""
        if hook in self._hooks:
            self._hooks.remove(hook)
    
    def clear_hooks(self) -> None:
        """清空所有钩子"""
        self._hooks.clear()
    
    # ===== 调用方法 =====
    
    async def on_task_start(self, task_id: str, prompt: str) -> None:
        for hook in self._hooks:
            try:
                await hook.on_task_start(task_id, prompt)
            except Exception as e:
                logger.warning(f"[HookManager] 钩子异常: {e}")
    
    async def on_task_complete(self, task_id: str, result: TaskResult) -> None:
        for hook in self._hooks:
            try:
                await hook.on_task_complete(task_id, result)
            except Exception as e:
                logger.warning(f"[HookManager] 钩子异常: {e}")
    
    async def on_thinking(self, thinking: str) -> None:
        for hook in self._hooks:
            try:
                await hook.on_thinking(thinking)
            except Exception as e:
                logger.warning(f"[HookManager] 钩子异常: {e}")
    
    async def on_text(self, text: str) -> None:
        for hook in self._hooks:
            try:
                await hook.on_text(text)
            except Exception as e:
                logger.warning(f"[HookManager] 钩子异常: {e}")
    
    async def on_tool_use(
        self,
        tool_name: str,
        tool_input: Dict[str, Any],
        tool_id: str,
    ) -> bool:
        """工具调用审批

        所有钩子都批准才批准。如果任一钩子拒绝，则拒绝。
        异常时默认放行（return True），避免单个钩子故障阻塞任务。
        """
        for hook in self._hooks:
            try:
                approved = await hook.on_tool_use(tool_name, tool_input, tool_id)
                if not approved:
                    return False
            except Exception as e:
                logger.warning(f"[HookManager] 审批钩子异常 (放行): {e}")
                # 异常时放行，避免因 WebSocket 等临时故障阻塞任务
                continue
        return True
    
    async def on_tool_result(
        self,
        tool_name: str,
        tool_result: Any,
        tool_id: str,
    ) -> None:
        for hook in self._hooks:
            try:
                await hook.on_tool_result(tool_name, tool_result, tool_id)
            except Exception as e:
                logger.warning(f"[HookManager] 钩子异常: {e}")
    
    async def on_error(self, task_id: str, error: str) -> None:
        for hook in self._hooks:
            try:
                await hook.on_error(task_id, error)
            except Exception as e:
                logger.warning(f"[HookManager] 钩子异常: {e}")