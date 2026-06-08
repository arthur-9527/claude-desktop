"""
Task Agent 核心实现

封装 Claude Agent SDK，提供：
- 异步任务提交（立即返回 task_id）
- 会话连续性支持
- 钩子系统集成
- 流式执行与结果收集

使用方式：
    agent = TaskAgent()
    await agent.start()
    
    # 异步提交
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
    SessionState,
    generate_task_id,
)
from .config import get_config, TaskAgentConfig
from .session_manager import SessionManager, get_session_manager
from .hooks import AgentHook, HookManager, LoggingHook
from .skill_tools import init_skills, build_skills_system_prompt


class TaskAgent:
    """Task Agent 核心类
    
    功能：
    - 异步任务提交（立即返回）
    - 会话状态管理
    - 钩子系统
    - SDK 调用封装
    
    使用流程：
    1. start() - 初始化
    2. submit_async() / submit_with_callback() - 提交任务
    3. stop() - 关闭
    """
    
    def __init__(
        self,
        config: Optional[TaskAgentConfig] = None,
        session_manager: Optional[SessionManager] = None,
    ):
        """初始化
        
        Args:
            config: 配置对象（默认使用全局配置）
            session_manager: 会话管理器（默认使用全局实例）
        """
        self._config = config or get_config()
        self._session_manager = session_manager or get_session_manager()
        
        # 钩子管理器
        self._hooks = HookManager()
        
        # 任务队列（串行执行）
        self._task_queue: Optional[asyncio.Queue] = None
        self._task_futures: Dict[str, asyncio.Future] = {}
        
        # 运行状态
        self._running = False
        self._consumer_task: Optional[asyncio.Task] = None
    
    # ===== 生命周期 =====
    
    async def start(self) -> None:
        """启动 Agent
        
        1. 设置环境变量
        2. 初始化 skills
        3. 启动会话管理器
        4. 启动消费循环
        """
        if self._running:
            logger.warning("[TaskAgent] 已在运行中")
            return
        
        logger.info("[TaskAgent] 启动中...")
        
        # 设置环境变量
        self._config.setup_env()
        
        # 初始化 skills（扫描 .claude/skills/ 目录）
        skills_dir = str(self._config.skills_dir_path.absolute())
        init_skills(skills_dir)
        
        # 启动会话管理器
        await self._session_manager.start()
        
        # 初始化任务队列
        self._task_queue = asyncio.Queue()
        self._task_futures.clear()
        
        # 添加默认日志钩子
        self._hooks.add_hook(LoggingHook())
        
        # 启动消费循环
        self._running = True
        self._consumer_task = asyncio.create_task(self._consume_loop())
        
        logger.info("[TaskAgent] 启动完成")
    
    async def stop(self) -> None:
        """停止 Agent"""
        if not self._running:
            return
        
        logger.info("[TaskAgent] 停止中...")
        
        self._running = False
        
        # 取消消费循环
        if self._consumer_task:
            self._consumer_task.cancel()
            try:
                await self._consumer_task
            except asyncio.CancelledError:
                pass
            self._consumer_task = None
        
        # 清空等待队列
        for future in self._task_futures.values():
            if not future.done():
                future.set_exception(RuntimeError("Agent 已停止"))
        self._task_futures.clear()
        
        # 停止会话管理器
        await self._session_manager.stop()
        
        logger.info("[TaskAgent] 已停止")
    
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
    
    # ===== 异步提交接口 =====
    
    async def submit_async(
        self,
        prompt: str,
        session_id: Optional[str] = None,
        continue_session: bool = False,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Tuple[str, asyncio.Future]:
        """提交任务（异步接口）
        
        立即返回 (task_id, result_future)。
        
        Args:
            prompt: 用户输入
            session_id: 会话 ID（可选）
            continue_session: 是否继续上一轮会话
            metadata: 任务元数据（可选）
        
        Returns:
            (task_id, future): 任务 ID 和结果 Future
        """
        if not self._running:
            raise RuntimeError("Agent 未启动")
        
        # 生成任务 ID
        task_id = generate_task_id()
        
        # 创建结果 Future
        future: asyncio.Future = asyncio.get_event_loop().create_future()
        self._task_futures[task_id] = future
        
        # 入队
        await self._task_queue.put({
            "task_id": task_id,
            "prompt": prompt,
            "session_id": session_id,
            "continue_session": continue_session,
            "metadata": metadata or {},
            "future": future,
        })
        
        logger.info(
            f"[TaskAgent] 任务已入队: {task_id[:8]}..., "
            f"session={session_id}, continue={continue_session}"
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
    
    # ===== 会话状态查询 =====
    
    async def get_session_status(self, session_id: str) -> SessionStatus:
        """获取会话状态"""
        return await self._session_manager.get_status(session_id)
    
    async def is_session_idle(self, session_id: str) -> bool:
        """检查会话是否空闲"""
        return await self._session_manager.is_idle(session_id)
    
    async def wait_for_session_idle(
        self,
        session_id: str,
        timeout: Optional[float] = None,
    ) -> bool:
        """等待会话变为空闲"""
        return await self._session_manager.wait_for_idle(session_id, timeout)
    
    # ===== 消费循环 =====
    
    async def _consume_loop(self) -> None:
        """消费循环：从队列取任务，串行执行"""
        logger.info("[TaskAgent] 消费循环启动")
        
        while self._running:
            try:
                item = await asyncio.wait_for(self._task_queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue
            except asyncio.CancelledError:
                break
            
            task_id = item["task_id"]
            prompt = item["prompt"]
            session_id = item["session_id"]
            continue_session = item["continue_session"]
            metadata = item["metadata"]
            future = item["future"]
            
            if future.done():
                self._task_queue.task_done()
                continue
            
            try:
                result = await self._execute_task(
                    task_id=task_id,
                    prompt=prompt,
                    session_id=session_id,
                    continue_session=continue_session,
                    metadata=metadata,
                )
                if not future.done():
                    future.set_result(result)
            except Exception as e:
                logger.exception(f"[TaskAgent] 执行异常: {task_id[:8]}...")
                if not future.done():
                    future.set_result(TaskResult.error_result(
                        task_id=task_id,
                        error=str(e),
                    ))
            
            self._task_queue.task_done()
        
        logger.info("[TaskAgent] 消费循环停止")
    
    async def _execute_task(
        self,
        task_id: str,
        prompt: str,
        session_id: Optional[str],
        continue_session: bool,
        metadata: Dict[str, Any],
    ) -> TaskResult:
        """执行单个任务
        
        流程：
        1. 检查/创建会话
        2. 检查会话状态（是否运行中）
        3. 设置会话为运行中
        4. 调用 SDK
        5. 设置会话为空闲
        6. 返回结果
        """
        start_time = time.time()
        
        # Step 1: 获取或创建会话
        if session_id:
            session = await self._session_manager.get_or_create(session_id, metadata)
        else:
            session = None
        
        # Step 2: 检查会话状态
        if session and continue_session:
            if session.status == SessionStatus.RUNNING:
                return TaskResult.error_result(
                    task_id=task_id,
                    error="会话正在运行，请等待或选择中断",
                )
        elif session and not continue_session:
            # 不继续上一轮，等待会话空闲
            idle = await self._session_manager.wait_for_idle(
                session_id, timeout=self._config.timeout
            )
            if not idle:
                return TaskResult.error_result(
                    task_id=task_id,
                    error="等待会话空闲超时",
                )
        
        # Step 3: 设置会话为运行中
        if session_id:
            await self._session_manager.set_running(session_id, task_id)
        
        # 钩子：任务开始
        await self._hooks.on_task_start(task_id, prompt)
        
        try:
            # Step 4: 调用 SDK
            result = await self._call_sdk(
                task_id=task_id,
                prompt=prompt,
                session=session,
                continue_session=continue_session,
            )
            
            # 保存消息到会话历史
            if session_id:
                await self._session_manager.add_message(session_id, "user", prompt)
                if result.success:
                    await self._session_manager.add_message(session_id, "assistant", result.content)
            
            # 钩子：任务完成
            await self._hooks.on_task_complete(task_id, result)
            
            return result
            
        except Exception as e:
            error_result = TaskResult.error_result(
                task_id=task_id,
                error=str(e),
            )
            
            # 钩子：错误
            await self._hooks.on_error(task_id, str(e))
            await self._hooks.on_task_complete(task_id, error_result)
            
            return error_result
            
        finally:
            # Step 5: 设置会话为空闲
            if session_id:
                await self._session_manager.set_idle(session_id)
    
    async def _call_sdk(
        self,
        task_id: str,
        prompt: str,
        session: Optional[SessionState],
        continue_session: bool,
    ) -> TaskResult:
        """调用 Claude Agent SDK
        
        核心执行逻辑：
        1. 构建 Options
        2. 流式执行
        3. 收集结果
        4. 审批工具调用
        """
        from claude_agent_sdk import query, ClaudeAgentOptions
        from claude_agent_sdk.types import (
            AssistantMessage, TextBlock, ThinkingBlock,
            ToolUseBlock, ToolResultBlock, ResultMessage,
        )
        
        start_time = time.time()
        
        # 构建 Options
        options_dict = self._config.to_sdk_options()
        options = ClaudeAgentOptions(**options_dict)
        
        logger.info(
            f"[TaskAgent] 开始执行: {task_id[:8]}..., "
            f"model={self._config.model or 'default'}"
        )
        
        # 流式收集结果
        collected_text: List[str] = []
        thinking_steps: List[str] = []
        tool_calls: List[Dict[str, Any]] = []
        final_result: Optional[str] = None
        metadata: Dict[str, Any] = {}
        aborted = False
        
        try:
            async for message in query(prompt=prompt, options=options):
                # 检查是否被中止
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
                            # 工具调用审批
                            approved = await self._hooks.on_tool_use(
                                tool_name=block.name,
                                tool_input=block.input,
                                tool_id=block.id,
                            )
                            
                            if approved:
                                tool_calls.append({
                                    "tool": block.name,
                                    "input": block.input,
                                    "id": block.id,
                                })
                                logger.info(f"[TaskAgent] 工具批准: {block.name}")
                            else:
                                logger.warning(f"[TaskAgent] 工具拒绝: {block.name}")
                                aborted = True
                                # TODO: 如何中止 SDK 执行？
                                break
                        
                        elif isinstance(block, ToolResultBlock):
                            await self._hooks.on_tool_result(
                                tool_name="",
                                tool_result=block.content,
                                tool_id=block.tool_use_id,
                            )
                
                elif isinstance(message, ResultMessage):
                    final_result = message.result
                    metadata = {
                        "model": self._config.model or "default",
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
            logger.exception(f"[TaskAgent] SDK 异常: {task_id[:8]}...")
            return TaskResult.error_result(
                task_id=task_id,
                error=str(e),
                metadata={
                    "duration": time.time() - start_time,
                    "thinking_steps": thinking_steps,
                    "tool_calls": tool_calls,
                },
            )
        
        # 解析输出
        full_text = "".join(collected_text) or final_result or ""
        content, panel_html = self._parse_output(full_text)
        
        duration_ms = (time.time() - start_time) * 1000
        
        logger.info(
            f"[TaskAgent] 执行完成: {task_id[:8]}..., "
            f"turns={metadata.get('num_turns', 0)}, "
            f"duration={duration_ms:.0f}ms"
        )
        
        return TaskResult(
            task_id=task_id,
            success=not metadata.get("is_error", False) and not aborted,
            content=content,
            panel_html=panel_html,
            error=final_result if metadata.get("is_error") else ("任务被中止" if aborted else None),
            metadata=metadata,
            duration_ms=duration_ms,
            num_turns=metadata.get("num_turns", 0),
            total_cost_usd=metadata.get("total_cost_usd", 0.0),
            session_id=metadata.get("session_id"),
            stop_reason=metadata.get("stop_reason"),
        )
    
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
        """解析 Panel 格式输出
        
        格式示例：
        ---
        ## content（语音播报文本）
        明天上海多云转阴...
        ---
        ## html（前端展示内容）
        ```html
        <!DOCTYPE html>...
        ```
        ---
        """
        import re
        
        content = ""
        panel_html = None
        
        # 提取 content 部分：## content 到下一个 --- 或 ## html 之间的内容
        content_patterns = [
            r'##\s*content[^:]*:\s*\n(.*?)(?=\n---|\n##\s*html|\Z)',
            r'##\s*content\s*\n(.*?)(?=\n---|\n##\s*html|\Z)',
        ]
        for pattern in content_patterns:
            content_match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
            if content_match:
                content = content_match.group(1).strip()
                break
        
        # 提取 html 部分：```html ... ```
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
        """解析【Panel】格式输出
        
        格式示例：
        【Panel】
        content: 上海明天5月28日阴到多云...
        html:
        <!DOCTYPE html>
        <html>...
        </html>
        【/Panel】
        """
        import re
        
        content = ""
        panel_html = None
        
        # 提取 content: 到 html: 之间的内容
        content_match = re.search(
            r'content:\s*(.*?)(?=\nhtml:)',
            text, re.DOTALL
        )
        if content_match:
            content = content_match.group(1).strip()
        
        # 提取 html: 之后的所有内容（到【/Panel】之前，但已经在调用时截取了）
        html_match = re.search(
            r'html:\s*\n(.*)',
            text, re.DOTALL
        )
        if html_match:
            html_content = html_match.group(1).strip()
            panel_html = {
                "html": html_content,
                "duration": 0,  # 0 表示不自动关闭，用户手动关闭
            }
        
        return content, panel_html
    
    # ===== 统计 =====
    
    async def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        return {
            "running": self._running,
            "config": {
                "enabled": self._config.enabled,
                "model": self._config.model or "default",
                "max_turns": self._config.max_turns,
                "timeout": self._config.timeout,
            },
            "queue_size": self._task_queue.qsize() if self._task_queue else 0,
            "pending_futures": len(self._task_futures),
            "session_manager": await self._session_manager.get_stats(),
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