"""
WebSocket 服务器

提供 WebSocket 服务器 + HTTP /health 端点，用于前后端通信。
"""

import asyncio
import json
from http import HTTPStatus
from typing import Optional, Callable, Dict, Any
from loguru import logger

try:
    import websockets
    from websockets.server import serve, WebSocketServerProtocol
    HAS_WEBSOCKETS = True
except ImportError:
    HAS_WEBSOCKETS = False
    logger.warning("[Server] websockets 库未安装，请运行: pip install websockets")

from backend.server.ws_manager import AgentWSManager, get_ws_manager
from backend.server.message_types import MessageType, WSMessage


class BackendServer:
    """后端 WebSocket 服务器（含 /health HTTP 端点）

    使用方式：
        server = BackendServer(port=8765)
        await server.start()

        # ... 运行中 ...

        await server.stop()
    """

    def __init__(
        self,
        port: int = 8765,
        host: str = "localhost",
        ws_manager: Optional[AgentWSManager] = None,
    ):
        """初始化服务器

        Args:
            port: 监听端口
            host: 监听地址
            ws_manager: WebSocket 管理器（默认使用全局实例）
        """
        if not HAS_WEBSOCKETS:
            raise RuntimeError("websockets 库未安装，请运行: pip install websockets")

        self._port = port
        self._host = host
        self._ws_manager = ws_manager or get_ws_manager()

        # 服务器实例
        self._server = None
        self._running = False

        # 任务处理器
        self._task_handler: Optional[Callable] = None

        logger.info(f"[BackendServer] 初始化: ws://{host}:{port}")

    # ===== HTTP /health 处理 =====

    async def _health_handler(self, path: str, request_headers):
        """处理 HTTP 请求（用于健康检查）

        非 WebSocket 路径返回 HTTP 响应。
        """
        if path == "/health":
            return (
                HTTPStatus.OK,
                [("Content-Type", "application/json")],
                json.dumps({"status": "ok", "service": "backend"}).encode(),
            )
        # WS 升级请求和非 /health HTTP 请求：返回 None 放行
        return None

    # ===== 任务处理注册 =====

    def set_task_handler(self, handler: Callable) -> None:
        """设置任务处理器

        Args:
            handler: 异步函数，接收 TaskSubmitMessage 数据
        """
        self._task_handler = handler

        # 注册到 ws_manager
        self._ws_manager.register_message_handler(
            MessageType.TASK_SUBMIT,
            handler,
        )
        self._ws_manager.register_message_handler(
            MessageType.TASK_CANCEL,
            self._handle_task_cancel,
        )

        logger.info("[BackendServer] 已设置任务处理器")

    async def _handle_task_cancel(self, data: Dict[str, Any]) -> None:
        """处理任务取消请求"""
        task_id = data.get("task_id")
        session_id = data.get("session_id")

        try:
            from backend.core.agent import get_task_agent
            agent = get_task_agent()
        except Exception:
            logger.warning("[BackendServer] 取消失败: TaskAgent 不可用")
            return

        if task_id:
            logger.info(f"[BackendServer] 收到取消任务请求: {task_id[:8]}...")
            await agent.cancel_task(task_id)
        elif session_id:
            logger.info(f"[BackendServer] 收到取消会话请求: {session_id}")
            cancelled_id = await agent.cancel_current_task(session_id)
            if cancelled_id:
                logger.info(f"[BackendServer] 已取消会话任务: {cancelled_id[:8]}...")
            else:
                logger.info(f"[BackendServer] 会话无运行中的任务: {session_id}")
        else:
            # 没有指定任务/会话，尝试取消任意运行中的任务
            logger.info("[BackendServer] 收到取消请求（无指定）")
            async with agent._clients_lock:
                for sid, client in list(agent._session_clients.items()):
                    if client.is_running:
                        tid = client.current_task_id
                        if tid:
                            await agent.cancel_task(tid)
                            return
            logger.info("[BackendServer] 没有运行中的任务可取消")

    # ===== 生命周期 =====

    async def start(self) -> None:
        """启动服务器"""
        if self._running:
            logger.warning("[BackendServer] 服务器已在运行")
            return

        logger.info(f"[BackendServer] 启动: ws://{self._host}:{self._port}")

        self._running = True

        # 启动 WebSocket 服务器（通过 process_request 支持 /health HTTP）
        self._server = await serve(
            self._handle_connection,
            self._host,
            self._port,
            process_request=self._health_handler,
        )

        logger.info(f"[BackendServer] 已启动 (health: http://{self._host}:{self._port}/health)")

    async def stop(self) -> None:
        """停止服务器"""
        if not self._running:
            return

        logger.info("[BackendServer] 停止中...")

        self._running = False

        if self._server:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

        logger.info("[BackendServer] 已停止")

    # ===== 连接处理 =====

    async def _handle_connection(
        self,
        websocket: "WebSocketServerProtocol",
    ) -> None:
        """处理 WebSocket 连接

        Args:
            websocket: WebSocket 连接对象
        """
        client_addr = websocket.remote_address
        logger.info(f"[BackendServer] 新连接: {client_addr}")

        # 添加到管理器
        self._ws_manager.add_connection(websocket)

        try:
            # 发送欢迎消息
            await self._send_welcome(websocket)

            # 如果模型能力已就绪，补发 capabilities:ready（解决前端晚连竞态）
            try:
                from backend.services.model_capabilities import ModelCapabilities
                if ModelCapabilities.get_connected_models():
                    from backend.server.message_types import MessageType, WSMessage
                    await websocket.send(WSMessage(
                        type=MessageType.CAPABILITIES_READY,
                        data={"ready": True},
                    ).to_json())
                    logger.debug(f"[BackendServer] 补发 capabilities:ready → {client_addr}")
            except Exception:
                pass

            # 消息循环
            async for message in websocket:
                logger.info(f"[BackendServer] 📥 收到前端消息: {message[:300]}")
                try:
                    await self._ws_manager.handle_message(message)
                except Exception as e:
                    logger.exception(f"[BackendServer] 消息处理异常: {e}")

        except websockets.exceptions.ConnectionClosed as e:
            logger.debug(f"[BackendServer] 连接关闭: {client_addr}, reason={e.reason}")
        except Exception as e:
            logger.exception(f"[BackendServer] 连接异常: {e}")
        finally:
            # 从管理器移除
            self._ws_manager.remove_connection(websocket)

    async def _send_welcome(self, websocket: "WebSocketServerProtocol") -> None:
        """发送欢迎消息"""
        welcome = WSMessage(
            type=MessageType.SYSTEM_STATUS,
            data={
                "status": "connected",
                "message": "Welcome to Backend Server",
            },
        )
        await websocket.send(welcome.to_json())

    # ===== 便捷方法 =====

    @property
    def ws_manager(self) -> AgentWSManager:
        """获取 WebSocket 管理器"""
        return self._ws_manager

    @property
    def is_running(self) -> bool:
        """服务器是否运行中"""
        return self._running

    @property
    def connection_count(self) -> int:
        """当前连接数"""
        return self._ws_manager.get_connection_count()


# ===== 便捷函数 =====

def create_server(
    port: int = 8765,
    host: str = "localhost",
) -> BackendServer:
    """创建后端服务器

    Args:
        port: 监听端口
        host: 监听地址

    Returns:
        BackendServer 实例
    """
    return BackendServer(port=port, host=host)