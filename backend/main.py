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
import json
from pathlib import Path

from loguru import logger

from backend.server.server import BackendServer, create_server
from backend.server.ws_manager import get_ws_manager
from backend.database.db import init_db, close_db
from backend.database.session_store import get_session_store


def setup_backend_logging():
    """配置后端日志系统
    
    日志输出到 {CLAUDE_CONFIG_DIR}/logs/backend.log
    同时保留控制台输出。
    """
    # 确定配置目录
    claude_config_dir = os.getenv("CLAUDE_CONFIG_DIR", "")
    if not claude_config_dir:
        # 开发环境回退
        claude_config_dir = str(Path(__file__).parent / ".claude")
    
    logs_dir = Path(claude_config_dir) / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    
    log_file = logs_dir / "backend.log"
    
    # 移除默认的 stderr handler（loguru 默认有一个）
    logger.remove()
    
    # 添加控制台输出（带颜色）
    logger.add(
        sys.stderr,
        format="<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | <level>{level: <8}</level> | <level>{message}</level>",
        level="DEBUG",
        colorize=True,
    )
    
    # 添加文件输出（完整详细日志，包含文件名和行号）
    logger.add(
        str(log_file),
        format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name}:{function}:{line} | {message}",
        level="DEBUG",
        rotation="10 MB",      # 10MB 自动轮转
        retention="7 days",    # 保留 7 天
        encoding="utf-8",
        enqueue=True,          # 异步写入，不阻塞
    )
    
    logger.info(f"[Logging] ========== 后端启动 ==========")
    logger.info(f"[Logging] CLAUDE_CONFIG_DIR = {claude_config_dir}")
    logger.info(f"[Logging] 日志文件: {log_file}")
    logger.info(f"[Logging] 日志文件是否存在: {log_file.exists()}")
    logger.info(f"[Logging] Python 版本: {sys.version}")
    logger.info(f"[Logging] 工作目录: {os.getcwd()}")
    logger.info(f"[Logging] sys.path[0]: {sys.path[0]}")
    
    return str(log_file)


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
            from backend.core.agent import TaskAgent, get_task_agent
            from backend.core.websocket_hook import WebSocketHook
            from backend.server.message_types import MessageType
            from backend.core.config import get_config

            self._agent = get_task_agent()
            config = get_config()
            await self._agent.start()

            # 添加 WebSocket 钩子（复用上面的 config）
            ws_manager = get_ws_manager()
            self._ws_hook = WebSocketHook(
                ws_manager=ws_manager,
                auto_approve_tools=getattr(config, 'auto_approve_tools', self._auto_approve_tools),
            )
            self._agent.add_hook(self._ws_hook)

            # 注册任务处理器
            self._server.set_task_handler(self._handle_task_submit)

            # 注册 session 管理处理器（使用抽取的独立模块）
            from backend.handlers.session_handlers import SessionHandlers
            self._session_handlers = SessionHandlers(
                agent_getter=lambda: get_task_agent()
            )
            self._session_handlers.register_all(ws_manager)

            # 注册模型列表处理器
            ws_manager.register_message_handler(
                MessageType.MODEL_LIST,
                self._handle_model_list,
            )

            # 注册桌面控制响应处理器
            ws_manager.register_message_handler(
                MessageType.DESKTOP_RESPONSE,
                self._handle_desktop_response,
            )

            logger.info("[BackendApp] TaskAgent 已启动")
            
            # 启动模型能力检测（后台异步，不阻塞）
            try:
                from backend.services.model_capabilities import ModelCapabilities
                
                base_url = config.base_url if config else ""
                auth_token = config.auth_token if config else ""
                
                # 尝试从 API 获取所有可用模型
                models_to_check = []
                if base_url:
                    try:
                        import urllib.request as ur_req
                        url = f"{base_url.rstrip('/')}/v1/models"
                        req = ur_req.Request(url)
                        req.add_header("Authorization", f"Bearer {auth_token}")
                        with ur_req.urlopen(req, timeout=10) as resp:
                            body = json.loads(resp.read().decode())
                            raw_models = body.get("data", [])
                            models_to_check = [m["id"] for m in raw_models if isinstance(m, dict) and m.get("id")]
                    except Exception as e:
                        logger.warning(f"[BackendApp] 获取模型列表失败（用于检测）: {e}")
                
                # 确保当前模型也在检测列表中
                current_model = config.model if config else ""
                if current_model and current_model not in models_to_check:
                    models_to_check.insert(0, current_model)
                
                if models_to_check:
                    # 缓存模型 ID 列表，避免后续 _handle_model_list 重复请求 API
                    ModelCapabilities.set_model_ids(models_to_check)

                    # 先加载上次缓存
                    ModelCapabilities.load()
                    connected = ModelCapabilities.get_connected_models()
                    if connected:
                        logger.info(f"[BackendApp] 加载历史缓存: {len(connected)} 个已连接模型")

                    # 如果缓存新鲜（4 小时内更新过），直接广播，跳过检测
                    if ModelCapabilities.is_fresh(max_age_hours=4) and connected:
                        logger.info(
                            f"[BackendApp] 缓存新鲜 (<4h)，跳过模型检测，"
                            f"直接使用 {len(connected)} 个已连接模型"
                        )
                        asyncio.create_task(
                            self._broadcast_cached_capabilities(
                                connected=connected,
                                current_model=current_model,
                            )
                        )
                    else:
                        # 缓存过期或不存在，后台检测
                        asyncio.create_task(
                            self._detect_models_and_broadcast(
                                models=models_to_check,
                                base_url=base_url,
                                auth_token=auth_token,
                            )
                        )
                else:
                    logger.info("[BackendApp] 无可检测的模型，跳过能力检测")
                    
            except Exception as e:
                logger.warning(f"[BackendApp] 模型能力检测启动失败: {e}")
            
        except ImportError as e:
            logger.warning(f"[BackendApp] TaskAgent 未启动（SDK 不可用）: {e}")
        except Exception as e:
            logger.warning(f"[BackendApp] TaskAgent 启动失败: {e}")

    async def _detect_models_and_broadcast(
        self,
        models: list,
        base_url: str,
        auth_token: str,
    ) -> None:
        """检测模型能力，完成后主动广播更新到前端"""
        try:
            from backend.services.model_capabilities import ModelCapabilities
            from backend.server.message_types import WSMessage, MessageType
            from backend.core.config import get_config

            await ModelCapabilities.detect_all(
                models=models,
                base_url=base_url,
                auth_token=auth_token,
            )

            # 检测完成后，获取过滤后的模型列表并广播给前端
            connected = ModelCapabilities.get_connected_models()
            ws_manager = get_ws_manager()
            config = get_config()
            current_model = config.model if config else ""
            
            # 如果前端已连接，主动推送更新后的模型列表
            msg = WSMessage(
                type=MessageType.MODEL_LIST,
                data={
                    "models": connected,
                    "current": current_model,
                },
            ).to_json()
            await ws_manager.broadcast(msg)
            logger.info(
                f"[BackendApp] 模型检测完成，推送更新: "
                f"{len(connected)} 个可连通模型"
            )
            
            # 广播 capabilities:ready 通知前端可以开始新对话
            ready_msg = WSMessage(
                type=MessageType.CAPABILITIES_READY,
                data={"ready": True},
            ).to_json()
            await ws_manager.broadcast(ready_msg)
            logger.info("[BackendApp] 已广播 capabilities:ready")
        except Exception as e:
            logger.exception(f"[BackendApp] 模型检测后推送失败: {e}")

    async def _broadcast_cached_capabilities(
        self,
        connected: list,
        current_model: str = "",
    ) -> None:
        """直接广播缓存的模型能力（跳过在线检测）

        当缓存新鲜时（<4h），直接复用上次检测结果，无需重新在线检测。
        前端收到后即可展示模型列表并自动创建会话。
        """
        try:
            from backend.server.message_types import WSMessage, MessageType

            ws_manager = get_ws_manager()

            # 推送模型列表（仅连通模型）
            msg = WSMessage(
                type=MessageType.MODEL_LIST,
                data={
                    "models": connected,
                    "current": current_model,
                },
            ).to_json()
            await ws_manager.broadcast(msg)
            logger.info(
                f"[BackendApp] 从缓存推送模型列表: "
                f"{len(connected)} 个可连通模型"
            )

            # 广播 capabilities:ready 通知前端可以开始新对话
            ready_msg = WSMessage(
                type=MessageType.CAPABILITIES_READY,
                data={"ready": True},
            ).to_json()
            await ws_manager.broadcast(ready_msg)
            logger.info("[BackendApp] 已广播 capabilities:ready（来自缓存）")
        except Exception as e:
            logger.exception(f"[BackendApp] 缓存能力广播失败: {e}")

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

        # 将图片数据传入 metadata（agent._execute_with_session 会提取）
        images = data.get("images", [])
        if images:
            metadata["images"] = images
            logger.info(f"[BackendApp] 收到图片: {len(images)} 张")

        # 提取前端选择的模型
        model_override = data.get("metadata", {}).get("model")
        if model_override:
            logger.info(f"[BackendApp] 前端指定模型: {model_override}")

        logger.info(
            f"[BackendApp] 收到任务: prompt={prompt[:50]}..., "
            f"session={session_id}, continue={continue_session}"
        )

        try:
            from backend.server.message_types import TaskResultData

            task_id, future = await self._agent.submit_async(
                prompt=prompt,
                session_id=session_id,
                continue_session=continue_session,
                metadata=metadata,
                model_override=model_override,
            )

            asyncio.create_task(self._wait_for_result(task_id, future))

        except Exception as e:
            logger.exception(f"[BackendApp] 任务提交失败: {e}")
            ws_manager = get_ws_manager()
            await ws_manager.broadcast_system_error(error=f"任务提交失败: {e}")

    async def _wait_for_result(self, task_id: str, future: asyncio.Future) -> None:
        """等待任务结果并广播"""
        try:
            from backend.server.message_types import TaskResultData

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
                session_id=result.session_id,
                cancelled=result.cancelled,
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

    # ===== 桌面控制响应处理器 =====

    async def _handle_desktop_response(self, data: dict) -> None:
        """处理前端返回的桌面控制响应"""
        request_id = data.get("requestId", "")
        if not request_id:
            return

        try:
            from backend.tools.desktop_client import get_desktop_client
            client = get_desktop_client()
            client.handle_response(request_id, data)
        except Exception as e:
            logger.exception(f"[BackendApp] desktop:response 路由失败: {e}")

    # ===== 模型列表处理器 =====

    @staticmethod
    def _fetch_model_ids(base_url: str, auth_token: str) -> list:
        """从 API 获取所有可用模型 ID 列表"""
        import urllib.request
        url = f"{base_url.rstrip('/')}/v1/models"
        req = urllib.request.Request(url)
        req.add_header("Authorization", f"Bearer {auth_token}")
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = json.loads(resp.read().decode())
            raw_models = body.get("data", [])
            return [m["id"] for m in raw_models if isinstance(m, dict) and m.get("id")]

    def _build_model_list_response(self, models: list, current_model: str) -> str:
        """构建模型列表响应消息"""
        try:
            from backend.services.model_capabilities import ModelCapabilities
            connected = ModelCapabilities.get_connected_models()
            if connected:
                models = [m for m in models if m in connected]
        except Exception:
            pass

        from backend.server.message_types import WSMessage, MessageType
        msg = WSMessage(
            type=MessageType.MODEL_LIST,
            data={"models": models, "current": current_model},
        )
        return msg.to_json()

    async def _handle_model_list(self, data: dict) -> None:
        """获取可用模型列表并推送到前端

        优先使用启动时缓存的模型 ID 列表（由 _start_agent 预先从 /v1/models 拉取），
        避免每次前端连接时重复请求 API。缓存为空时才回退到实时请求。
        """
        ws_manager = get_ws_manager()
        config = self._agent._config if self._agent else None
        base_url = config.base_url if config else ""
        auth_token = config.auth_token if config else ""
        current_model = config.model if config else ""

        # 优先使用缓存的模型 ID 列表（启动时已从 /v1/models 获取）
        from backend.services.model_capabilities import ModelCapabilities
        cached_ids = ModelCapabilities.get_model_ids()

        if cached_ids:
            # 快速路径：使用缓存，无需额外 API 请求
            msg = self._build_model_list_response(cached_ids, current_model)
            await ws_manager.broadcast(msg)
            return

        # 缓存为空时回退到实时请求
        if not base_url:
            fallback = ["deepseek-v4-pro"]
            if current_model and current_model not in fallback:
                fallback.insert(0, current_model)
            msg = self._build_model_list_response(fallback, current_model)
            await ws_manager.broadcast(msg)
            return

        try:
            models = self._fetch_model_ids(base_url, auth_token)
            # 拉取成功后缓存，后续请求直接使用
            ModelCapabilities.set_model_ids(models)
            msg = self._build_model_list_response(models, current_model)
            await ws_manager.broadcast(msg)
        except Exception as e:
            logger.warning(f"[BackendApp] 获取模型列表失败: {e}")
            await ws_manager.broadcast_system_error(error=f"获取模型列表失败: {e}")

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
                pass

        logger.info("[BackendApp] 运行中（按 Ctrl+C 停止）...")
        await stop_event.wait()
        await self.stop()


def _setup_windows_event_loop_fix():
    """抑制 Windows ProactorEventLoop 的良性 ConnectionResetError"""
    if sys.platform != "win32":
        return

    def _custom_exception_handler(loop, context):
        exception = context.get("exception")
        if isinstance(exception, ConnectionResetError):
            return
        loop.default_exception_handler(context)

    logging.getLogger("asyncio").setLevel(logging.WARNING)
    loop = asyncio.get_event_loop()
    loop.set_exception_handler(_custom_exception_handler)


async def main():
    """主函数"""
    setup_backend_logging()
    
    from backend.core.config import get_config

    port = int(os.getenv("BACKEND_PORT", "8765"))
    host = os.getenv("BACKEND_HOST", "127.0.0.1")

    config = get_config()
    auto_approve = config.auto_approve_tools

    _setup_windows_event_loop_fix()

    init_db()

    app = BackendApp(port=port, host=host, auto_approve_tools=auto_approve)
    await app.start()

    try:
        await app.run_forever()
    finally:
        try:
            from backend.services import vision_service
            vision_service.cleanup()
            logger.info("[BackendApp] Vision 服务已清理")
        except Exception as e:
            logger.warning(f"[BackendApp] Vision 清理失败: {e}")
        
        close_db()


if __name__ == "__main__":
    asyncio.run(main())