"""
图片持久化存储

提供基于 SQLite 的图片 CRUD 操作，作为 ImageCache 内存缓存的持久层。
内存缓存命中时直接返回；未命中时回退到数据库读取，并回填内存缓存。

使用方式：
    store = get_image_store()
    store.save(image_id, session_id, base64_data, thumbnail, width, height, format)
    data = store.get(image_id)  # 返回完整图片数据或 None
    store.delete_by_session(session_id)
"""

import time
from typing import Optional, Dict, Any, List
from loguru import logger

from backend.database.db import get_db


class ImageStore:
    """图片持久化存储

    功能：
    - 保存图片到 SQLite（base64_data + thumbnail）
    - 按 image_id 查询完整数据
    - 按 session_id 批量删除（级联）
    - 按 session_id 查询图片列表

    使用方式：
        store = ImageStore()
        store.save(img_id, session_id, base64, thumb, 1280, 720, "jpeg")
        data = store.get(img_id)
    """

    def __init__(self):
        self._db = get_db()

    # ===== 保存 =====

    def save(
        self,
        image_id: str,
        session_id: str,
        base64_data: str,
        thumbnail: str,
        width: int,
        height: int,
        format: str = "jpeg",
    ) -> bool:
        """保存图片到数据库

        Args:
            image_id: 图片唯一标识
            session_id: 所属会话 ID
            base64_data: 原图 Base64（720p）
            thumbnail: 缩略图 Base64（240px）
            width: 原图宽度
            height: 原图高度
            format: 图片格式（jpeg/webp）

        Returns:
            是否成功
        """
        try:
            self._db.conn.execute(
                """
                INSERT OR REPLACE INTO images (
                    image_id, session_id, base64_data, thumbnail,
                    width, height, format, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    image_id, session_id, base64_data, thumbnail,
                    width, height, format, time.time(),
                ),
            )
            self._db.conn.commit()
            logger.debug(
                f"[ImageStore] 💾 图片已持久化: id={image_id}, "
                f"session={session_id}, "
                f"data={len(base64_data) // 1024}KB, "
                f"thumb={len(thumbnail) // 1024}KB"
            )
            return True
        except Exception as e:
            logger.error(f"[ImageStore] ❌ 保存图片失败: id={image_id}, error={e}")
            return False

    # ===== 查询 =====

    def get(self, image_id: str) -> Optional[Dict[str, Any]]:
        """获取图片完整数据

        Args:
            image_id: 图片 ID

        Returns:
            图片数据字典或 None:
            {
                "image_id": str,
                "session_id": str,
                "base64_data": str,
                "thumbnail": str,
                "width": int,
                "height": int,
                "format": str,
            }
        """
        try:
            row = self._db.conn.execute(
                """
                SELECT image_id, session_id, base64_data, thumbnail,
                       width, height, format
                FROM images
                WHERE image_id = ?
                """,
                (image_id,),
            ).fetchone()

            if not row:
                return None

            return {
                "image_id": row["image_id"],
                "session_id": row["session_id"],
                "base64_data": row["base64_data"],
                "thumbnail": row["thumbnail"],
                "width": row["width"],
                "height": row["height"],
                "format": row["format"],
            }
        except Exception as e:
            logger.error(f"[ImageStore] ❌ 查询图片失败: id={image_id}, error={e}")
            return None

    def get_thumbnail(self, image_id: str) -> Optional[str]:
        """获取图片缩略图（仅返回 base64 字符串）

        Args:
            image_id: 图片 ID

        Returns:
            缩略图 Base64 或 None
        """
        try:
            row = self._db.conn.execute(
                "SELECT thumbnail FROM images WHERE image_id = ?",
                (image_id,),
            ).fetchone()
            return row["thumbnail"] if row else None
        except Exception as e:
            logger.error(f"[ImageStore] ❌ 查询缩略图失败: id={image_id}, error={e}")
            return None

    def get_full(self, image_id: str) -> Optional[str]:
        """获取原图 Base64

        Args:
            image_id: 图片 ID

        Returns:
            原图 Base64 或 None
        """
        try:
            row = self._db.conn.execute(
                "SELECT base64_data FROM images WHERE image_id = ?",
                (image_id,),
            ).fetchone()
            return row["base64_data"] if row else None
        except Exception as e:
            logger.error(f"[ImageStore] ❌ 查询原图失败: id={image_id}, error={e}")
            return None

    def get_by_session(self, session_id: str) -> List[Dict[str, Any]]:
        """获取会话的所有图片元数据（仅缩略图，不含原图）

        用于加载历史消息时快速获取图片信息。

        Args:
            session_id: 会话 ID

        Returns:
            图片列表，每项含 image_id, thumbnail, width, height, format
        """
        try:
            rows = self._db.conn.execute(
                """
                SELECT image_id, thumbnail, width, height, format
                FROM images
                WHERE session_id = ?
                ORDER BY created_at ASC
                """,
                (session_id,),
            ).fetchall()

            return [
                {
                    "image_id": row["image_id"],
                    "thumbnail": row["thumbnail"],
                    "width": row["width"],
                    "height": row["height"],
                    "format": row["format"],
                }
                for row in rows
            ]
        except Exception as e:
            logger.error(f"[ImageStore] ❌ 查询会话图片失败: session={session_id}, error={e}")
            return []

    # ===== 存在性检查 =====

    def exists(self, image_id: str) -> bool:
        """检查图片是否存在

        Args:
            image_id: 图片 ID

        Returns:
            是否存在
        """
        try:
            row = self._db.conn.execute(
                "SELECT 1 FROM images WHERE image_id = ?",
                (image_id,),
            ).fetchone()
            return row is not None
        except Exception as e:
            logger.error(f"[ImageStore] ❌ 检查图片存在性失败: id={image_id}, error={e}")
            return False

    # ===== 删除 =====

    def delete(self, image_id: str) -> bool:
        """删除单张图片

        Args:
            image_id: 图片 ID

        Returns:
            是否成功
        """
        try:
            self._db.conn.execute(
                "DELETE FROM images WHERE image_id = ?",
                (image_id,),
            )
            self._db.conn.commit()
            logger.debug(f"[ImageStore] 🗑️ 删除图片: id={image_id}")
            return True
        except Exception as e:
            logger.error(f"[ImageStore] ❌ 删除图片失败: id={image_id}, error={e}")
            return False

    def delete_by_session(self, session_id: str) -> int:
        """删除会话的所有图片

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
                f"[ImageStore] 🗑️ 删除会话图片: "
                f"session={session_id}, count={count}"
            )
            return count
        except Exception as e:
            logger.error(f"[ImageStore] ❌ 删除会话图片失败: session={session_id}, error={e}")
            return 0


# ===== 全局实例 =====

_image_store: Optional[ImageStore] = None


def get_image_store() -> ImageStore:
    """获取 ImageStore 实例"""
    global _image_store
    if _image_store is None:
        _image_store = ImageStore()
    return _image_store