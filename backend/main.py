"""
Backend 启动入口

启动 WebSocket 服务器 + TaskAgent，提供 /health 端点。

使用方式：
    python -m backend.main

环境变量：
    BACKEND_PORT=8765
    BACKEND_HOST=localhost
    TASK_AGENT_AUTO_APPROVE=false
"""

import asyncio
import os
import signal
import sys
import logging

from loguru import logger

from .server import BackendServer, create_server
from .ws_manager import get_ws_manager


class BackendApp:
    """后端应用

    整合 WebSocket 服务器（含 /health）和 TaskAgent。

    使用方式：
        app = BackendApp()
        await app.start()
        await app.run_forever()
    """

    def __init__(
        self,
        port: int = 8765,
        host: str = "127.0.0.1",
        auto_approve_tools: bool = False,
    ):
        self._port = port
        self._host = host
        self._auto_approve_tools = auto_approve_tools

        self._server: "BackendServer | None" = None
        self._agent = None
        self._ws_hook = None
        self._running = False

    async def start(self) -> None:
        """启动后端应用"""
        if self._running:
            logger.warning("[BackendApp] 已在运行")
            return

        logger.info("[BackendApp] 启动中...")

        # 1. 启动 WebSocket 服务器（含 /health）
        self._server = create_server(port=self._port, host=self._host)
        await self._server.start()

        # 2. 尝试启动 TaskAgent（可选，SDK 未安装则跳过）
        await self._start_agent()

        self._running = True
        logger.info(
            f"[BackendApp] 已启动 "
            f"(health: http://{self._host}:{self._port}/health, "
            f"ws: ws://{self._host}:{self._port})"
        )

    async def _start_agent(self) -> None:
        """尝试启动 TaskAgent（如果 SDK 可用）"""
        try:
            from .agent import TaskAgent, get_task_agent
            from .websocket_hook import WebSocketHook

            self._agent = get_task_agent()
            await self._agent.start()

            # 添加 WebSocket 钩子
            ws_manager = get_ws_manager()
            self._ws_hook = WebSocketHook(
                ws_manager=ws_manager,
                auto_approve_tools=self._auto_approve_tools,
            )
            self._agent.add_hook(self._ws_hook)

            # 注册任务处理器
            self._server.set_task_handler(self._handle_task_submit)

            logger.info("[BackendApp] TaskAgent 已启动")
        except ImportError as e:
            logger.warning(f"[BackendApp] TaskAgent 未启动（SDK 不可用）: {e}")
        except Exception as e:
            logger.warning(f"[BackendApp] TaskAgent 启动失败: {e}")

    async def stop(self) -> None:
        """停止后端应用"""
        if not self._running:
            return

        logger.info("[BackendApp] 停止中...")

        self._running = False

        if self._server:
            await self._server.stop()
            self._server = None

        if self._agent:
            try:
                await self._agent.stop()
            except Exception:
                pass
            self._agent = None

        logger.info("[BackendApp] 已停止")

    async def _handle_task_submit(self, data: dict) -> None:
        """处理任务提交"""
        prompt = data.get("prompt", "")
        if not prompt:
            logger.warning("[BackendApp] 任务提交缺少 prompt")
            return

        session_id = data.get("session_id")
        continue_session = data.get("continue_session", False)
        metadata = data.get("metadata", {})

        logger.info(f"[BackendApp] 收到任务: prompt={prompt[:50]}...")

        try:
            from .message_types import TaskResultData

            task_id, future = await self._agent.submit_async(
                prompt=prompt,
                session_id=session_id,
                continue_session=continue_session,
                metadata=metadata,
            )

            asyncio.create_task(self._wait_for_result(task_id, future))

        except Exception as e:
            logger.exception(f"[BackendApp] 任务提交失败: {e}")
            ws_manager = get_ws_manager()
            await ws_manager.broadcast_system_error(error=f"任务提交失败: {e}")

    async def _wait_for_result(self, task_id: str, future: asyncio.Future) -> None:
        """等待任务结果并广播"""
        try:
            from .message_types import TaskResultData

            result = await future
            ws_manager = get_ws_manager()
            result_data = TaskResultData(
                task_id=result.task_id,
                success=result.success,
                content=result.content,
                panel_html=result.panel_html,
                error=result.error,
                duration_ms=result.duration_ms,
                num_turns=result.num_turns,
            )
            await ws_manager.broadcast_task_result(result_data)

            # 如果有 HTML 面板，自动发送 html:show 让前端弹出
            if result.panel_html and result.panel_html.get("html"):
                await ws_manager.broadcast_html_show(
                    html=result.panel_html["html"],
                    duration=result.panel_html.get("duration", 0),
                )

        except Exception as e:
            logger.exception(f"[BackendApp] 任务执行异常: {e}")
            ws_manager = get_ws_manager()
            await ws_manager.broadcast_system_error(
                error=f"任务执行异常: {e}",
                details={"task_id": task_id},
            )

    async def run_forever(self) -> None:
        """运行直到收到停止信号"""
        stop_event = asyncio.Event()

        def signal_handler():
            logger.info("[BackendApp] 收到停止信号")
            stop_event.set()

        loop = asyncio.get_event_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, signal_handler)
            except NotImplementedError:
                pass  # Windows 不支持

        logger.info("[BackendApp] 运行中（按 Ctrl+C 停止）...")
        await stop_event.wait()
        await self.stop()


def _setup_windows_event_loop_fix():
    """抑制 Windows ProactorEventLoop 的良性 ConnectionResetError

    当 HTTP 客户端（如 Electron 的 /health 轮询）关闭连接时，
    Windows 的 ProactorEventLoop 会将 TCP RST 报告为 ConnectionResetError。
    这是正常行为，不需要在日志中看到。
    """
    if sys.platform != "win32":
        return

    def _custom_exception_handler(loop, context):
        exception = context.get("exception")
        if isinstance(exception, ConnectionResetError):
            # Windows TCP RST 是良性行为，静默抑制
            return
        # 其他异常用默认处理器
        loop.default_exception_handler(context)

    # 抑制 asyncio 自身的 "socket.send() raised exception" 日志
    logging.getLogger("asyncio").setLevel(logging.WARNING)

    loop = asyncio.get_event_loop()
    loop.set_exception_handler(_custom_exception_handler)


async def main():
    """主函数"""
    from .config import get_config

    port = int(os.getenv("BACKEND_PORT", "8765"))
    host = os.getenv("BACKEND_HOST", "127.0.0.1")

    # 从 config 对象读取 auto_approve_tools（优先级：环境变量 > settings.json > 默认值）
    config = get_config()
    auto_approve = config.auto_approve_tools

    _setup_windows_event_loop_fix()

    app = BackendApp(port=port, host=host, auto_approve_tools=auto_approve)
    await app.start()
    await app.run_forever()


if __name__ == "__main__":
    asyncio.run(main())