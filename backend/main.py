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

from .server import BackendServer, create_server
from .ws_manager import get_ws_manager
from .db import init_db, close_db
from .session_store import get_session_store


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
            from .agent import TaskAgent, get_task_agent
            from .websocket_hook import WebSocketHook
            from .message_types import MessageType
            from .config import get_config

            self._agent = get_task_agent()
            config = get_config()
            await self._agent.start()

            # 添加 WebSocket 钩子（从 config 读取 autoApproveTools）
            ws_manager = get_ws_manager()
            config = get_config()
            self._ws_hook = WebSocketHook(
                ws_manager=ws_manager,
                auto_approve_tools=getattr(config, 'auto_approve_tools', self._auto_approve_tools),
            )
            self._agent.add_hook(self._ws_hook)

            # 注册任务处理器
            self._server.set_task_handler(self._handle_task_submit)

            # 注册 session 管理处理器
            ws_manager.register_message_handler(
                MessageType.SESSION_LIST,
                self._handle_session_list,
            )
            ws_manager.register_message_handler(
                MessageType.SESSION_INFO,
                self._handle_session_info,
            )
            ws_manager.register_message_handler(
                MessageType.SESSION_MESSAGES,
                self._handle_session_messages,
            )
            ws_manager.register_message_handler(
                MessageType.SESSION_DELETE,
                self._handle_session_delete,
            )
            ws_manager.register_message_handler(
                MessageType.SESSION_FORK,
                self._handle_session_fork,
            )
            ws_manager.register_message_handler(
                MessageType.SESSION_RENAME,
                self._handle_session_rename,
            )
            ws_manager.register_message_handler(
                MessageType.SESSION_TAG,
                self._handle_session_tag,
            )
            ws_manager.register_message_handler(
                MessageType.SESSION_NEW,
                self._handle_session_new,
            )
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
                from .model_capabilities import ModelCapabilities
                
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
                    # 先加载上次缓存（如果有）
                    try:
                        ModelCapabilities.load()
                        connected = ModelCapabilities.get_connected_models()
                        if connected:
                            logger.info(f"[BackendApp] 加载历史缓存: {len(connected)} 个已连接模型")
                    except Exception:
                        pass
                    
                    # 后台检测，完成后自动广播更新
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
            from .model_capabilities import ModelCapabilities
            from .message_types import WSMessage, MessageType
            from .config import get_config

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
            from .message_types import TaskResultData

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

    # ===== Session 管理处理器 =====

    async def _handle_session_list(self, data: dict) -> None:
        """列出会话"""
        ws_manager = get_ws_manager()
        if not self._agent:
            await ws_manager.broadcast_system_error(error="Agent 未启动")
            return

        try:
            directory = data.get("directory")
            limit = data.get("limit", 50)
            offset = data.get("offset", 0)

            sessions = await self._agent.list_sessions(
                directory=directory,
                limit=limit,
                offset=offset,
            )

            from .message_types import WSMessage, MessageType
            msg = WSMessage(
                type=MessageType.SESSION_LIST,
                data={"sessions": sessions},
            ).to_json()
            await ws_manager.broadcast(msg)

        except Exception as e:
            logger.exception(f"[BackendApp] session:list 失败: {e}")
            await ws_manager.broadcast_system_error(error=f"列出会话失败: {e}")

    async def _handle_session_info(self, data: dict) -> None:
        """获取会话信息"""
        ws_manager = get_ws_manager()
        if not self._agent:
            await ws_manager.broadcast_system_error(error="Agent 未启动")
            return

        try:
            session_id = data.get("session_id", "")
            directory = data.get("directory")

            info = await self._agent.get_session_info(
                session_id=session_id,
                directory=directory,
            )

            from .message_types import WSMessage, MessageType
            msg = WSMessage(
                type=MessageType.SESSION_INFO,
                data={"session_id": session_id, "info": info},
            ).to_json()
            await ws_manager.broadcast(msg)

        except Exception as e:
            logger.exception(f"[BackendApp] session:info 失败: {e}")
            await ws_manager.broadcast_system_error(error=f"获取会话信息失败: {e}")

    async def _handle_session_messages(self, data: dict) -> None:
        """获取会话消息（优先从数据库读取）"""
        ws_manager = get_ws_manager()

        try:
            session_id = data.get("session_id", "")
            logger.info(
                f"[BackendApp] 📬 收到消息查询请求 | "
                f"session_id={session_id} | "
                f"directory={data.get('directory', 'N/A')}"
            )
            if not session_id:
                logger.warning("[BackendApp] ⚠️ session:messages 缺少 session_id")
                await ws_manager.broadcast_system_error(error="缺少 session_id")
                return

            # 优先从数据库读取（快速）
            store = get_session_store()
            msgs = store.get_messages(session_id)

            # 如果数据库中有数据，直接返回
            if msgs:
                logger.info(
                    f"[BackendApp] ✅ session:messages 从DB读取成功 | "
                    f"session_id={session_id} | count={len(msgs)}"
                )
                from .message_types import WSMessage, MessageType
                msg = WSMessage(
                    type=MessageType.SESSION_MESSAGES,
                    data={"session_id": session_id, "messages": msgs},
                ).to_json()
                await ws_manager.broadcast(msg)
                return

            # 数据库中没有，尝试从 SDK 读取并同步到 DB
            logger.info(
                f"[BackendApp] 🔄 session:messages DB为空，尝试SDK回退 | "
                f"session_id={session_id}"
            )
            if self._agent:
                directory = data.get("directory")
                sdk_messages = await self._agent.get_session_messages(
                    session_id=session_id,
                    directory=directory,
                )
                if sdk_messages:
                    logger.info(
                        f"[BackendApp] 📥 session:messages SDK返回消息 | "
                        f"session_id={session_id} | count={len(sdk_messages)}"
                    )
                    # 转换 SDK 格式为 store 格式并同步
                    store_msgs = []
                    for m in sdk_messages:
                        msg_type = m.get("type", "user")
                        msg_content = ""
                        if isinstance(m.get("message"), str):
                            msg_content = m["message"]
                        elif isinstance(m.get("message"), dict):
                            msg_content = m["message"].get("content", "")
                            if not msg_content:
                                msg_content = json.dumps(m["message"], ensure_ascii=False)

                        store_msgs.append({
                            "uuid": m.get("uuid"),
                            "type": msg_type,
                            "role": "user" if msg_type == "user" else "assistant",
                            "content": msg_content,
                            "raw_message": json.dumps(m.get("message"), ensure_ascii=False) if isinstance(m.get("message"), dict) else None,
                        })
                    synced = store.save_messages_batch(session_id, store_msgs)
                    logger.info(
                        f"[BackendApp] 💾 session:messages SDK回退同步完成 | "
                        f"session_id={session_id} | synced={synced}/{len(store_msgs)}"
                    )

                from .message_types import WSMessage, MessageType
                msg = WSMessage(
                    type=MessageType.SESSION_MESSAGES,
                    data={"session_id": session_id, "messages": sdk_messages},
                ).to_json()
                await ws_manager.broadcast(msg)
                logger.info(
                    f"[BackendApp] ✅ session:messages SDK回退返回 | "
                    f"session_id={session_id} | count={len(sdk_messages) if sdk_messages else 0}"
                )
                return

            # 没有任何数据
            logger.warning(
                f"[BackendApp] ⚠️ session:messages 无数据 | "
                f"session_id={session_id} | DB和SDK均无消息"
            )
            from .message_types import WSMessage, MessageType
            msg = WSMessage(
                type=MessageType.SESSION_MESSAGES,
                data={"session_id": session_id, "messages": []},
            ).to_json()
            await ws_manager.broadcast(msg)

        except Exception as e:
            logger.exception(
                f"[BackendApp] ❌ session:messages 失败 | "
                f"session_id={data.get('session_id', 'N/A')} | error={e}"
            )
            await ws_manager.broadcast_system_error(error=f"获取会话消息失败: {e}")

    async def _handle_session_delete(self, data: dict) -> None:
        """删除会话"""
        ws_manager = get_ws_manager()
        if not self._agent:
            logger.warning("[BackendApp] ⚠️ session:delete Agent未启动")
            await ws_manager.broadcast_system_error(error="Agent 未启动")
            return

        try:
            session_id = data.get("session_id", "")
            logger.info(
                f"[BackendApp] 🗑️ 收到删除请求 | "
                f"session_id={session_id} | "
                f"data_keys={list(data.keys())}"
            )
            if not session_id:
                logger.warning("[BackendApp] ⚠️ session:delete 缺少 session_id")
                await ws_manager.broadcast_system_error(error="缺少 session_id")
                return

            success = await self._agent.delete_session(session_id)
            logger.info(
                f"[BackendApp] ✅ session:delete 完成 | "
                f"session_id={session_id} | success={success}"
            )

            from .message_types import WSMessage, MessageType
            msg = WSMessage(
                type=MessageType.SESSION_DELETE,
                data={"session_id": session_id, "success": success},
            ).to_json()
            await ws_manager.broadcast(msg)

        except Exception as e:
            logger.exception(
                f"[BackendApp] ❌ session:delete 失败 | "
                f"session_id={data.get('session_id', 'N/A')} | error={e}"
            )
            await ws_manager.broadcast_system_error(error=f"删除会话失败: {e}")

    async def _handle_session_fork(self, data: dict) -> None:
        """分叉会话"""
        ws_manager = get_ws_manager()
        if not self._agent:
            await ws_manager.broadcast_system_error(error="Agent 未启动")
            return

        try:
            session_id = data.get("session_id", "")
            new_session_id = await self._agent.fork_session(session_id)

            from .message_types import WSMessage, MessageType
            msg = WSMessage(
                type=MessageType.SESSION_FORK,
                data={
                    "session_id": session_id,
                    "new_session_id": new_session_id,
                    "success": new_session_id is not None,
                },
            ).to_json()
            await ws_manager.broadcast(msg)

        except Exception as e:
            logger.exception(f"[BackendApp] session:fork 失败: {e}")
            await ws_manager.broadcast_system_error(error=f"分叉会话失败: {e}")

    async def _handle_session_rename(self, data: dict) -> None:
        """重命名会话"""
        ws_manager = get_ws_manager()
        if not self._agent:
            await ws_manager.broadcast_system_error(error="Agent 未启动")
            return

        try:
            session_id = data.get("session_id", "")
            new_name = data.get("name", "")
            success = await self._agent.rename_session(session_id, new_name)

            from .message_types import WSMessage, MessageType
            msg = WSMessage(
                type=MessageType.SESSION_RENAME,
                data={"session_id": session_id, "name": new_name, "success": success},
            ).to_json()
            await ws_manager.broadcast(msg)

        except Exception as e:
            logger.exception(f"[BackendApp] session:rename 失败: {e}")
            await ws_manager.broadcast_system_error(error=f"重命名会话失败: {e}")

    async def _handle_session_tag(self, data: dict) -> None:
        """标记会话"""
        ws_manager = get_ws_manager()
        if not self._agent:
            await ws_manager.broadcast_system_error(error="Agent 未启动")
            return

        try:
            session_id = data.get("session_id", "")
            tag = data.get("tag", "")
            success = await self._agent.tag_session(session_id, tag)

            from .message_types import WSMessage, MessageType
            msg = WSMessage(
                type=MessageType.SESSION_TAG,
                data={"session_id": session_id, "tag": tag, "success": success},
            ).to_json()
            await ws_manager.broadcast(msg)

        except Exception as e:
            logger.exception(f"[BackendApp] session:tag 失败: {e}")
            await ws_manager.broadcast_system_error(error=f"标记会话失败: {e}")

    async def _handle_session_new(self, data: dict) -> None:
        """创建新对话
        
        流程：
        1. 调用 agent.create_new_session() 发送 /new 给 SDK
        2. 获取 SDK 返回的 session_id
        3. 清理 summary="/clear" 的空会话
        4. 返回 session:created 给前端
        """
        ws_manager = get_ws_manager()
        if not self._agent:
            await ws_manager.broadcast_system_error(error="Agent 未启动")
            return

        try:
            model_override = data.get("model")
            
            logger.info(
                f"[BackendApp] 🆕 收到新对话请求"
                + (f", model={model_override}" if model_override else "")
            )
            
            new_session_id = await self._agent.create_new_session(
                model_override=model_override,
            )
            
            if new_session_id:
                logger.info(
                    f"[BackendApp] ✅ 新对话已创建: session_id={new_session_id}"
                )
                
                from .message_types import WSMessage, MessageType
                msg = WSMessage(
                    type=MessageType.SESSION_CREATED,
                    data={
                        "session_id": new_session_id,
                        "success": True,
                    },
                ).to_json()
                await ws_manager.broadcast(msg)
            else:
                logger.error("[BackendApp] ❌ 创建新对话失败")
                await ws_manager.broadcast_system_error(error="创建新对话失败：未获取到 session_id")
                
        except Exception as e:
            logger.exception(f"[BackendApp] ❌ session:new 失败: {e}")
            await ws_manager.broadcast_system_error(error=f"创建新对话失败: {e}")

    # ===== 桌面控制响应处理器 =====

    async def _handle_desktop_response(self, data: dict) -> None:
        """处理前端返回的桌面控制响应
        
        前端通过 WS 发回 desktop:response，包含 requestId 和结果。
        需要路由给 DesktopClient.handle_response() 来解锁等待的 Future。
        """
        request_id = data.get("requestId", "")
        if not request_id:
            logger.warning("[BackendApp] desktop:response 缺少 requestId")
            return

        success = data.get("success", False)
        logger.info(
            f"[BackendApp] 🖥️ 收到桌面控制响应: requestId={request_id}, "
            f"success={success}, data_keys={list(data.keys())}"
        )

        try:
            from .desktop_client import get_desktop_client
            client = get_desktop_client()
            client.handle_response(request_id, data)
            logger.info(f"[BackendApp] 🖥️ desktop:response 已路由到 DesktopClient: requestId={request_id}")
        except Exception as e:
            logger.exception(f"[BackendApp] 🖥️ desktop:response 路由失败: {e}")

    # ===== 模型列表处理器 =====

    async def _handle_model_list(self, data: dict) -> None:
        """获取可用模型列表

        从配置的 ANTHROPIC_BASE_URL/v1/models 获取模型列表，
        并通过 WebSocket 返回给前端。
        """
        ws_manager = get_ws_manager()
        config = self._agent._config if self._agent else None

        try:
            import urllib.request
            import urllib.error

            base_url = config.base_url if config else ""
            auth_token = config.auth_token if config else ""
            current_model = config.model if config else ""

            if not base_url:
                # 无 base_url，返回默认列表
                fallback_models = ["deepseek-v4-pro"]
                if current_model and current_model not in fallback_models:
                    fallback_models.insert(0, current_model)
                from .message_types import WSMessage, MessageType
                msg = WSMessage(
                    type=MessageType.MODEL_LIST,
                    data={
                        "models": fallback_models,
                        "current": current_model,
                    },
                ).to_json()
                await ws_manager.broadcast(msg)
                return

            url = f"{base_url.rstrip('/')}/v1/models"
            req = urllib.request.Request(url)
            req.add_header("Authorization", f"Bearer {auth_token}")

            logger.info(f"[BackendApp] 请求模型列表: {url}")

            with urllib.request.urlopen(req, timeout=10) as resp:
                body = json.loads(resp.read().decode())
                # 格式: {"data": [{"id": "model-name", ...}], "object": "list"}
                raw_models = body.get("data", [])
                models = [m["id"] for m in raw_models if isinstance(m, dict) and m.get("id")]

            # 过滤：只显示能连通的模型
            try:
                from .model_capabilities import ModelCapabilities
                connected_models = ModelCapabilities.get_connected_models()
                if connected_models:
                    models = [m for m in models if m in connected_models]
                    logger.info(f"[BackendApp] 过滤后模型列表: {len(models)} 个（{len(connected_models)} 个可连通）")
            except Exception:
                pass  # 检测缓存不可用则不过滤

            logger.info(f"[BackendApp] 模型列表: {len(models)} 个模型")

            from .message_types import WSMessage, MessageType
            msg = WSMessage(
                type=MessageType.MODEL_LIST,
                data={
                    "models": models,
                    "current": current_model,
                },
            ).to_json()
            await ws_manager.broadcast(msg)

        except urllib.error.URLError as e:
            logger.warning(f"[BackendApp] 获取模型列表网络错误: {e}")
            await ws_manager.broadcast_system_error(
                error=f"获取模型列表失败（网络错误）: {e}"
            )
        except Exception as e:
            logger.exception(f"[BackendApp] 获取模型列表异常: {e}")
            await ws_manager.broadcast_system_error(
                error=f"获取模型列表失败: {e}"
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
    # 🔧 最先初始化日志系统（在加载 config 之前）
    setup_backend_logging()
    
    from .config import get_config

    port = int(os.getenv("BACKEND_PORT", "8765"))
    host = os.getenv("BACKEND_HOST", "127.0.0.1")

    # 从 config 对象读取 auto_approve_tools（优先级：环境变量 > settings.json > 默认值）
    config = get_config()
    auto_approve = config.auto_approve_tools

    _setup_windows_event_loop_fix()

    # 初始化数据库
    init_db()

    app = BackendApp(port=port, host=host, auto_approve_tools=auto_approve)
    await app.start()

    try:
        await app.run_forever()
    finally:
        # 清理 vision 服务
        try:
            from . import vision_service
            vision_service.cleanup()
            logger.info("[BackendApp] Vision 服务已清理")
        except Exception as e:
            logger.warning(f"[BackendApp] Vision 清理失败: {e}")
        
        close_db()


if __name__ == "__main__":
    asyncio.run(main())