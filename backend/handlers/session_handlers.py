"""
Session 管理处理器

从 main.py 拆分出来的 Session 相关消息处理逻辑。
"""

from typing import Optional
from loguru import logger

from backend.server.message_types import WSMessage, MessageType
from backend.server.ws_manager import get_ws_manager
from backend.database.session_store import get_session_store


class SessionHandlers:
    """Session 管理处理器集合

    处理 session:list, session:info, session:messages,
    session:delete, session:fork, session:rename, session:tag, session:new
    """

    def __init__(self, agent_getter=None):
        """
        Args:
            agent_getter: 获取 TaskAgent 实例的可调用对象（延迟绑定）
        """
        self._agent_getter = agent_getter

    @property
    def _agent(self):
        if not self._agent_getter:
            return None
        try:
            return self._agent_getter()
        except Exception:
            return None

    async def handle_session_list(self, data: dict) -> None:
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

            msg = WSMessage(
                type=MessageType.SESSION_LIST,
                data={"sessions": sessions},
            ).to_json()
            await ws_manager.broadcast(msg)

        except Exception as e:
            logger.exception(f"[SessionHandlers] session:list 失败: {e}")
            await ws_manager.broadcast_system_error(error=f"列出会话失败: {e}")

    async def handle_session_info(self, data: dict) -> None:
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

            msg = WSMessage(
                type=MessageType.SESSION_INFO,
                data={"session_id": session_id, "info": info},
            ).to_json()
            await ws_manager.broadcast(msg)

        except Exception as e:
            logger.exception(f"[SessionHandlers] session:info 失败: {e}")
            await ws_manager.broadcast_system_error(error=f"获取会话信息失败: {e}")

    async def handle_session_messages(self, data: dict) -> None:
        """获取会话消息（优先从数据库读取）"""
        import json
        ws_manager = get_ws_manager()

        try:
            session_id = data.get("session_id", "")
            if not session_id:
                logger.warning("[SessionHandlers] session:messages 缺少 session_id")
                await ws_manager.broadcast_system_error(error="缺少 session_id")
                return

            # 优先从数据库读取（快速）
            store = get_session_store()
            msgs = store.get_messages(session_id)

            if msgs:
                logger.info(f"[SessionHandlers] session:messages 从DB读取成功, count={len(msgs)}")
                msg = WSMessage(
                    type=MessageType.SESSION_MESSAGES,
                    data={"session_id": session_id, "messages": msgs},
                ).to_json()
                await ws_manager.broadcast(msg)
                return

            # 数据库中没有，尝试从 SDK 读取并同步到 DB
            if self._agent:
                directory = data.get("directory")
                sdk_messages = await self._agent.get_session_messages(
                    session_id=session_id,
                    directory=directory,
                )
                if sdk_messages:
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
                            "raw_message": json.dumps(m.get("message"), ensure_ascii=False)
                            if isinstance(m.get("message"), dict) else None,
                        })
                    synced = store.save_messages_batch(session_id, store_msgs)
                    logger.info(f"[SessionHandlers] SDK回退同步完成: synced={synced}/{len(store_msgs)}")

                msg = WSMessage(
                    type=MessageType.SESSION_MESSAGES,
                    data={"session_id": session_id, "messages": sdk_messages},
                ).to_json()
                await ws_manager.broadcast(msg)
                return

            # 没有任何数据
            msg = WSMessage(
                type=MessageType.SESSION_MESSAGES,
                data={"session_id": session_id, "messages": []},
            ).to_json()
            await ws_manager.broadcast(msg)

        except Exception as e:
            logger.exception(f"[SessionHandlers] session:messages 失败: {e}")
            await ws_manager.broadcast_system_error(error=f"获取会话消息失败: {e}")

    async def handle_session_delete(self, data: dict) -> None:
        """删除会话"""
        ws_manager = get_ws_manager()
        if not self._agent:
            await ws_manager.broadcast_system_error(error="Agent 未启动")
            return

        try:
            session_id = data.get("session_id", "")
            if not session_id:
                await ws_manager.broadcast_system_error(error="缺少 session_id")
                return

            success = await self._agent.delete_session(session_id)
            msg = WSMessage(
                type=MessageType.SESSION_DELETE,
                data={"session_id": session_id, "success": success},
            ).to_json()
            await ws_manager.broadcast(msg)

        except Exception as e:
            logger.exception(f"[SessionHandlers] session:delete 失败: {e}")
            await ws_manager.broadcast_system_error(error=f"删除会话失败: {e}")

    async def handle_session_fork(self, data: dict) -> None:
        """分叉会话"""
        ws_manager = get_ws_manager()
        if not self._agent:
            await ws_manager.broadcast_system_error(error="Agent 未启动")
            return

        try:
            session_id = data.get("session_id", "")
            new_session_id = await self._agent.fork_session(session_id)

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
            logger.exception(f"[SessionHandlers] session:fork 失败: {e}")
            await ws_manager.broadcast_system_error(error=f"分叉会话失败: {e}")

    async def handle_session_rename(self, data: dict) -> None:
        """重命名会话"""
        ws_manager = get_ws_manager()
        if not self._agent:
            await ws_manager.broadcast_system_error(error="Agent 未启动")
            return

        try:
            session_id = data.get("session_id", "")
            new_name = data.get("name", "")
            success = await self._agent.rename_session(session_id, new_name)

            msg = WSMessage(
                type=MessageType.SESSION_RENAME,
                data={"session_id": session_id, "name": new_name, "success": success},
            ).to_json()
            await ws_manager.broadcast(msg)

        except Exception as e:
            logger.exception(f"[SessionHandlers] session:rename 失败: {e}")
            await ws_manager.broadcast_system_error(error=f"重命名会话失败: {e}")

    async def handle_session_tag(self, data: dict) -> None:
        """标记会话"""
        ws_manager = get_ws_manager()
        if not self._agent:
            await ws_manager.broadcast_system_error(error="Agent 未启动")
            return

        try:
            session_id = data.get("session_id", "")
            tag = data.get("tag", "")
            success = await self._agent.tag_session(session_id, tag)

            msg = WSMessage(
                type=MessageType.SESSION_TAG,
                data={"session_id": session_id, "tag": tag, "success": success},
            ).to_json()
            await ws_manager.broadcast(msg)

        except Exception as e:
            logger.exception(f"[SessionHandlers] session:tag 失败: {e}")
            await ws_manager.broadcast_system_error(error=f"标记会话失败: {e}")

    async def handle_session_new(self, data: dict) -> None:
        """创建新对话"""
        ws_manager = get_ws_manager()
        if not self._agent:
            await ws_manager.broadcast_system_error(error="Agent 未启动")
            return

        try:
            model_override = data.get("model")
            new_session_id = await self._agent.create_new_session(
                model_override=model_override,
            )

            if new_session_id:
                msg = WSMessage(
                    type=MessageType.SESSION_CREATED,
                    data={
                        "session_id": new_session_id,
                        "success": True,
                    },
                ).to_json()
                await ws_manager.broadcast(msg)
            else:
                await ws_manager.broadcast_system_error(error="创建新对话失败：未获取到 session_id")

        except Exception as e:
            logger.exception(f"[SessionHandlers] session:new 失败: {e}")
            await ws_manager.broadcast_system_error(error=f"创建新对话失败: {e}")

    def register_all(self, ws_manager) -> None:
        """注册所有 session 处理器到 ws_manager"""
        ws_manager.register_message_handler(
            MessageType.SESSION_LIST, self.handle_session_list
        )
        ws_manager.register_message_handler(
            MessageType.SESSION_INFO, self.handle_session_info
        )
        ws_manager.register_message_handler(
            MessageType.SESSION_MESSAGES, self.handle_session_messages
        )
        ws_manager.register_message_handler(
            MessageType.SESSION_DELETE, self.handle_session_delete
        )
        ws_manager.register_message_handler(
            MessageType.SESSION_FORK, self.handle_session_fork
        )
        ws_manager.register_message_handler(
            MessageType.SESSION_RENAME, self.handle_session_rename
        )
        ws_manager.register_message_handler(
            MessageType.SESSION_TAG, self.handle_session_tag
        )
        ws_manager.register_message_handler(
            MessageType.SESSION_NEW, self.handle_session_new
        )