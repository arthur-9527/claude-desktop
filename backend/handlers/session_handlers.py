"""
Session 管理处理器

从 main.py 拆分出来的 Session 相关消息处理逻辑。
"""

import json
from typing import Optional, Callable, Awaitable
from loguru import logger

from backend.server.message_types import WSMessage, MessageType
from backend.server.ws_manager import get_ws_manager
from backend.database.session_store import get_session_store


class SessionHandlers:
    """Session 管理处理器集合"""

    def __init__(self, agent_getter=None):
        self._agent_getter = agent_getter

    @property
    def _agent(self):
        if not self._agent_getter:
            return None
        try:
            return self._agent_getter()
        except Exception:
            return None

    async def _guard(self, action_name: str, error_label: str,
                     work: Callable[..., Awaitable[None]]) -> None:
        """共享的 agent 检查 + try/except 样板"""
        wm = get_ws_manager()
        if not self._agent:
            await wm.broadcast_system_error(error="Agent 未启动")
            return
        try:
            await work(wm)
        except Exception as e:
            logger.exception(f"[SessionHandlers] {action_name} 失败: {e}")
            await wm.broadcast_system_error(error=f"{error_label}: {e}")

    async def handle_session_list(self, data: dict) -> None:
        await self._guard("session:list", "列出会话失败", lambda wm: self._do_list(wm, data))

    async def _do_list(self, wm, data):
        sessions = await self._agent.list_sessions(
            directory=data.get("directory"),
            limit=data.get("limit", 50),
            offset=data.get("offset", 0),
        )
        await wm.broadcast(WSMessage(MessageType.SESSION_LIST, {"sessions": sessions}).to_json())

    async def handle_session_info(self, data: dict) -> None:
        await self._guard("session:info", "获取会话信息失败", lambda wm: self._do_info(wm, data))

    async def _do_info(self, wm, data):
        session_id = data.get("session_id", "")
        info = await self._agent.get_session_info(session_id=session_id, directory=data.get("directory"))
        await wm.broadcast(WSMessage(MessageType.SESSION_INFO, {"session_id": session_id, "info": info}).to_json())

    async def handle_session_messages(self, data: dict) -> None:
        """获取会话消息（优先从数据库读取）"""
        wm = get_ws_manager()
        try:
            session_id = data.get("session_id", "")
            if not session_id:
                await wm.broadcast_system_error(error="缺少 session_id")
                return

            store = get_session_store()
            msgs = store.get_messages(session_id)
            if msgs:
                logger.info(f"[SessionHandlers] session:messages 从DB读取成功, count={len(msgs)}")
                await wm.broadcast(WSMessage(MessageType.SESSION_MESSAGES, {"session_id": session_id, "messages": msgs}).to_json())
                return

            if self._agent:
                sdk_messages = await self._agent.get_session_messages(session_id=session_id, directory=data.get("directory"))
                if sdk_messages:
                    store_msgs = []
                    for m in sdk_messages:
                        mt = m.get("type", "user")
                        mc = ""
                        if isinstance(m.get("message"), str):
                            mc = m["message"]
                        elif isinstance(m.get("message"), dict):
                            mc = m["message"].get("content", "") or json.dumps(m["message"], ensure_ascii=False)
                        store_msgs.append({
                            "uuid": m.get("uuid"), "type": mt,
                            "role": "user" if mt == "user" else "assistant",
                            "content": mc,
                            "raw_message": json.dumps(m.get("message"), ensure_ascii=False) if isinstance(m.get("message"), dict) else None,
                        })
                    synced = store.save_messages_batch(session_id, store_msgs)
                    logger.info(f"[SessionHandlers] SDK回退同步完成: synced={synced}/{len(store_msgs)}")
                await wm.broadcast(WSMessage(MessageType.SESSION_MESSAGES, {"session_id": session_id, "messages": sdk_messages}).to_json())
                return

            await wm.broadcast(WSMessage(MessageType.SESSION_MESSAGES, {"session_id": session_id, "messages": []}).to_json())
        except Exception as e:
            logger.exception(f"[SessionHandlers] session:messages 失败: {e}")
            await wm.broadcast_system_error(error=f"获取会话消息失败: {e}")

    async def handle_session_delete(self, data: dict) -> None:
        await self._guard("session:delete", "删除会话失败", lambda wm: self._do_delete(wm, data))

    async def _do_delete(self, wm, data):
        session_id = data.get("session_id", "")
        if not session_id:
            await wm.broadcast_system_error(error="缺少 session_id")
            return
        success = await self._agent.delete_session(session_id)
        await wm.broadcast(WSMessage(MessageType.SESSION_DELETE, {"session_id": session_id, "success": success}).to_json())

    async def handle_session_fork(self, data: dict) -> None:
        await self._guard("session:fork", "分叉会话失败", lambda wm: self._do_fork(wm, data))

    async def _do_fork(self, wm, data):
        session_id = data.get("session_id", "")
        new_id = await self._agent.fork_session(session_id)
        await wm.broadcast(WSMessage(MessageType.SESSION_FORK, {"session_id": session_id, "new_session_id": new_id, "success": new_id is not None}).to_json())

    async def handle_session_rename(self, data: dict) -> None:
        await self._guard("session:rename", "重命名会话失败", lambda wm: self._do_rename(wm, data))

    async def _do_rename(self, wm, data):
        session_id = data.get("session_id", "")
        new_name = data.get("name", "")
        success = await self._agent.rename_session(session_id, new_name)
        await wm.broadcast(WSMessage(MessageType.SESSION_RENAME, {"session_id": session_id, "name": new_name, "success": success}).to_json())

    async def handle_session_tag(self, data: dict) -> None:
        await self._guard("session:tag", "标记会话失败", lambda wm: self._do_tag(wm, data))

    async def _do_tag(self, wm, data):
        session_id = data.get("session_id", "")
        tag = data.get("tag", "")
        success = await self._agent.tag_session(session_id, tag)
        await wm.broadcast(WSMessage(MessageType.SESSION_TAG, {"session_id": session_id, "tag": tag, "success": success}).to_json())

    async def handle_session_new(self, data: dict) -> None:
        await self._guard("session:new", "创建新对话失败", lambda wm: self._do_new(wm, data))

    async def _do_new(self, wm, data):
        new_id = await self._agent.create_new_session(model_override=data.get("model"))
        if new_id:
            await wm.broadcast(WSMessage(MessageType.SESSION_CREATED, {"session_id": new_id, "success": True}).to_json())
        else:
            await wm.broadcast_system_error(error="创建新对话失败：未获取到 session_id")

    def register_all(self, ws_manager) -> None:
        """注册所有 session 处理器"""
        handlers = [
            (MessageType.SESSION_LIST, self.handle_session_list),
            (MessageType.SESSION_INFO, self.handle_session_info),
            (MessageType.SESSION_MESSAGES, self.handle_session_messages),
            (MessageType.SESSION_DELETE, self.handle_session_delete),
            (MessageType.SESSION_FORK, self.handle_session_fork),
            (MessageType.SESSION_RENAME, self.handle_session_rename),
            (MessageType.SESSION_TAG, self.handle_session_tag),
            (MessageType.SESSION_NEW, self.handle_session_new),
        ]
        for msg_type, handler in handlers:
            ws_manager.register_message_handler(msg_type, handler)