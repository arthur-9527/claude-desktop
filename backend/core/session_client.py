"""
SessionClient - 会话 Client 包装器

封装一个 ClaudeSDKClient 实例，管理其生命周期和连接状态。
每个 session_id 对应一个 SessionClient。

从 agent.py 中提取，减少单体文件复杂度。
"""

import asyncio
import json
import time
from typing import Optional, Dict, Any, List
from loguru import logger

from backend.core.models import TaskResult, SessionStatus
from backend.core.hooks import HookManager


class SessionClient:
    """会话 Client 包装器

    封装一个 ClaudeSDKClient 实例，管理其生命周期和连接状态。
    每个 session_id 对应一个 SessionClient。
    """

    def __init__(
        self,
        session_id: str,
        options_dict: Dict[str, Any],
        hooks: "HookManager",
        task_agent: "TaskAgent",  # type: ignore
    ):
        self.session_id = session_id
        self.options_dict = options_dict
        self._hooks = hooks
        self._agent = task_agent

        self._client = None  # ClaudeSDKClient 实例
        self._connected = False
        self._idle = True  # 是否空闲
        self._status: SessionStatus = SessionStatus.IDLE
        self._current_task_id: Optional[str] = None
        self._status_event: asyncio.Event = asyncio.Event()
        self._last_used = time.time()
        self._lock = asyncio.Lock()  # 防止并发调用
        self._sdk_session_id: Optional[str] = None  # SDK UUID（首次后捕获）
        self._interrupted = False  # 中断标记

    @property
    def interrupted(self) -> bool:
        return self._interrupted

    async def interrupt(self) -> None:
        """软中断当前任务（session 保持，可继续对话）"""
        self._interrupted = True
        if self._client and self._connected:
            try:
                await self._client.interrupt()
                logger.info(
                    f"[SessionClient] 已发送中断信号: session={self.session_id}"
                )
            except Exception as e:
                logger.warning(
                    f"[SessionClient] 中断信号发送失败: {e}"
                )

    @property
    def is_connected(self) -> bool:
        return self._connected and self._client is not None

    @property
    def is_idle(self) -> bool:
        return self._idle

    @property
    def last_used(self) -> float:
        return self._last_used

    @property
    def status(self) -> SessionStatus:
        return self._status

    @property
    def is_running(self) -> bool:
        return self._status == SessionStatus.RUNNING

    @property
    def current_task_id(self) -> Optional[str]:
        return self._current_task_id

    async def set_running(self, task_id: str) -> None:
        """设置会话为运行中"""
        async with self._lock:
            old_status = self._status
            self._status = SessionStatus.RUNNING
            self._current_task_id = task_id
            self._last_used = time.time()
            logger.debug(
                f"[SessionClient] 运行中: {old_status.value} → RUNNING, "
                f"task_id={task_id[:8]}..."
            )

    async def set_idle(self) -> None:
        """设置会话为空闲"""
        async with self._lock:
            self._status = SessionStatus.IDLE
            self._current_task_id = None
            self._last_used = time.time()
            self._status_event.set()
            self._status_event = asyncio.Event()
            logger.debug(f"[SessionClient] 空闲: RUNNING → IDLE")

    async def wait_for_idle(self, timeout: float) -> bool:
        """等待会话变为空闲

        Returns:
            是否成功变为空闲（False 表示超时）
        """
        if self._status == SessionStatus.IDLE:
            return True
        try:
            await asyncio.wait_for(
                self._status_event.wait(), timeout=timeout
            )
            return self._status == SessionStatus.IDLE
        except asyncio.TimeoutError:
            return False

    async def connect(self) -> None:
        """建立与 Claude 的连接"""
        from claude_agent_sdk import ClaudeSDKClient, ClaudeAgentOptions

        if self._connected:
            return

        options = ClaudeAgentOptions(**self.options_dict)
        self._client = ClaudeSDKClient(options)
        await self._client.connect()
        self._connected = True
        self._idle = True
        self._last_used = time.time()

        logger.info(f"[SessionClient] 已连接: session={self.session_id}")

    async def disconnect(self) -> None:
        """断开连接"""
        if not self._connected:
            return

        try:
            if self._client:
                await self._client.disconnect()
            self._client = None
        except Exception as e:
            logger.warning(
                f"[SessionClient] 断开异常: session={self.session_id}, error={e}"
            )
        finally:
            self._connected = False
            self._idle = True

    async def execute(
        self,
        task_id: str,
        prompt: str,
        metadata: Optional[Dict[str, Any]] = None,
        images: Optional[List[Dict[str, Any]]] = None,
    ) -> TaskResult:
        """执行一次对话

        Args:
            task_id: 任务 ID
            prompt: 用户输入
            metadata: 任务元数据
            images: 图片列表

        Returns:
            TaskResult: 执行结果
        """
        from claude_agent_sdk.types import (
            AssistantMessage,
            TextBlock,
            ThinkingBlock,
            ToolUseBlock,
            ToolResultBlock,
            ResultMessage,
        )

        if not self._connected or not self._client:
            return TaskResult.error_result(
                task_id=task_id,
                error="Client 未连接",
            )

        async with self._lock:
            self._idle = False
            self._last_used = time.time()
            start_time = time.time()

            collected_text: List[str] = []
            thinking_steps: List[str] = []
            tool_calls: List[Dict[str, Any]] = []
            final_result: Optional[str] = None
            result_metadata: Dict[str, Any] = {}
            aborted = False

            try:
                query_session_id = (
                    self._sdk_session_id if self._sdk_session_id else None
                )

                # 设置当前模型上下文
                try:
                    model_name = self.options_dict.get("model", "")
                    from backend.core.tool_context import set_current_model
                    set_current_model(model_name)
                except Exception:
                    model_name = self.options_dict.get("model", "")

                # 图片处理：不再发送 base64 数据给 LLM
                if images:
                    image_ids = [
                        img.get("image_id", "") for img in images if img.get("image_id")
                    ]
                    image_ids_str = ", ".join(image_ids)

                    image_context = (
                        f"\n\n[用户附加了 {len(images)} 张图片。\n"
                        f"图片已缓存，ID: {image_ids_str}\n"
                        f"你可以调用 read_image 工具来查看任意一张图片。]"
                    )
                    modified_prompt = prompt + image_context

                    async def text_with_image_ids_stream():
                        yield {
                            "type": "user",
                            "message": {"role": "user", "content": modified_prompt},
                            "parent_tool_use_id": None,
                            "session_id": query_session_id or "default",
                        }

                    await self._client.query(
                        text_with_image_ids_stream(), session_id=query_session_id
                    )
                else:
                    async def text_prompt_stream():
                        yield {
                            "type": "user",
                            "message": {"role": "user", "content": prompt},
                            "parent_tool_use_id": None,
                            "session_id": query_session_id or "default",
                        }

                    await self._client.query(
                        text_prompt_stream(), session_id=query_session_id
                    )

                # 接收响应
                async for message in self._client.receive_response():
                    if aborted:
                        break

                    if isinstance(message, AssistantMessage):
                        for block in message.content:
                            if isinstance(block, TextBlock):
                                collected_text.append(block.text)
                                await self._hooks.on_text(block.text)

                            elif isinstance(block, ThinkingBlock):
                                thinking_steps.append(block.thinking)
                                await self._hooks.on_thinking(block.thinking)

                            elif isinstance(block, ToolUseBlock):
                                tool_input_summary = json.dumps(
                                    block.input, ensure_ascii=False
                                )[:300]
                                logger.info(
                                    f"[🔧 SessionClient] ToolUseBlock 收到: "
                                    f"name={block.name}, id={block.id[:20]}..., "
                                    f"input={tool_input_summary}"
                                )
                                tool_calls.append({
                                    "tool": block.name,
                                    "input": block.input,
                                    "id": block.id,
                                })
                                await self._hooks.on_tool_use(
                                    block.name, block.input, block.id
                                )

                            elif isinstance(block, ToolResultBlock):
                                matched_tool_name = ""
                                if block.tool_use_id:
                                    for tc in tool_calls:
                                        if tc.get("id") == block.tool_use_id:
                                            matched_tool_name = tc.get("tool", "")
                                            break
                                await self._hooks.on_tool_result(
                                    tool_name=matched_tool_name,
                                    tool_result=block.content,
                                    tool_id=block.tool_use_id,
                                )

                    elif isinstance(message, ResultMessage):
                        final_result = message.result
                        if not self._sdk_session_id and message.session_id:
                            self._sdk_session_id = message.session_id
                            logger.info(
                                f"[SessionClient] 捕获 SDK session_id: "
                                f"{message.session_id}"
                            )
                        result_metadata = {
                            "model": self.options_dict.get("model", "default"),
                            "duration_ms": message.duration_ms,
                            "duration_api_ms": message.duration_api_ms,
                            "num_turns": message.num_turns,
                            "total_cost_usd": message.total_cost_usd,
                            "session_id": message.session_id,
                            "stop_reason": message.stop_reason,
                            "is_error": message.is_error,
                            "thinking_steps": thinking_steps,
                            "tool_calls": tool_calls,
                        }

            except Exception as e:
                logger.exception(f"[SessionClient] SDK 异常: {task_id[:8]}...")
                return TaskResult.error_result(
                    task_id=task_id,
                    error=str(e),
                    metadata={
                        "duration": time.time() - start_time,
                        "thinking_steps": thinking_steps,
                        "tool_calls": tool_calls,
                    },
                )

            finally:
                self._idle = True
                self._last_used = time.time()

            # 中断检查
            if self._interrupted:
                logger.info(
                    f"[SessionClient] ⏸️ 执行被中断: {task_id[:8]}..."
                )
                self._interrupted = False
                return TaskResult.cancelled_result(
                    task_id=task_id,
                    session_id=self.session_id,
                    metadata={
                        "duration_ms": (time.time() - start_time) * 1000,
                        "num_turns": result_metadata.get("num_turns", 0),
                        "total_cost_usd": result_metadata.get("total_cost_usd", 0.0),
                        "thinking_steps": thinking_steps,
                        "tool_calls": tool_calls,
                    },
                )

            # 解析输出
            full_text = "".join(collected_text) or final_result or ""
            content, panel_html = self._agent._parse_output(full_text)

            duration_ms = (time.time() - start_time) * 1000

            logger.info(
                f"[SessionClient] 执行完成: {task_id[:8]}..., "
                f"turns={result_metadata.get('num_turns', 0)}, "
                f"duration={duration_ms:.0f}ms"
            )

            return TaskResult(
                task_id=task_id,
                success=not result_metadata.get("is_error", False) and not aborted,
                content=content,
                panel_html=panel_html,
                error=final_result if result_metadata.get("is_error")
                else ("任务被中止" if aborted else None),
                metadata=result_metadata,
                duration_ms=duration_ms,
                num_turns=result_metadata.get("num_turns", 0),
                total_cost_usd=result_metadata.get("total_cost_usd", 0.0),
                session_id=self.session_id,
                stop_reason=result_metadata.get("stop_reason"),
            )