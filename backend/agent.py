"""
Task Agent 核心实现（v2 - ClaudeSDKClient 模式）

封装 Claude Agent SDK，提供：
- 异步任务提交（立即返回 task_id）
- 多轮对话支持（基于 ClaudeSDKClient 的持久连接）
- 会话管理（每个 session_id 一个 Client 实例）
- 钩子系统集成
- 流式执行与结果收集

使用方式：
    agent = TaskAgent()
    await agent.start()
    
    # 异步提交（带 session_id 实现多轮对话）
    task_id, future = await agent.submit_async(
        prompt="帮我查询天气",
        session_id="user_123",
        continue_session=True,
    )
    
    # 立即返回，稍后获取结果
    result = await future
    
    await agent.stop()
"""

import asyncio
import json
import time
from typing import Optional, Dict, Any, List, Tuple, Callable
from loguru import logger

from .models import (
    TaskResult,
    TaskStatus,
    SessionStatus,
    generate_task_id,
)
from .config import get_config, TaskAgentConfig
from .hooks import AgentHook, HookManager, LoggingHook
from .session_store import SessionStore, get_session_store
from .skill_manager import init_skill_manager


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
        task_agent: "TaskAgent",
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
        self._sdk_session_id: Optional[str] = None  # SDK 返回的真实 UUID（首次后捕获）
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
                logger.info(f"[SessionClient] 已发送中断信号: session={self.session_id}")
            except Exception as e:
                logger.warning(f"[SessionClient] 中断信号发送失败: {e}")
    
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
            logger.debug(f"[SessionClient] 运行中: {old_status.value} → RUNNING, task_id={task_id[:8]}...")
    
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
            await asyncio.wait_for(self._status_event.wait(), timeout=timeout)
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
            logger.warning(f"[SessionClient] 断开异常: session={self.session_id}, error={e}")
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
            images: 图片列表，每项包含 image_id, base64_data, thumbnail, width, height, format
        
        Returns:
            TaskResult: 执行结果
        """
        from claude_agent_sdk.types import (
            AssistantMessage, TextBlock, ThinkingBlock,
            ToolUseBlock, ToolResultBlock, ResultMessage,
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
                # 发送用户消息（首次不传 session_id 让 SDK 自动生成，后续传 SDK 的 UUID）
                query_session_id = self._sdk_session_id if self._sdk_session_id else None
                
                # 设置当前模型上下文（供 MCP 工具在返回结果时判断模型能力）
                try:
                    model_name = self.options_dict.get("model", "")
                    from .tool_context import set_current_model
                    set_current_model(model_name)
                except Exception:
                    model_name = self.options_dict.get("model", "")
                    pass

                # 新架构：不再发送 base64 图片数据给 LLM
                # 所有图片通过 read_image MCP 工具按需获取
                if images:
                    image_ids = [img.get("image_id", "") for img in images if img.get("image_id")]
                    image_ids_str = ", ".join(image_ids)

                    # 只发送文字提示 + 图片 ID，不由代理判断模型视觉能力
                    image_context = (
                        f"\n\n[用户附加了 {len(images)} 张图片。\n"
                        f"图片已缓存，ID: {image_ids_str}\n"
                        f"你可以调用 read_image 工具来查看任意一张图片。]"
                    )
                    modified_prompt = prompt + image_context

                    logger.info(
                        f"[SessionClient] 发送文本提示(含图片ID): "
                        f"model={model_name}, images={len(images)}张, ids=[{image_ids_str}]"
                    )

                    async def text_with_image_ids_stream():
                        yield {
                            "type": "user",
                            "message": {"role": "user", "content": modified_prompt},
                            "parent_tool_use_id": None,
                            "session_id": query_session_id or "default",
                        }
                    await self._client.query(text_with_image_ids_stream(), session_id=query_session_id)
                else:
                    # 纯文本消息 → 必须使用 AsyncIterable 模式
                    # （can_use_tool 回调强制要求 stream 模式）
                    async def text_prompt_stream():
                        yield {
                            "type": "user",
                            "message": {"role": "user", "content": prompt},
                            "parent_tool_use_id": None,
                            "session_id": query_session_id or "default",
                        }
                    await self._client.query(text_prompt_stream(), session_id=query_session_id)
                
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
                                tool_input_summary = json.dumps(block.input, ensure_ascii=False)[:300]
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
                                # 通知前端：工具正在执行（tool_use 事件，让前端显示工具状态）
                                await self._hooks.on_tool_use(block.name, block.input, block.id)
                                logger.info(f"[🔧 SessionClient] ✅ 工具已执行: {block.name}")
                            
                            elif isinstance(block, ToolResultBlock):
                                # 🔧 修复：从 tool_calls 中查找匹配的 tool_name（SDK 的 ToolResultBlock 不直接带 tool_name）
                                matched_tool_name = ""
                                if block.tool_use_id:
                                    for tc in tool_calls:
                                        if tc.get("id") == block.tool_use_id:
                                            matched_tool_name = tc.get("tool", "")
                                            break
                                result_summary = str(block.content)[:200] if block.content else "(empty)"
                                logger.info(
                                    f"[🔧 SessionClient] ToolResultBlock 收到: "
                                    f"tool={matched_tool_name or 'unknown'}, "
                                    f"tool_use_id={block.tool_use_id[:20] if block.tool_use_id else 'N/A'}..., "
                                    f"content={result_summary}"
                                )
                                await self._hooks.on_tool_result(
                                    tool_name=matched_tool_name,
                                    tool_result=block.content,
                                    tool_id=block.tool_use_id,
                                )
                    
                    elif isinstance(message, ResultMessage):
                        final_result = message.result
                        # 首次捕获 SDK 的真实 session ID（用于后续 query() 调用）
                        if not self._sdk_session_id and message.session_id:
                            self._sdk_session_id = message.session_id
                            logger.info(f"[SessionClient] 捕获 SDK session_id: {message.session_id}")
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
            
            # 检查是否被中断
            if self._interrupted:
                logger.info(f"[SessionClient] ⏸️ 执行被中断: {task_id[:8]}...")
                self._interrupted = False  # 重置标记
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
                error=final_result if result_metadata.get("is_error") else ("任务被中止" if aborted else None),
                metadata=result_metadata,
                duration_ms=duration_ms,
                num_turns=result_metadata.get("num_turns", 0),
                total_cost_usd=result_metadata.get("total_cost_usd", 0.0),
                session_id=self.session_id,
                stop_reason=result_metadata.get("stop_reason"),
            )


class TaskAgent:
    """Task Agent 核心类（v2 - ClaudeSDKClient 模式）
    
    功能：
    - 异步任务提交（立即返回）
    - 每个 session_id 一个持久 ClaudeSDKClient 连接
    - 会话状态管理
    - 钩子系统
    
    使用流程：
    1. start() - 初始化
    2. submit_async() / submit_with_callback() - 提交任务
    3. stop() - 关闭
    """
    
    def __init__(
        self,
        config: Optional[TaskAgentConfig] = None,
    ):
        """初始化
        
        Args:
            config: 配置对象（默认使用全局配置）
        """
        self._config = config or get_config()
        
        # 钩子管理器
        self._hooks = HookManager()
        
        # SessionClient 映射（session_id -> SessionClient）
        self._session_clients: Dict[str, SessionClient] = {}
        self._clients_lock = asyncio.Lock()
        
        # SDK UUID → 自定义 key 的反向映射（用于 delete 时 ID 解析）
        self._sdk_sid_to_custom_key: Dict[str, str] = {}
        
        # 任务 Futures
        self._task_futures: Dict[str, asyncio.Future] = {}

        # 任务 asyncio Task 对象（用于取消执行中的任务）
        self._task_objects: Dict[str, asyncio.Task] = {}
        
        # 运行状态
        self._running = False
        self._cleanup_task: Optional[asyncio.Task] = None
        
        # 空闲客户端超时（秒）：超过此时间未使用的客户端会被断开
        self._idle_client_timeout = self._config.session_idle_timeout / 2  # 比会话超时短一半
    
    # ===== 生命周期 =====
    
    async def start(self) -> None:
        """启动 Agent
        
        1. 设置环境变量
        2. 初始化 skills
        3. 启动会话管理器
        4. 启动客户端清理任务
        """
        if self._running:
            logger.warning("[TaskAgent] 已在运行中")
            return
        
        logger.info("[TaskAgent] 启动中...")
        
        # 设置环境变量
        self._config.setup_env()
        
        # 初始化 SkillManager（统一管理 skills 配置和状态）
        try:
            skills_dir = self._config.skills_dir_path
            init_skill_manager(
                skills_dir=skills_dir,
                config_dir=self._config.claude_dir_path,
            )
            logger.info("[TaskAgent] SkillManager 已初始化")
        except Exception as e:
            logger.warning(f"[TaskAgent] SkillManager 初始化失败: {e}")
        
        # 添加默认日志钩子
        self._hooks.add_hook(LoggingHook())
        
        # 启动客户端清理任务
        self._running = True
        self._cleanup_task = asyncio.create_task(self._cleanup_idle_clients_loop())
        
        # 启动会话摘要扫描任务（后台扫描需要提取的会话）
        self._summary_scan_task = asyncio.create_task(self._summary_scan_loop())
        
        logger.info("[TaskAgent] 启动完成")
    
    async def stop(self) -> None:
        """停止 Agent"""
        if not self._running:
            return
        
        logger.info("[TaskAgent] 停止中...")
        
        self._running = False
        
        # 取消清理任务
        if self._cleanup_task:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass
            self._cleanup_task = None
        
        # 取消会话摘要扫描任务
        if hasattr(self, '_summary_scan_task') and self._summary_scan_task:
            self._summary_scan_task.cancel()
            try:
                await self._summary_scan_task
            except asyncio.CancelledError:
                pass
            self._summary_scan_task = None
        
        # 断开所有客户端连接
        await self._disconnect_all_clients()
        
        # 清空等待队列
        for future in self._task_futures.values():
            if not future.done():
                future.set_exception(RuntimeError("Agent 已停止"))
        self._task_futures.clear()

        # 取消正在执行的任务
        for task_id, task in list(self._task_objects.items()):
            if not task.done():
                task.cancel()
        self._task_objects.clear()

        logger.info("[TaskAgent] 已停止")
    
    async def _disconnect_all_clients(self) -> None:
        """断开所有客户端连接"""
        async with self._clients_lock:
            for session_id, client in list(self._session_clients.items()):
                try:
                    await client.disconnect()
                except Exception as e:
                    logger.warning(f"[TaskAgent] 断开客户端异常: {session_id}, error={e}")
            self._session_clients.clear()
            self._sdk_sid_to_custom_key.clear()
    
    async def _cleanup_idle_clients_loop(self) -> None:
        """定期清理空闲的客户端连接"""
        while self._running:
            try:
                await asyncio.sleep(60.0)  # 每分钟检查一次
                await self._cleanup_idle_clients()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"[TaskAgent] 清理循环异常: {e}")
    
    async def _summary_scan_loop(self) -> None:
        """会话摘要扫描循环

        定期扫描数据库，检查是否有会话需要提取摘要。
        仅记录日志，实际的摘要提取由 AI 通过 MCP 工具完成。
        """
        try:
            # 先等 10 秒让系统完全启动
            await asyncio.sleep(10.0)
            
            while self._running:
                try:
                    from .session_summarizer import scan_all_sessions
                    results = scan_all_sessions()
                    if results:
                        logger.info(
                            f"[TaskAgent] 📋 发现 {len(results)} 个会话需要提取摘要, "
                            f"AI 将在下次对话中处理"
                        )
                except Exception as e:
                    logger.warning(f"[TaskAgent] 会话摘要扫描异常: {e}")
                
                # 60 分钟扫描一次
                await asyncio.sleep(3600.0)
        except asyncio.CancelledError:
            logger.info("[TaskAgent] 会话摘要扫描任务已取消")
        except Exception as e:
            logger.error(f"[TaskAgent] 会话摘要扫描循环异常: {e}")

    async def _cleanup_idle_clients(self) -> int:
        """清理空闲超时的客户端"""
        now = time.time()
        to_disconnect: List[str] = []
        
        async with self._clients_lock:
            for session_id, client in self._session_clients.items():
                if client.is_idle and (now - client.last_used) > self._idle_client_timeout:
                    to_disconnect.append(session_id)
            
            for session_id in to_disconnect:
                client = self._session_clients.get(session_id)
                try:
                    if client:
                        await client.disconnect()
                except Exception:
                    pass
                if client and client._sdk_session_id and client._sdk_session_id != session_id:
                    self._sdk_sid_to_custom_key.pop(client._sdk_session_id, None)
                del self._session_clients[session_id]
        
        if to_disconnect:
            logger.info(f"[TaskAgent] 清理空闲客户端: {len(to_disconnect)} 个")
        
        return len(to_disconnect)
    
    # ===== 钩子管理 =====
    
    def add_hook(self, hook: AgentHook) -> None:
        """添加钩子"""
        self._hooks.add_hook(hook)
    
    def remove_hook(self, hook: AgentHook) -> None:
        """移除钩子"""
        self._hooks.remove_hook(hook)
    
    def clear_hooks(self) -> None:
        """清空所有钩子"""
        self._hooks.clear_hooks()

    async def _get_can_use_tool_handler(self):
        """从注册的 hooks 中提取 SDK can_use_tool 回调

        查找 WebSocketHook 实例，用其 create_permission_handler() 创建
        适配 SDK CanUseTool 签名的回调，用于统一处理工具权限。
        """
        from .websocket_hook import WebSocketHook
        for hook in self._hooks._hooks:
            if isinstance(hook, WebSocketHook):
                logger.debug("[TaskAgent] 找到 WebSocketHook，创建 can_use_tool 回调")
                return await hook.create_permission_handler()
        logger.debug("[TaskAgent] 未找到 WebSocketHook，跳过 can_use_tool")
        return None
    
    # ===== 客户端管理 =====
    
    async def get_or_create_client(
        self,
        session_id: str,
        model_override: Optional[str] = None,
    ) -> SessionClient:
        """获取或创建 SessionClient
        
        Args:
            session_id: 会话 ID（可以是自定义 key 或 SDK UUID）
            model_override: 可选的模型覆盖（如果不同于当前 client 的模型则重建）
        
        Returns:
            SessionClient 实例
        """
        async with self._clients_lock:
            if session_id in self._session_clients:
                client = self._session_clients[session_id]
                # 检查连接是否还活着，以及模型是否匹配
                if client.is_connected:
                    current_model = client.options_dict.get("model", "")
                    if model_override and current_model and model_override != current_model:
                        # 模型变了，断开旧 client 重建
                        logger.info(
                            f"[TaskAgent] 模型切换: {current_model} -> {model_override}, "
                            f"session={session_id}"
                        )
                        await client.disconnect()
                        del self._session_clients[session_id]
                    else:
                        return client
                else:
                    # 连接已断开，移除并重建
                    del self._session_clients[session_id]
            
            # 创建新的 SessionClient
            can_use_tool_handler = await self._get_can_use_tool_handler()
            options_dict = self._config.to_sdk_options(
                can_use_tool=can_use_tool_handler,
            )
            # 应用模型覆盖
            if model_override:
                options_dict["model"] = model_override
            
            # 如果 session_id 是 SDK UUID，设置 resume 以加载历史上下文
            import re
            UUID_RE = re.compile(
                r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',
                re.IGNORECASE,
            )
            if UUID_RE.match(session_id):
                options_dict['resume'] = session_id
                logger.info(f"[TaskAgent] 恢复历史会话: {session_id}")
            
            client = SessionClient(
                session_id=session_id,
                options_dict=options_dict,
                hooks=self._hooks,
                task_agent=self,
            )
            
            await client.connect()
            self._session_clients[session_id] = client
            return client
    
    async def disconnect_client(self, session_id: str) -> bool:
        """断开指定会话的客户端
        
        Args:
            session_id: 会话 ID
        
        Returns:
            是否成功断开
        """
        async with self._clients_lock:
            client = self._session_clients.pop(session_id, None)
            if client:
                await client.disconnect()
                return True
            return False
    
    # ===== 异步提交接口 =====
    
    async def submit_async(
        self,
        prompt: str,
        session_id: Optional[str] = None,
        continue_session: bool = False,
        metadata: Optional[Dict[str, Any]] = None,
        model_override: Optional[str] = None,
    ) -> Tuple[str, asyncio.Future]:
        """提交任务（异步接口）
        
        立即返回 (task_id, result_future)。
        
        Args:
            prompt: 用户输入
            session_id: 会话 ID（可选，用于多轮对话）
            continue_session: 是否继续上一轮会话（同一 session_id）
            metadata: 任务元数据（可选）
            model_override: 可选的模型覆盖（用于模型切换）
        
        Returns:
            (task_id, future): 任务 ID 和结果 Future
        """
        if not self._running:
            raise RuntimeError("Agent 未启动")
        
        # session_id 必须由外部传入（SDK session_id）
        if not session_id:
            raise RuntimeError("session_id 不能为空，请先通过 session:new 创建新对话")
        
        # 生成任务 ID
        task_id = generate_task_id()
        
        # 创建结果 Future
        future: asyncio.Future = asyncio.get_event_loop().create_future()
        self._task_futures[task_id] = future

        # 后台执行（不阻塞调用方）
        task_obj = asyncio.create_task(self._execute_with_session(
            task_id=task_id,
            prompt=prompt,
            session_id=session_id,
            continue_session=continue_session,
            metadata=metadata or {},
            future=future,
            model_override=model_override,
        ))
        self._task_objects[task_id] = task_obj

        # 任务完成后自动清理
        def _on_task_done(t: asyncio.Task) -> None:
            self._task_objects.pop(task_id, None)
        task_obj.add_done_callback(_on_task_done)

        logger.info(
            f"[TaskAgent] 任务已提交: {task_id[:8]}..., "
            f"session={session_id}, continue={continue_session}"
            + (f", model={model_override}" if model_override else "")
        )
        
        return task_id, future
    
    async def submit_with_callback(
        self,
        prompt: str,
        callback: Callable[[TaskResult], None],
        session_id: Optional[str] = None,
        continue_session: bool = False,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        """提交任务（回调接口）
        
        立即返回 task_id，结果通过 callback 返回。
        
        Args:
            prompt: 用户输入
            callback: 结果回调函数
            session_id: 会话 ID
            continue_session: 是否继续会话
            metadata: 任务元数据
        
        Returns:
            task_id: 任务 ID
        """
        task_id, future = await self.submit_async(
            prompt=prompt,
            session_id=session_id,
            continue_session=continue_session,
            metadata=metadata,
        )
        
        async def wrapper():
            try:
                result = await future
                if callback:
                    if asyncio.iscoroutinefunction(callback):
                        await callback(result)
                    else:
                        callback(result)
            except Exception as e:
                logger.error(f"[TaskAgent] 回调执行失败: {e}")
        
        asyncio.create_task(wrapper())
        return task_id
    
    async def submit_and_wait(
        self,
        prompt: str,
        session_id: Optional[str] = None,
        continue_session: bool = False,
        timeout: Optional[float] = None,
    ) -> TaskResult:
        """提交任务并等待结果（同步接口）
        
        Args:
            prompt: 用户输入
            session_id: 会话 ID
            continue_session: 是否继续会话
            timeout: 超时时间（默认使用配置）
        
        Returns:
            TaskResult: 执行结果
        """
        timeout = timeout or self._config.timeout
        task_id, future = await self.submit_async(
            prompt=prompt,
            session_id=session_id,
            continue_session=continue_session,
        )
        
        try:
            result = await asyncio.wait_for(future, timeout=timeout)
            return result
        except asyncio.TimeoutError:
            self._task_futures.pop(task_id, None)
            return TaskResult.error_result(
                task_id=task_id,
                error=f"任务超时 ({timeout}s)",
            )

    # ===== 任务中断（软中断，session 保持） =====

    async def interrupt_task(self, task_id: str) -> bool:
        """中断正在执行的任务（使用 SDK interrupt，不销毁 session）

        Args:
            task_id: 要中断的任务 ID

        Returns:
            是否成功发送中断信号
        """
        # 找出对应的 client 并发送中断信号
        async with self._clients_lock:
            for client in self._session_clients.values():
                if client.current_task_id == task_id and client.is_running:
                    try:
                        await client.interrupt()
                        logger.info(f"[TaskAgent] ⏸️ 已发送中断信号: task={task_id[:8]}...")
                        return True
                    except Exception as e:
                        logger.error(f"[TaskAgent] ❌ 发送中断信号失败: {e}")
                        return False
        
        logger.warning(f"[TaskAgent] 中断失败，任务不存在或已完成: {task_id[:8]}...")
        return False

    async def interrupt_current_task(self, session_id: str) -> Optional[str]:
        """中断指定会话的当前运行任务

        Args:
            session_id: 会话 ID

        Returns:
            被中断的 task_id，如果没有则返回 None
        """
        async with self._clients_lock:
            client = self._session_clients.get(session_id)
            if not client or not client.is_running:
                logger.info(f"[TaskAgent] ⏸️ 会话无运行中任务: {session_id}")
                return None
            task_id = client.current_task_id
            if task_id:
                try:
                    await client.interrupt()
                    logger.info(f"[TaskAgent] ⏸️ 已中断会话任务: session={session_id}, task={task_id[:8]}...")
                    return task_id
                except Exception as e:
                    logger.error(f"[TaskAgent] ❌ 中断会话任务失败: {e}")
            return None
        return None

    # 保留旧接口兼容（内部调用 interrupt）
    async def cancel_task(self, task_id: str) -> bool:
        """[兼容] 取消任务（已改为中断，session 保持）"""
        return await self.interrupt_task(task_id)

    async def cancel_current_task(self, session_id: str) -> Optional[str]:
        """[兼容] 取消会话任务（已改为中断，session 保持）"""
        return await self.interrupt_current_task(session_id)

    # ===== 核心执行逻辑 =====
    
    async def _execute_with_session(
        self,
        task_id: str,
        prompt: str,
        session_id: str,
        continue_session: bool,
        metadata: Dict[str, Any],
        future: asyncio.Future,
        model_override: Optional[str] = None,
    ) -> None:
        """在指定会话中执行任务
        
        Args:
            task_id: 任务 ID
            prompt: 用户输入
            session_id: 会话 ID
            continue_session: 是否继续会话
            metadata: 任务元数据
            future: 结果 Future
            model_override: 可选的模型覆盖
        """
        start_time = time.time()
        
        # 从 metadata 提取图片数据
        images = metadata.pop("images", [])
        
        # Step 1: 获取或创建 SessionClient
        client = await self.get_or_create_client(session_id, model_override=model_override)
        
        # Step 2: 检查并等待会话空闲
        if not continue_session and client.is_running:
            idle = await client.wait_for_idle(timeout=self._config.timeout)
            if not idle:
                error_result = TaskResult.error_result(
                    task_id=task_id,
                    error="等待会话空闲超时",
                )
                if not future.done():
                    future.set_result(error_result)
                return
        
        # Step 3: 设置会话为运行中
        await client.set_running(task_id)
        
        # 钩子：任务开始
        await self._hooks.on_task_start(task_id, prompt)

        # 在执行前将图片预缓存到内存（供 read_image 工具使用）
        if images:
            try:
                from .image_cache import get_image_cache
                cache = get_image_cache()
                for img in images:
                    cache.set(
                        image_id=img.get("image_id", ""),
                        base64_data=img.get("base64_data", ""),
                        width=img.get("width", 0),
                        height=img.get("height", 0),
                        thumbnail=img.get("thumbnail", ""),
                        format=img.get("format", "jpeg"),
                    )
                logger.info(f"[TaskAgent] 图片已预缓存到内存: {len(images)} 张")
            except Exception as e:
                logger.warning(f"[TaskAgent] 图片预缓存失败: {e}")

        try:
            # Step 4: 执行（传入图片数据给 SDK）
            result = await client.execute(
                task_id=task_id,
                prompt=prompt,
                metadata=metadata,
                images=images,
            )

            # 同步到数据库（持久化）
            self._sync_to_db(client, prompt, result, images=images)

            # 钩子：任务完成
            await self._hooks.on_task_complete(task_id, result)

            if not future.done():
                future.set_result(result)

        except asyncio.CancelledError:
            # 兼容保留：asyncio cancel（旧代码路径）
            logger.info(f"[TaskAgent] ⏸️ 任务被取消: {task_id[:8]}...")
            cancelled_result = TaskResult.cancelled_result(
                task_id=task_id,
                session_id=session_id,
            )
            # ✅ 保存用户发送的内容（中断后仍可查看）
            self._sync_to_db(client, prompt, cancelled_result, images=images)
            await self._hooks.on_task_complete(task_id, cancelled_result)
            if not future.done():
                future.set_result(cancelled_result)

        except Exception as e:
            # 检查是否是 SDK interrupt 导致的异常
            if client._interrupted:
                logger.info(f"[TaskAgent] ⏸️ 任务被中断: {task_id[:8]}...")
                cancelled_result = TaskResult.cancelled_result(
                    task_id=task_id,
                    session_id=session_id,
                )
                # ✅ 保存用户发送的内容（中断后仍可查看）
                self._sync_to_db(client, prompt, cancelled_result, images=images)
                await self._hooks.on_task_complete(task_id, cancelled_result)
                if not future.done():
                    future.set_result(cancelled_result)
                return
            
            logger.exception(f"[TaskAgent] 执行异常: {task_id[:8]}...")
            error_result = TaskResult.error_result(
                task_id=task_id,
                error=str(e),
            )
            
            # 钩子：错误
            await self._hooks.on_error(task_id, str(e))
            await self._hooks.on_task_complete(task_id, error_result)
            
            if not future.done():
                future.set_result(error_result)
            
        finally:
            # Step 5: 设置会话为空闲
            await client.set_idle()
    
    def _sync_to_db(
        self,
        client: "SessionClient",
        prompt: str,
        result: "TaskResult",
        images: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        """将本轮对话同步到数据库（持久化）
        
        Args:
            client: SessionClient 实例
            prompt: 用户输入文本
            result: 执行结果
            images: 图片数据列表（可选），每项包含 image_id, thumbnail, width, height, format
        """
        logger.info(
            f"[TaskAgent] 🔄 _sync_to_db 开始 | "
            f"client_sdk_sid={client._sdk_session_id} | "
            f"result_session_id={result.metadata.get('session_id')} | "
            f"prompt_len={len(prompt)} | "
            f"result_success={result.success} | "
            f"result_content_len={len(result.content) if result.content else 0} | "
            f"tool_calls={len(result.metadata.get('tool_calls', []))} | "
            f"images={len(images) if images else 0} | "
            f"num_turns={result.metadata.get('num_turns', 1)}"
        )
        try:
            store = get_session_store()
            sdk_sid = client._sdk_session_id or result.metadata.get("session_id")

            if not sdk_sid:
                logger.warning(
                    f"[TaskAgent] ⚠️ _sync_to_db 跳过 | "
                    f"sdk_sid为空！client._sdk_session_id={client._sdk_session_id}, "
                    f"result.session_id={result.metadata.get('session_id')}"
                )
                return

            logger.info(
                f"[TaskAgent] 🔄 _sync_to_db | "
                f"使用 sdk_sid={sdk_sid} | "
                f"来源={'client._sdk_session_id' if client._sdk_session_id else 'result.metadata'}"
            )

            # 建立 SDK UUID → 自定义 key 的反向映射（用于 delete 时 ID 解析）
            custom_key = client.session_id
            if sdk_sid != custom_key:
                self._sdk_sid_to_custom_key[sdk_sid] = custom_key
                logger.debug(
                    f"[TaskAgent] 🔄 _sync_to_db 反向映射: "
                    f"{sdk_sid} → {custom_key}"
                )

            now = time.time()

            # 🔧 修复：查询 DB 中当前 session 已有的消息数量，用于计算正确的 turn_index
            # SDK 的 num_turns 是本轮对话的轮数（非累积值），不能直接用于 turn_index
            existing_msg_count = store.get_message_count(sdk_sid)
            logger.info(
                f"[TaskAgent] 🔄 _sync_to_db | "
                f"DB中已有消息数={existing_msg_count} | "
                f"SDK_num_turns={result.metadata.get('num_turns', 1)}"
            )
            
            # turn_index 从已有消息数开始递增
            user_turn_index = existing_msg_count
            assistant_turn_index = existing_msg_count + 1

            # 1. 同步 session 元数据
            logger.info(
                f"[TaskAgent] 📝 _sync_to_db 步骤1/4: upsert_session | "
                f"sdk_sid={sdk_sid} | "
                f"first_prompt={prompt[:80]} | "
                f"accumulated_turns={existing_msg_count // 2 + 1}"
            )
            store.upsert_session({
                "session_id": sdk_sid,
                "summary": prompt[:200] if prompt else "",
                "first_prompt": prompt,
                "last_modified": now,
                "created_at": result.metadata.get("created_at", now),
                "total_turns": existing_msg_count // 2 + 1,  # 累积轮数 = 已有消息数/2 + 本轮
                "total_cost_usd": result.metadata.get("total_cost_usd", 0.0),
                "metadata": result.metadata,
            })

            # 2. 保存 user 消息（含图片数据在 raw_message 中）
            raw_message = None
            if images:
                # 将图片数据嵌入 raw_message（只保存缩略图，原图在图片预览时从 ImageCache 获取）
                raw_message = json.dumps({
                    "content": prompt,
                    "images": [
                        {
                            "image_id": img.get("image_id", ""),
                            "thumbnail": img.get("thumbnail", ""),
                            "width": img.get("width", 0),
                            "height": img.get("height", 0),
                            "format": img.get("format", "webp"),
                        }
                        for img in images
                    ],
                }, ensure_ascii=False)
            
            logger.info(
                f"[TaskAgent] 💾 _sync_to_db 步骤2/4: save_message(user) | "
                f"sdk_sid={sdk_sid} | "
                f"turn_index={user_turn_index} (基于已有{existing_msg_count}条消息) | "
                f"has_images={images is not None and len(images) > 0}"
            )
            store.save_message(
                session_id=sdk_sid,
                msg_type="user",
                role="user",
                content=prompt,
                raw_message=raw_message,
                turn_index=user_turn_index,
            )

            # 2.5. 持久化图片到数据库（原图 + 缩略图）
            if images:
                from .image_cache import get_image_cache
                cache = get_image_cache()
                for img in images:
                    try:
                        cache.set_with_persist(
                            image_id=img.get("image_id", ""),
                            session_id=sdk_sid,
                            base64_data=img.get("base64_data", ""),
                            width=img.get("width", 0),
                            height=img.get("height", 0),
                            thumbnail=img.get("thumbnail", ""),
                            format=img.get("format", "jpeg"),
                        )
                        logger.debug(
                            f"[TaskAgent] 💾 图片已持久化: id={img.get('image_id', '')}, "
                            f"session={sdk_sid}"
                        )
                    except Exception as img_e:
                        logger.warning(f"[TaskAgent] 图片持久化失败: {img_e}")

            # 3. 保存 assistant 消息（仅工具调用和最终回复，不保存思考过程）
            if result.success:
                tool_calls = result.metadata.get("tool_calls", [])

                logger.info(
                    f"[TaskAgent] 💾 _sync_to_db 步骤3/4: save_message(assistant) | "
                    f"sdk_sid={sdk_sid} | "
                    f"tool_calls_count={len(tool_calls)} | "
                    f"has_content={result.content is not None and len(result.content) > 0}"
                )

                # 工具调用
                for tc in tool_calls:
                    store.save_message(
                        session_id=sdk_sid,
                        msg_type="tool_use",
                        role="assistant",
                        content=json.dumps(tc, ensure_ascii=False),
                        turn_index=assistant_turn_index,
                    )

                # 最终回复（含 panel_html）
                if result.content or result.panel_html:
                    raw_assistant = None
                    if result.panel_html:
                        raw_assistant = json.dumps({
                            "content": result.content,
                            "panel_html": result.panel_html,
                        }, ensure_ascii=False)
                    store.save_message(
                        session_id=sdk_sid,
                        msg_type="assistant",
                        role="assistant",
                        content=result.content or "",
                        raw_message=raw_assistant,
                        turn_index=assistant_turn_index,
                    )
            else:
                logger.warning(
                    f"[TaskAgent] ⚠️ _sync_to_db 步骤3/4 跳过 | "
                    f"result.success=False, 不保存assistant消息"
                )

            # 验证保存结果
            total_msgs = store.get_message_count(sdk_sid)
            expected_msgs = existing_msg_count + 2  # 期望：原消息数 + user + assistant
            logger.info(
                f"[TaskAgent] ✅ _sync_to_db 步骤4/4: 已完成 | "
                f"sdk_sid={sdk_sid} | "
                f"DB中总消息数={total_msgs} | "
                f"期望={expected_msgs} | "
                f"验证={'通过' if total_msgs >= expected_msgs else '⚠️ 可能丢失了' + str(expected_msgs - total_msgs) + '条'}"
            )
            
            # 4. 保存跨 session 记忆索引（供 AI 自主检索）
            self._save_context_memory(
                sdk_sid=sdk_sid,
                prompt=prompt,
                num_turns=existing_msg_count // 2 + 1,
                tool_calls=result.metadata.get("tool_calls", []),
            )
        except Exception as e:
            logger.error(f"[TaskAgent] ❌ _sync_to_db 失败 | error={e}")
    
    def _save_context_memory(
        self,
        sdk_sid: str,
        prompt: str,
        num_turns: int,
        tool_calls: list,
    ) -> None:
        """保存跨 session 上下文记忆索引
        
        条件：对话轮数 >= 2 且有可提取的关键词（由 save_memory_index 内部判断）
        """
        try:
            from .context_memory import save_memory_index
            
            tool_names = list({tc.get("tool", "") for tc in tool_calls if tc.get("tool")})
            save_memory_index(
                session_id=sdk_sid,
                summary=prompt[:500] if prompt else "",  # 首条用户 prompt 作为摘要
                message_count=num_turns,
                tool_names=tool_names,
            )
        except Exception as e:
            logger.warning(f"[TaskAgent] 保存 context_memory 失败: {e}")

    # ===== Sessions 管理 API =====
    
    async def list_sessions(
        self,
        directory: Optional[str] = None,
        limit: Optional[int] = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """列出会话（使用 SDK 的 list_sessions）
        
        Args:
            directory: 项目目录（默认使用当前目录）
            limit: 最大返回数
            offset: 偏移量
        
        Returns:
            会话信息列表
        """
        try:
            from claude_agent_sdk import list_sessions
            
            cwd = directory or self._config.effective_cwd
            sessions = list_sessions(
                directory=cwd,
                limit=limit,
                offset=offset,
            )
            
            return [
                {
                    "session_id": s.session_id,
                    "summary": s.summary,
                    "last_modified": s.last_modified,
                    "file_size": s.file_size,
                    "custom_title": s.custom_title,
                    "first_prompt": s.first_prompt,
                    "git_branch": s.git_branch,
                    "cwd": s.cwd,
                    "tag": s.tag,
                    "created_at": s.created_at,
                }
                for s in sessions
            ]
        except Exception as e:
            logger.warning(f"[TaskAgent] list_sessions 失败: {e}")
            # 回退到 DB 缓存
            store = get_session_store()
            return store.list_sessions(limit=limit or 50, offset=offset)
    
    async def get_session_messages(
        self,
        session_id: str,
        directory: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """获取会话历史消息（使用 SDK 的 get_session_messages）
        
        Args:
            session_id: 会话 ID
            directory: 项目目录
        
        Returns:
            消息列表
        """
        try:
            store = get_session_store()
            return store.get_messages(session_id)
        except Exception as e:
            logger.warning(f"[TaskAgent] get_session_messages 失败: {e}")
            return []
    
    async def get_session_info(
        self,
        session_id: str,
        directory: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """获取会话信息（使用 SDK 的 get_session_info）
        
        Args:
            session_id: 会话 ID
            directory: 项目目录
        
        Returns:
            会话信息字典
        """
        try:
            from claude_agent_sdk import get_session_info
            
            cwd = directory or self._config.effective_cwd
            info = get_session_info(session_id=session_id, directory=cwd)
            
            if info:
                return {
                    "session_id": info.session_id,
                    "summary": info.summary,
                    "last_modified": info.last_modified,
                    "file_size": info.file_size,
                    "custom_title": info.custom_title,
                    "first_prompt": info.first_prompt,
                    "git_branch": info.git_branch,
                    "cwd": info.cwd,
                    "tag": info.tag,
                    "created_at": info.created_at,
                }
            return None
        except Exception as e:
            logger.warning(f"[TaskAgent] get_session_info 失败: {e}")
            return None
    
    async def delete_session(
        self,
        session_id: str,
    ) -> bool:
        """删除会话
        
        删除 SDK 存储的会话记录、本地 SessionManager 中的会话、
        以及数据库中的 sessions / messages / context_memory 记录。
        
        Args:
            session_id: 会话 ID（可以是自定义 key 或 SDK UUID）
        
        Returns:
            是否删除成功
        """
        logger.info(
            f"[TaskAgent] 🗑️ delete_session 开始 | "
            f"session_id={session_id}"
        )
        try:
            from claude_agent_sdk import delete_session as sdk_delete_session
            
            # 先断开 SessionClient（同时获取 SDK UUID 用于数据库清理）
            sdk_sid = await self._disconnect_and_get_sdk_sid(session_id)
            logger.info(
                f"[TaskAgent] 🗑️ delete_session | "
                f"session_id={session_id} | "
                f"SDK_UUID={sdk_sid or 'N/A'}"
            )
            
            # 删除 SDK 会话
            logger.info(
                f"[TaskAgent] 🗑️ delete_session 步骤1: SDK删除 | "
                f"session_id={session_id}"
            )
            sdk_delete_session(session_id)
            logger.info(
                f"[TaskAgent] ✅ delete_session SDK删除成功 | "
                f"session_id={session_id}"
            )
            
            # 断开 SessionClient 连接
            logger.info(
                f"[TaskAgent] 🗑️ delete_session 步骤2: 断开客户端 | "
                f"session_id={session_id}"
            )
            # SessionClient 已在 _disconnect_and_get_sdk_sid 中断开
            logger.info(
                f"[TaskAgent] ✅ delete_session 内存清理完成 | "
                f"session_id={session_id}"
            )
            
            # 清理数据库记录
            logger.info(
                f"[TaskAgent] 🗑️ delete_session 步骤3: 数据库清理 | "
                f"清理目标={sdk_sid or session_id}"
            )
            self._delete_from_db(sdk_sid or session_id)
            
            logger.info(
                f"[TaskAgent] ✅ delete_session 完成 | "
                f"session_id={session_id} | "
                f"SDK_UUID={sdk_sid or 'N/A'}"
            )
            return True
        except Exception as e:
            logger.error(
                f"[TaskAgent] ❌ delete_session 失败 | "
                f"session_id={session_id} | error={e}"
            )
            # 仍然尝试清理 DB
            self._delete_from_db(session_id)
            return False
    
    async def _disconnect_and_get_sdk_sid(self, session_id: str) -> Optional[str]:
        """断开 SessionClient 并获取 SDK UUID
        
        支持两种 ID 格式：
        - 自定义 key（如 session_5d03dab0）：直接从 _session_clients 查找
        - SDK UUID（如 0ca9af47-...）：通过反向映射 _sdk_sid_to_custom_key 查找
        
        Args:
            session_id: 会话 ID
        
        Returns:
            SDK 的真实 UUID，或 None
        """
        async with self._clients_lock:
            logger.info(
                f"[TaskAgent] 🔌 _disconnect_and_get_sdk_sid | "
                f"session_id={session_id} | "
                f"_session_clients keys={list(self._session_clients.keys())} | "
                f"_sdk_sid_to_custom_key keys={list(self._sdk_sid_to_custom_key.keys())}"
            )
            
            client = self._session_clients.pop(session_id, None)
            if not client:
                # 尝试通过反向映射查找（传入的是 SDK UUID）
                custom_key = self._sdk_sid_to_custom_key.pop(session_id, None)
                if custom_key:
                    logger.info(
                        f"[TaskAgent] 🔌 反向映射命中: {session_id} → {custom_key}"
                    )
                    client = self._session_clients.pop(custom_key, None)
            
            if client:
                sdk_sid = client._sdk_session_id or session_id
                # 清理反向映射中的旧条目
                if sdk_sid and sdk_sid in self._sdk_sid_to_custom_key:
                    self._sdk_sid_to_custom_key.pop(sdk_sid, None)
                
                logger.info(
                    f"[TaskAgent] 🔌 _disconnect_and_get_sdk_sid | "
                    f"session_id={session_id} | "
                    f"sdk_sid={sdk_sid} | "
                    f"is_connected={client.is_connected}"
                )
                try:
                    await client.disconnect()
                    logger.info(
                        f"[TaskAgent] 🔌 已断开SessionClient | "
                        f"session_id={session_id}"
                    )
                except Exception as e:
                    logger.warning(
                        f"[TaskAgent] ⚠️ 断开SessionClient异常 | "
                        f"session_id={session_id} | error={e}"
                    )
                return sdk_sid
            
            logger.info(
                f"[TaskAgent] 🔌 _disconnect_and_get_sdk_sid | "
                f"session_id={session_id} | "
                f"SessionClient不存在，跳过断开"
            )
            return None
    
    def _delete_from_db(self, sdk_sid: str) -> None:
        """清理数据库中的 session 相关记录
        
        Args:
            sdk_sid: SDK 的真实 UUID
        """
        logger.info(
            f"[TaskAgent] 🗑️ _delete_from_db 开始 | "
            f"sdk_sid={sdk_sid}"
        )
        try:
            store = get_session_store()
            
            # 先查询当前消息数
            msg_count = store.get_message_count(sdk_sid)
            logger.info(
                f"[TaskAgent] 🗑️ _delete_from_db | "
                f"sdk_sid={sdk_sid} | "
                f"当前DB中消息数={msg_count}"
            )
            
            # 1. 软删除 sessions 表
            logger.info(
                f"[TaskAgent] 🗑️ _delete_from_db 步骤1: sessions软删除 | "
                f"sdk_sid={sdk_sid}"
            )
            store.delete_session(sdk_sid)
            
            # 2. 硬删除 messages 表
            logger.info(
                f"[TaskAgent] 🗑️ _delete_from_db 步骤2: messages硬删除 | "
                f"sdk_sid={sdk_sid}"
            )
            store.delete_messages(sdk_sid)
            
            # 3. 硬删除 context_memory 表
            logger.info(
                f"[TaskAgent] 🗑️ _delete_from_db 步骤3: context_memory硬删除 | "
                f"sdk_sid={sdk_sid}"
            )
            store.delete_context_memory(sdk_sid)
            
            # 4. 硬删除 images 表
            logger.info(
                f"[TaskAgent] 🗑️ _delete_from_db 步骤4: images硬删除 | "
                f"sdk_sid={sdk_sid}"
            )
            img_count = store.delete_images(sdk_sid)
            logger.info(
                f"[TaskAgent] 🗑️ _delete_from_db 已删除 {img_count} 张图片 | "
                f"sdk_sid={sdk_sid}"
            )
            
            # 验证删除结果
            msg_count_after = store.get_message_count(sdk_sid)
            logger.info(
                f"[TaskAgent] ✅ _delete_from_db 完成 | "
                f"sdk_sid={sdk_sid} | "
                f"删除后消息数={msg_count_after} | "
                f"验证={'通过' if msg_count_after == 0 else '⚠️ 仍有' + str(msg_count_after) + '条残留'}"
            )
        except Exception as e:
            logger.error(
                f"[TaskAgent] ❌ _delete_from_db 失败 | "
                f"sdk_sid={sdk_sid} | error={e}"
            )
    
    async def create_new_session(
        self,
        model_override: Optional[str] = None,
    ) -> Optional[str]:
        """创建新对话
        
        流程：
        1. 发送 "/new" 指令给 Claude SDK
        2. 获取 SDK 返回的新 session_id
        3. 清理 SDK 中 summary="/clear" 的旧空会话（排除新创建的）
        4. 返回新的 session_id
        
        Args:
            model_override: 可选的模型覆盖
        
        Returns:
            新的 SDK session_id，或 None 表示失败
        """
        logger.info("[TaskAgent] 🆕 create_new_session 开始")
        
        try:
            from claude_agent_sdk import ClaudeSDKClient, ClaudeAgentOptions
            from claude_agent_sdk.types import ResultMessage
            from claude_agent_sdk import delete_session as sdk_delete_session
            
            # 1. 创建临时 Client 发送 /new 指令
            can_use_tool_handler = await self._get_can_use_tool_handler()
            options_dict = self._config.to_sdk_options(
                can_use_tool=can_use_tool_handler,
            )
            if model_override:
                options_dict["model"] = model_override
            
            options = ClaudeAgentOptions(**options_dict)
            temp_client = ClaudeSDKClient(options)
            await temp_client.connect()
            
            new_session_id: Optional[str] = None
            
            try:
                # 发送 /new 指令
                async def new_command_stream():
                    yield {
                        "type": "user",
                        "message": {"role": "user", "content": "/new"},
                        "parent_tool_use_id": None,
                        "session_id": None,
                    }
                await temp_client.query(new_command_stream())
                
                # 接收响应，捕获 session_id
                async for message in temp_client.receive_response():
                    if isinstance(message, ResultMessage):
                        new_session_id = message.session_id
                        logger.info(
                            f"[TaskAgent] 🆕 /new 完成，session_id={new_session_id}"
                        )
                        break
                
            finally:
                await temp_client.disconnect()
            
            if not new_session_id:
                logger.error("[TaskAgent] ❌ create_new_session: 未获取到 session_id")
                return None
            
            # 2. 清理 SDK 中 summary="/clear" 的空会话（排除新创建的）
            try:
                sessions = await self.list_sessions(limit=200)
                to_delete = [
                    s for s in sessions
                    if s.get("summary") == "/clear"
                    and s.get("session_id") != new_session_id
                ]
                
                if to_delete:
                    logger.info(
                        f"[TaskAgent] 🧹 清理 {len(to_delete)} 个 /clear 空会话"
                    )
                    for s in to_delete:
                        try:
                            sdk_delete_session(s["session_id"])
                            logger.debug(
                                f"[TaskAgent] 🧹 已删除空会话: {s['session_id']}"
                            )
                        except Exception as e:
                            logger.warning(
                                f"[TaskAgent] ⚠️ 删除空会话失败: {s['session_id']}, {e}"
                            )
            except Exception as e:
                logger.warning(f"[TaskAgent] ⚠️ 清理空会话时出错: {e}")
            
            logger.info(
                f"[TaskAgent] ✅ create_new_session 完成: {new_session_id}"
            )
            return new_session_id
            
        except Exception as e:
            logger.exception(f"[TaskAgent] ❌ create_new_session 失败: {e}")
            return None
    
    async def fork_session(
        self,
        session_id: str,
    ) -> Optional[str]:
        """分叉会话
        
        创建会话的一个副本，生成新的 session_id。
        
        Args:
            session_id: 源会话 ID
        
        Returns:
            新会话的 session_id
        """
        try:
            from claude_agent_sdk import fork_session
            
            result = await fork_session(session_id)
            
            if result and result.new_session_id:
                logger.info(f"[TaskAgent] 分叉会话: {session_id} -> {result.new_session_id}")
                return result.new_session_id
            
            return None
        except Exception as e:
            logger.warning(f"[TaskAgent] fork_session 失败: {e}")
            return None
    
    async def rename_session(
        self,
        session_id: str,
        new_name: str,
    ) -> bool:
        """重命名会话
        
        Args:
            session_id: 会话 ID
            new_name: 新名称
        
        Returns:
            是否成功
        """
        try:
            from claude_agent_sdk import rename_session
            
            await rename_session(session_id, new_name)
            logger.info(f"[TaskAgent] 重命名会话: {session_id} -> '{new_name}'")
            return True
        except Exception as e:
            logger.warning(f"[TaskAgent] rename_session 失败: {e}")
            return False
    
    async def tag_session(
        self,
        session_id: str,
        tag: str,
    ) -> bool:
        """标记会话
        
        Args:
            session_id: 会话 ID
            tag: 标签
        
        Returns:
            是否成功
        """
        try:
            from claude_agent_sdk import tag_session
            
            await tag_session(session_id, tag)
            logger.info(f"[TaskAgent] 标记会话: {session_id} -> '{tag}'")
            return True
        except Exception as e:
            logger.warning(f"[TaskAgent] tag_session 失败: {e}")
            return False
    
    # ===== 输出解析 =====
    
    def _parse_output(self, text: str) -> Tuple[str, Optional[Dict[str, Any]]]:
        """解析 LLM 输出，提取 content 和 panel_html
        
        支持三种格式：
        1. 【Panel】格式（Skill 定义格式）：
           【Panel】
           content: ...
           html:
           <!DOCTYPE html>...
           【/Panel】
            
        2. Panel 格式（Markdown 分隔）：
           ---
           ## content（语音播报文本）
           ...
           ---
           ## html（前端展示内容）
           ```html
           ...
           ```
           ---
            
        3. JSON 格式：
           {"content": "...", "panel_html": {...}}
        """
        if not text:
            return "", None
        
        text = text.strip()
        
        # ⭐ 优先尝试【Panel】格式（Skill 定义格式）
        import re
        bracket_panel_match = re.search(r'【Panel】(.*?)【/Panel】', text, re.DOTALL)
        if bracket_panel_match:
            content, panel_html = self._parse_bracket_panel_format(bracket_panel_match.group(1))
            if content or panel_html:
                logger.info(f"[TaskAgent] 解析【Panel】格式成功: content_len={len(content)}, html_len={len(panel_html.get('html', '')) if panel_html else 0}")
                return content, panel_html
        
        # ⭐ 尝试 Markdown 分隔格式
        if "---" in text and ("## content" in text.lower() or "## html" in text.lower()):
            content, panel_html = self._parse_panel_format(text)
            if content or panel_html:
                return content, panel_html
        
        # 去除 ```json 包裹
        if text.startswith("```json"):
            text = text[7:]
            if text.endswith("```"):
                text = text[:-3]
            text = text.strip()
        
        # 尝试解析 JSON
        if text.startswith("{"):
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    content = parsed.get("content", text)
                    panel_html = parsed.get("panel_html")
                    if isinstance(panel_html, str):
                        try:
                            panel_html = json.loads(panel_html)
                        except json.JSONDecodeError:
                            pass
                    return content, panel_html
            except json.JSONDecodeError:
                pass
        
        return text, None
    
    def _parse_panel_format(self, text: str) -> Tuple[str, Optional[Dict[str, Any]]]:
        """解析 Panel 格式输出"""
        import re
        
        content = ""
        panel_html = None
        
        # 提取 content 部分
        content_patterns = [
            r'##\s*content[^:]*:\s*\n(.*?)(?=\n---|\n##\s*html|\Z)',
            r'##\s*content\s*\n(.*?)(?=\n---|\n##\s*html|\Z)',
        ]
        for pattern in content_patterns:
            content_match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
            if content_match:
                content = content_match.group(1).strip()
                break
        
        # 提取 html 部分
        html_match = re.search(
            r'```html\s*\n(.*?)\n```',
            text, re.DOTALL
        )
        if html_match:
            html_content = html_match.group(1).strip()
            panel_html = {"html": html_content}
            logger.info(f"[TaskAgent] 解析 Panel 格式成功: content_len={len(content)}, html_len={len(html_content)}")
        
        return content, panel_html
    
    def _parse_bracket_panel_format(self, text: str) -> Tuple[str, Optional[Dict[str, Any]]]:
        """解析【Panel】格式输出"""
        import re
        
        content = ""
        panel_html = None
        
        # 提取 content: 后的内容
        content_match = re.search(
            r'content:\s*(.*?)(?=\nhtml:)',
            text, re.DOTALL
        )
        if content_match:
            content = content_match.group(1).strip()
        
        # 提取 html: 后的内容
        html_match = re.search(
            r'html:\s*\n(.*)',
            text, re.DOTALL
        )
        if html_match:
            html_content = html_match.group(1).strip()
            panel_html = {
                "html": html_content,
                "duration": 0,
            }
        
        return content, panel_html
    
    # ===== 统计 =====
    
    async def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        async with self._clients_lock:
            client_count = len(self._session_clients)
            connected_count = sum(1 for c in self._session_clients.values() if c.is_connected)
        
        return {
            "running": self._running,
            "config": {
                "enabled": self._config.enabled,
                "model": self._config.model or "default",
                "max_turns": self._config.max_turns,
                "timeout": self._config.timeout,
            },
            "clients": {
                "total": client_count,
                "connected": connected_count,
                "idle_timeout": self._idle_client_timeout,
            },
            "pending_futures": len(self._task_futures),
        }


# ===== 全局实例 =====
_agent: Optional[TaskAgent] = None


def get_task_agent() -> TaskAgent:
    """获取 TaskAgent 实例"""
    global _agent
    if _agent is None:
        _agent = TaskAgent()
    return _agent


async def start_task_agent() -> TaskAgent:
    """启动 TaskAgent"""
    agent = get_task_agent()
    await agent.start()
    return agent


async def stop_task_agent() -> None:
    """停止 TaskAgent"""
    global _agent
    if _agent:
        await _agent.stop()
        _agent = None