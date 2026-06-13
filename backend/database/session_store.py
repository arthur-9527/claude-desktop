"""
会话持久化存储

提供基于 SQLite 的会话和消息 CRUD 操作。
作为 SDK 文件系统存储的缓存层，加速查询和搜索。
"""

import json
import time
from typing import Optional, List, Dict, Any
from loguru import logger

from backend.database.db import get_db


class SessionStore:
    """会话持久化存储

    功能：
    - 会话 upsert（从 SDK 同步）
    - 消息批量写入
    - 会话列表查询
    - 消息历史查询
    - 会话删除

    使用方式：
        store = SessionStore()
        await store.upsert_session(session_info)
        await store.save_messages(session_id, messages)
        history = await store.get_messages(session_id)
    """

    def __init__(self):
        self._db = get_db()

    # ===== Session CRUD =====

    def upsert_session(self, session_info: Dict[str, Any]) -> bool:
        """创建或更新会话记录

        Args:
            session_info: 会话信息字典，包含:
                - session_id (required)
                - summary, first_prompt, custom_title
                - git_branch, cwd, tag
                - created_at, last_modified
                - message_count, total_turns, total_cost_usd

        Returns:
            是否成功
        """
        session_id = session_info.get("session_id")
        if not session_id:
            logger.warning("[SessionStore] ⚠️ upsert_session 缺少 session_id")
            return False

        try:
            logger.info(
                f"[SessionStore] 📝 upsert_session | "
                f"session_id={session_id} | "
                f"summary={session_info.get('summary', '')[:80]} | "
                f"first_prompt={str(session_info.get('first_prompt', ''))[:80]} | "
                f"total_turns={session_info.get('total_turns', 0)} | "
                f"message_count={session_info.get('message_count', 0)} | "
                f"total_cost_usd={session_info.get('total_cost_usd', 0.0)}"
            )
            # 🔧 使用 INSERT ... ON CONFLICT DO UPDATE 代替 INSERT OR REPLACE
            # INSERT OR REPLACE 会先 DELETE 旧行，触发 ON DELETE CASCADE 导致所有消息被删除！
            self._db.conn.execute(
                """
                INSERT INTO sessions (
                    session_id, custom_title, summary, first_prompt,
                    git_branch, cwd, tag,
                    created_at, last_modified,
                    message_count, total_turns, total_cost_usd,
                    metadata, is_active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                ON CONFLICT(session_id) DO UPDATE SET
                    custom_title = COALESCE(excluded.custom_title, sessions.custom_title),
                    summary = excluded.summary,
                    first_prompt = COALESCE(excluded.first_prompt, sessions.first_prompt),
                    git_branch = COALESCE(excluded.git_branch, sessions.git_branch),
                    cwd = COALESCE(excluded.cwd, sessions.cwd),
                    tag = COALESCE(excluded.tag, sessions.tag),
                    last_modified = excluded.last_modified,
                    message_count = excluded.message_count,
                    total_turns = excluded.total_turns,
                    total_cost_usd = excluded.total_cost_usd,
                    metadata = excluded.metadata,
                    is_active = 1
                """,
                (
                    session_id,
                    session_info.get("custom_title"),
                    session_info.get("summary"),
                    session_info.get("first_prompt"),
                    session_info.get("git_branch"),
                    session_info.get("cwd"),
                    session_info.get("tag"),
                    session_info.get("created_at", time.time()),
                    session_info.get("last_modified", time.time()),
                    session_info.get("message_count", 0),
                    session_info.get("total_turns", 0),
                    session_info.get("total_cost_usd", 0.0),
                    json.dumps(session_info.get("metadata", {}), ensure_ascii=False),
                ),
            )
            self._db.conn.commit()
            logger.info(f"[SessionStore] ✅ upsert_session 成功 | session_id={session_id}")
            return True
        except Exception as e:
            logger.error(f"[SessionStore] ❌ upsert_session 失败 | session_id={session_id} | error={e}")
            return False

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """获取单个会话信息

        Args:
            session_id: 会话 ID

        Returns:
            会话信息字典或 None
        """
        try:
            row = self._db.conn.execute(
                "SELECT * FROM sessions WHERE session_id = ? AND is_active = 1",
                (session_id,),
            ).fetchone()
            if not row:
                return None
            return dict(row)
        except Exception as e:
            logger.error(f"[SessionStore] get_session 失败: {e}")
            return None

    def list_sessions(
        self,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """列出会话列表（按最后修改时间倒序）

        Args:
            limit: 最大返回数
            offset: 偏移量

        Returns:
            会话信息列表
        """
        try:
            rows = self._db.conn.execute(
                """
                SELECT session_id, custom_title, summary, first_prompt,
                       git_branch, cwd, tag,
                       created_at, last_modified,
                       message_count, total_turns
                FROM sessions
                WHERE is_active = 1
                ORDER BY last_modified DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
            return [dict(row) for row in rows]
        except Exception as e:
            logger.error(f"[SessionStore] list_sessions 失败: {e}")
            return []

    def delete_session(self, session_id: str) -> bool:
        """软删除会话（设置 is_active=0）

        Args:
            session_id: 会话 ID

        Returns:
            是否成功
        """
        logger.info(
            f"[SessionStore] 🗑️ delete_session | "
            f"session_id={session_id} | 操作=软删除(is_active=0)"
        )
        try:
            # 删除前查询消息数量
            msg_count_before = self.get_message_count(session_id)
            logger.info(
                f"[SessionStore] 🗑️ delete_session | "
                f"session_id={session_id} | 删除前消息数={msg_count_before}"
            )
            self._db.conn.execute(
                "UPDATE sessions SET is_active = 0 WHERE session_id = ?",
                (session_id,),
            )
            self._db.conn.commit()
            logger.info(
                f"[SessionStore] ✅ delete_session 成功 | "
                f"session_id={session_id} | 已标记is_active=0"
            )
            return True
        except Exception as e:
            logger.error(
                f"[SessionStore] ❌ delete_session 失败 | "
                f"session_id={session_id} | error={e}"
            )
            return False

    def rename_session(self, session_id: str, name: str) -> bool:
        """重命名会话

        Args:
            session_id: 会话 ID
            name: 新名称

        Returns:
            是否成功
        """
        try:
            self._db.conn.execute(
                "UPDATE sessions SET custom_title = ? WHERE session_id = ?",
                (name, session_id),
            )
            self._db.conn.commit()
            return True
        except Exception as e:
            logger.error(f"[SessionStore] rename_session 失败: {e}")
            return False

    def tag_session(self, session_id: str, tag: str) -> bool:
        """标记会话

        Args:
            session_id: 会话 ID
            tag: 标签

        Returns:
            是否成功
        """
        try:
            self._db.conn.execute(
                "UPDATE sessions SET tag = ? WHERE session_id = ?",
                (tag, session_id),
            )
            self._db.conn.commit()
            return True
        except Exception as e:
            logger.error(f"[SessionStore] tag_session 失败: {e}")
            return False

    # ===== Message CRUD =====

    def save_message(
        self,
        session_id: str,
        msg_type: str,
        role: str,
        content: str,
        uuid: Optional[str] = None,
        raw_message: Optional[str] = None,
        turn_index: int = 0,
        token_count: Optional[int] = None,
    ) -> bool:
        """保存单条消息

        Args:
            session_id: 会话 ID
            msg_type: 消息类型 (user/assistant/thinking/tool_use/tool_result/result)
            role: 角色 (user/assistant/system)
            content: 消息文本内容
            uuid: 消息 UUID（对应 SDK）
            raw_message: 原始消息 JSON（完整结构）
            turn_index: 轮次序号
            token_count: token 估算数

        Returns:
            是否成功
        """
        content_preview = (content[:100] + "...") if len(content) > 100 else content
        logger.info(
            f"[SessionStore] 💾 save_message | "
            f"session_id={session_id} | "
            f"type={msg_type} | "
            f"role={role} | "
            f"content_len={len(content)} | "
            f"content_preview={content_preview} | "
            f"uuid={uuid[:16] if uuid else 'N/A'}... | "
            f"turn_index={turn_index} | "
            f"has_raw_message={raw_message is not None}"
        )
        try:
            self._db.conn.execute(
                """
                INSERT INTO messages (
                    session_id, uuid, type, role, content,
                    raw_message, turn_index, token_count, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id, uuid, msg_type, role, content,
                    raw_message, turn_index, token_count, time.time(),
                ),
            )
            self._db.conn.commit()
            logger.info(
                f"[SessionStore] ✅ save_message 成功 | "
                f"session_id={session_id} | type={msg_type} | turn_index={turn_index}"
            )
            return True
        except Exception as e:
            logger.error(
                f"[SessionStore] ❌ save_message 失败 | "
                f"session_id={session_id} | type={msg_type} | turn_index={turn_index} | error={e}"
            )
            return False

    def save_messages_batch(
        self,
        session_id: str,
        messages: List[Dict[str, Any]],
    ) -> int:
        """批量保存消息

        Args:
            session_id: 会话 ID
            messages: 消息列表，每条包含:
                - type, role, content (required)
                - uuid, raw_message, turn_index, token_count (optional)

        Returns:
            成功保存的消息数
        """
        if not messages:
            logger.info(
                f"[SessionStore] 💾 save_messages_batch | "
                f"session_id={session_id} | ⚠️ 消息列表为空，跳过"
            )
            return 0

        logger.info(
            f"[SessionStore] 💾 save_messages_batch | "
            f"session_id={session_id} | total_msgs={len(messages)}"
        )
        count = 0
        try:
            for msg in messages:
                if self.save_message(
                    session_id=session_id,
                    msg_type=msg.get("type", "user"),
                    role=msg.get("role", "user"),
                    content=msg.get("content", ""),
                    uuid=msg.get("uuid"),
                    raw_message=msg.get("raw_message"),
                    turn_index=msg.get("turn_index", 0),
                    token_count=msg.get("token_count"),
                ):
                    count += 1

            # 更新 message_count
            if count > 0:
                total_count = self.get_message_count(session_id)
                self._db.conn.execute(
                    """
                    UPDATE sessions
                    SET message_count = ?,
                        last_modified = ?
                    WHERE session_id = ?
                    """,
                    (total_count, time.time(), session_id),
                )
                self._db.conn.commit()

            logger.info(
                f"[SessionStore] ✅ save_messages_batch 完成 | "
                f"session_id={session_id} | saved={count}/{len(messages)} | "
                f"DB中总消息数={self.get_message_count(session_id)}"
            )
            return count
        except Exception as e:
            logger.error(f"[SessionStore] ❌ save_messages_batch 失败 | session_id={session_id} | error={e}")
            return count

    def get_messages(
        self,
        session_id: str,
        limit: int = 200,
        offset: int = 0,
        msg_type: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """获取会话消息历史

        Args:
            session_id: 会话 ID
            limit: 最大返回数
            offset: 偏移量
            msg_type: 过滤消息类型（可选）

        Returns:
            消息列表（按时间正序）
        """
        try:
            if msg_type:
                rows = self._db.conn.execute(
                    """
                    SELECT id, uuid, type, role, content, raw_message,
                           turn_index, token_count, created_at
                    FROM messages
                    WHERE session_id = ? AND type = ?
                    ORDER BY created_at ASC, id ASC
                    LIMIT ? OFFSET ?
                    """,
                    (session_id, msg_type, limit, offset),
                ).fetchall()
            else:
                rows = self._db.conn.execute(
                    """
                    SELECT id, uuid, type, role, content, raw_message,
                           turn_index, token_count, created_at
                    FROM messages
                    WHERE session_id = ?
                    ORDER BY created_at ASC, id ASC
                    LIMIT ? OFFSET ?
                    """,
                    (session_id, limit, offset),
                ).fetchall()
            result = [dict(row) for row in rows]
            logger.info(
                f"[SessionStore] 🔍 get_messages | "
                f"session_id={session_id} | "
                f"查询到={len(result)}条 | "
                f"limit={limit} | offset={offset} | "
                f"filter_type={msg_type or 'all'}"
            )
            return result
        except Exception as e:
            logger.error(
                f"[SessionStore] ❌ get_messages 失败 | "
                f"session_id={session_id} | error={e}"
            )
            return []

    def get_message_count(self, session_id: str) -> int:
        """获取会话消息数量

        Args:
            session_id: 会话 ID

        Returns:
            消息数量
        """
        try:
            row = self._db.conn.execute(
                "SELECT COUNT(*) as cnt FROM messages WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            count = row["cnt"] if row else 0
            logger.debug(
                f"[SessionStore] 📊 get_message_count | "
                f"session_id={session_id} | count={count}"
            )
            return count
        except Exception as e:
            logger.error(f"[SessionStore] ❌ get_message_count 失败 | session_id={session_id} | error={e}")
            return 0

    # ===== 内容摘要 CRUD =====

    def get_content_summary(self, session_id: str) -> dict:
        """获取会话的内容摘要

        Args:
            session_id: 会话 ID

        Returns:
            内容摘要字典，包含 summaries 列表和 extracted_count
        """
        try:
            row = self._db.conn.execute(
                "SELECT content_summary, extracted_count, message_count FROM sessions WHERE session_id = ? AND is_active = 1",
                (session_id,),
            ).fetchone()
            if not row:
                return {"summaries": [], "extracted_count": 0, "message_count": 0}
            
            summary = json.loads(row["content_summary"]) if row["content_summary"] else {}
            if isinstance(summary, str):
                summary = json.loads(summary)
            return {
                "summaries": summary.get("summaries", []),
                "extracted_count": row["extracted_count"],
                "message_count": row["message_count"],
            }
        except Exception as e:
            logger.warning(f"[SessionStore] get_content_summary 失败: {e}")
            return {"summaries": [], "extracted_count": 0, "message_count": 0}

    def update_content_summary(
        self,
        session_id: str,
        summaries: list,
        extracted_count: int,
    ) -> bool:
        """更新会话的内容摘要

        Args:
            session_id: 会话 ID
            summaries: 摘要段落列表，每项包含 range, content, extracted_at
            extracted_count: 已提取的消息条数

        Returns:
            是否成功
        """
        try:
            summary_data = json.dumps({
                "summaries": summaries,
                "last_extracted_at": time.time(),
            }, ensure_ascii=False)
            self._db.conn.execute(
                """
                UPDATE sessions
                SET content_summary = ?,
                    extracted_count = ?,
                    last_modified = ?
                WHERE session_id = ?
                """,
                (summary_data, extracted_count, time.time(), session_id),
            )
            self._db.conn.commit()
            logger.info(
                f"[SessionStore] ✅ update_content_summary | "
                f"session_id={session_id[:8]}... | "
                f"blocks={len(summaries)} | "
                f"extracted={extracted_count}"
            )
            return True
        except Exception as e:
            logger.error(f"[SessionStore] ❌ update_content_summary 失败: {e}")
            return False

    def get_need_extraction_sessions(self, block_size: int = 20) -> list:
        """获取需要提取摘要的会话列表

        条件：message_count - extracted_count >= block_size
        或：未满 block_size 但有新的未提取消息

        Args:
            block_size: 每块消息条数

        Returns:
            需要提取的会话列表 [(session_id, message_count, extracted_count), ...]
        """
        try:
            rows = self._db.conn.execute(
                """
                SELECT session_id, message_count, extracted_count
                FROM sessions
                WHERE is_active = 1
                  AND message_count > extracted_count
                ORDER BY last_modified DESC
                """,
            ).fetchall()
            return [(r["session_id"], r["message_count"], r["extracted_count"]) for r in rows]
        except Exception as e:
            logger.warning(f"[SessionStore] get_need_extraction_sessions 失败: {e}")
            return []

    def get_session_messages_range(
        self,
        session_id: str,
        start_idx: int,
        end_idx: int,
    ) -> list:
        """获取指定索引范围的消息内容

        Args:
            session_id: 会话 ID
            start_idx: 起始索引（包含）
            end_idx: 结束索引（包含）

        Returns:
            消息内容列表
        """
        try:
            rows = self._db.conn.execute(
                """
                SELECT role, content, type, turn_index
                FROM messages
                WHERE session_id = ?
                ORDER BY created_at ASC, id ASC
                LIMIT ? OFFSET ?
                """,
                (session_id, end_idx - start_idx + 1, start_idx),
            ).fetchall()
            return [dict(r) for r in rows]
        except Exception as e:
            logger.warning(f"[SessionStore] get_session_messages_range 失败: {e}")
            return []

    def delete_context_memory(self, session_id: str) -> bool:
        """删除会话的 context_memory 记录（硬删除）

        Args:
            session_id: 会话 ID

        Returns:
            是否成功
        """
        logger.info(
            f"[SessionStore] 🗑️ delete_context_memory | "
            f"session_id={session_id} | 操作=硬删除"
        )
        try:
            self._db.conn.execute(
                "DELETE FROM context_memory WHERE session_id = ?",
                (session_id,),
            )
            self._db.conn.commit()
            logger.info(
                f"[SessionStore] ✅ delete_context_memory 成功 | "
                f"session_id={session_id}"
            )
            return True
        except Exception as e:
            logger.error(
                f"[SessionStore] ❌ delete_context_memory 失败 | "
                f"session_id={session_id} | error={e}"
            )
            return False

    def delete_images(self, session_id: str) -> int:
        """删除会话的所有图片记录

        Args:
            session_id: 会话 ID

        Returns:
            删除数量
        """
        try:
            count_row = self._db.conn.execute(
                "SELECT COUNT(*) as cnt FROM images WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            count = count_row["cnt"] if count_row else 0

            self._db.conn.execute(
                "DELETE FROM images WHERE session_id = ?",
                (session_id,),
            )
            self._db.conn.commit()
            logger.info(
                f"[SessionStore] 🗑️ delete_images | "
                f"session_id={session_id} | count={count}"
            )
            return count
        except Exception as e:
            logger.error(
                f"[SessionStore] ❌ delete_images 失败 | "
                f"session_id={session_id} | error={e}"
            )
            return 0

    def delete_messages(self, session_id: str) -> bool:
        """删除会话的所有消息

        Args:
            session_id: 会话 ID

        Returns:
            是否成功
        """
        msg_count_before = self.get_message_count(session_id)
        logger.info(
            f"[SessionStore] 🗑️ delete_messages | "
            f"session_id={session_id} | 操作=硬删除 | "
            f"删除前消息数={msg_count_before}"
        )
        try:
            self._db.conn.execute(
                "DELETE FROM messages WHERE session_id = ?",
                (session_id,),
            )
            self._db.conn.commit()
            msg_count_after = self.get_message_count(session_id)
            logger.info(
                f"[SessionStore] ✅ delete_messages 成功 | "
                f"session_id={session_id} | "
                f"已删除={msg_count_before}条 | "
                f"删除后消息数={msg_count_after} | "
                f"验证={'通过' if msg_count_after == 0 else '⚠️ 仍有残留'}"
            )
            return True
        except Exception as e:
            logger.error(
                f"[SessionStore] ❌ delete_messages 失败 | "
                f"session_id={session_id} | error={e}"
            )
            return False

    # ===== 同步 =====

    def cascade_delete(self, session_id: str) -> dict:
        """级联删除会话的所有数据库记录

        在事务中一次性完成 sessions 软删除 + messages/images/context_memory 硬删除。

        Args:
            session_id: 会话 ID

        Returns:
            删除统计字典
        """
        stats = {"sessions": False, "messages": False, "images": 0, "memory": False}

        try:
            self._db.conn.execute("BEGIN IMMEDIATE")
            
            # 1. 软删除 sessions 表
            self._db.conn.execute(
                "UPDATE sessions SET is_active = 0 WHERE session_id = ?",
                (session_id,),
            )
            stats["sessions"] = True

            # 2. 硬删除 messages 表
            self._db.conn.execute(
                "DELETE FROM messages WHERE session_id = ?",
                (session_id,),
            )
            stats["messages"] = True

            # 3. 硬删除 images 表
            count_row = self._db.conn.execute(
                "SELECT COUNT(*) as cnt FROM images WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            stats["images"] = count_row["cnt"] if count_row else 0
            self._db.conn.execute(
                "DELETE FROM images WHERE session_id = ?",
                (session_id,),
            )

            # 4. 硬删除 context_memory 表
            self._db.conn.execute(
                "DELETE FROM context_memory WHERE session_id = ?",
                (session_id,),
            )
            stats["memory"] = True

            self._db.conn.commit()
            logger.info(
                f"[SessionStore] ✅ cascade_delete 完成 | "
                f"session_id={session_id[:8] if session_id else '?'}... | "
                f"images={stats['images']}"
            )
        except Exception as e:
            self._db.conn.rollback()
            logger.error(f"[SessionStore] ❌ cascade_delete 失败 | session_id={session_id} | error={e}")
        
        return stats

    def sync_session_from_sdk(
        self,
        session_id: str,
        session_info: Optional[Dict[str, Any]] = None,
        messages: Optional[List[Dict[str, Any]]] = None,
    ) -> bool:
        """从 SDK 数据同步到数据库（全量覆盖）

        Args:
            session_id: 会话 ID
            session_info: SDK 的会话信息
            messages: SDK 的消息列表

        Returns:
            是否成功
        """
        try:
            if session_info:
                self.upsert_session(session_info)

            if messages:
                # 先清空旧消息再写入
                self.delete_messages(session_id)
                self.save_messages_batch(session_id, messages)

            logger.info(f"[SessionStore] 从 SDK 同步完成: {session_id}")
            return True
        except Exception as e:
            logger.error(f"[SessionStore] sync_session_from_sdk 失败: {e}")
            return False

    # ===== 批量查询优化（避免 N+1） =====

    def search_messages_across_sessions(
        self,
        query: str,
        limit: int = 50,
        sessions_limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """跨会话搜索消息内容（单次 JOIN 查询，避免 N+1）

        Args:
            query: 搜索关键词
            limit: 最大返回结果数
            sessions_limit: 搜索的会话数上限

        Returns:
            匹配的消息列表，每项包含 session_id, message_type, role, content, turn_index, created_at
        """
        try:
            rows = self._db.conn.execute(
                """
                SELECT m.session_id, m.type, m.role, m.content, m.turn_index, m.created_at
                FROM messages m
                INNER JOIN (
                    SELECT session_id FROM sessions
                    WHERE is_active = 1
                    ORDER BY last_modified DESC
                    LIMIT ?
                ) s ON m.session_id = s.session_id
                WHERE m.content LIKE ?
                ORDER BY m.created_at DESC
                LIMIT ?
                """,
                (sessions_limit, f"%{query}%", limit),
            ).fetchall()
            return [dict(row) for row in rows]
        except Exception as e:
            logger.error(f"[SessionStore] search_messages_across_sessions 失败: {e}")
            return []

    def batch_get_content_summaries(
        self,
        session_ids: List[str],
    ) -> Dict[str, dict]:
        """批量获取多个会话的内容摘要（单次 IN 查询，避免 N+1）

        Args:
            session_ids: 会话 ID 列表

        Returns:
            {session_id: {summaries, extracted_count, message_count}}
        """
        if not session_ids:
            return {}
        try:
            placeholders = ",".join("?" for _ in session_ids)
            rows = self._db.conn.execute(
                f"""
                SELECT session_id, content_summary, extracted_count, message_count
                FROM sessions
                WHERE session_id IN ({placeholders}) AND is_active = 1
                """,
                session_ids,
            ).fetchall()

            result = {}
            for row in rows:
                summary = json.loads(row["content_summary"]) if row["content_summary"] else {}
                if isinstance(summary, str):
                    try:
                        summary = json.loads(summary)
                    except json.JSONDecodeError:
                        summary = {}
                result[row["session_id"]] = {
                    "summaries": summary.get("summaries", []),
                    "extracted_count": row["extracted_count"],
                    "message_count": row["message_count"],
                }
            return result
        except Exception as e:
            logger.error(f"[SessionStore] batch_get_content_summaries 失败: {e}")
            return {}


# ===== 全局实例 =====

_store: Optional[SessionStore] = None


def get_session_store() -> SessionStore:
    """获取 SessionStore 实例"""
    global _store
    if _store is None:
        _store = SessionStore()
    return _store