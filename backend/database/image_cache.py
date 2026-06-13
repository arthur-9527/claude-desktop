"""
图片内存缓存 + 数据库持久化

双层缓存架构：
1. 内存层（ImageCache）：LRU-like 热数据缓存，默认 200MB / 1h TTL
2. 持久层（ImageStore）：SQLite 存储，永久保留

内存缓存命中时直接返回；未命中时回退到数据库读取，并回填内存缓存。

使用方式：
    cache = get_image_cache()
    cache.set(image_id, base64_data, format="jpeg")          # 仅内存
    cache.set_with_persist(image_id, session_id, ...)         # 内存 + DB
    data = cache.get(image_id)                               # 内存 → DB 回退
    cache.delete(image_id)                                   # 仅内存
"""

import time
import uuid
from typing import Optional, Dict, Any
from dataclasses import dataclass, field
from loguru import logger


@dataclass
class CachedImage:
    """缓存的图片数据"""
    image_id: str
    base64_data: str
    width: int
    height: int
    thumbnail: str  # 缩略图 Base64
    format: str = "webp"
    created_at: float = field(default_factory=time.time)


class ImageCache:
    """图片内存缓存
    
    功能：
    - 存储图片 Base64 数据
    - 按 image_id 索引
    - 支持过期清理
    - 内存占用估算与警告
    
    使用方式：
        cache = ImageCache(max_size_mb=200, ttl_seconds=3600)
        cache.set(img_id, data, width=1280, height=720, thumbnail=thumb)
        cached = cache.get(img_id)
    """

    def __init__(self, max_size_mb: int = 200, ttl_seconds: int = 3600):
        """初始化图片缓存
        
        Args:
            max_size_mb: 最大内存占用（MB），超过时警告
            ttl_seconds: 缓存过期时间（秒），默认1小时
        """
        self._store: Dict[str, CachedImage] = {}
        self._max_size_mb = max_size_mb
        self._ttl_seconds = ttl_seconds
        self._total_bytes = 0
        logger.info(f"[ImageCache] 初始化完成: max={max_size_mb}MB, ttl={ttl_seconds}s")

    def generate_id(self) -> str:
        """生成唯一图片 ID"""
        return f"img_{uuid.uuid4().hex[:12]}"

    def set(
        self,
        image_id: str,
        base64_data: str,
        width: int,
        height: int,
        thumbnail: str,
        format: str = "webp",
    ) -> bool:
        """缓存图片
        
        Args:
            image_id: 图片唯一标识
            base64_data: 图片 Base64 数据（720p原图）
            width: 原图宽度
            height: 原图高度
            thumbnail: 缩略图 Base64（200px）
            format: 图片格式 (webp/jpeg)
        
        Returns:
            是否成功
        """
        # 清理过期条目
        self.clear_expired()

        cached = CachedImage(
            image_id=image_id,
            base64_data=base64_data,
            width=width,
            height=height,
            thumbnail=thumbnail,
            format=format,
        )

        # 计算字节大小
        data_bytes = len(base64_data.encode('utf-8'))
        thumb_bytes = len(thumbnail.encode('utf-8'))

        # 如果已存在，先减去旧的
        if image_id in self._store:
            old = self._store[image_id]
            old_size = len(old.base64_data.encode('utf-8')) + len(old.thumbnail.encode('utf-8'))
            self._total_bytes -= old_size

        self._store[image_id] = cached
        self._total_bytes += data_bytes + thumb_bytes

        total_mb = self._total_bytes / (1024 * 1024)
        logger.debug(
            f"[ImageCache] 缓存图片: id={image_id}, "
            f"data={data_bytes / 1024:.1f}KB, thumb={thumb_bytes / 1024:.1f}KB, "
            f"total={total_mb:.1f}MB/{self._max_size_mb}MB"
        )

        if total_mb > self._max_size_mb:
            logger.warning(
                f"[ImageCache] ⚠️ 内存占用 {total_mb:.1f}MB 超过限制 {self._max_size_mb}MB，自动清理..."
            )
            self._evict_lru()

        return True

    def _evict_lru(self) -> None:
        """LRU 淘汰：删除最旧的条目直到低于 80% 限制"""
        target_bytes = int(self._max_size_mb * 0.8 * 1024 * 1024)
        if self._total_bytes <= target_bytes:
            return

        sorted_items = sorted(self._store.items(), key=lambda x: x[1].created_at)
        evicted = 0
        for img_id, cached in sorted_items:
            if self._total_bytes <= target_bytes:
                break
            self.delete(img_id)
            evicted += 1

        if evicted:
            logger.info(
                f"[ImageCache] LRU 淘汰完成: {evicted} 张, "
                f"释放后 {self._total_bytes / (1024 * 1024):.1f}MB"
            )

    def set_with_persist(
        self,
        image_id: str,
        session_id: str,
        base64_data: str,
        width: int,
        height: int,
        thumbnail: str,
        format: str = "jpeg",
    ) -> bool:
        """缓存图片并持久化到数据库

        先写入内存缓存，再写入数据库。数据库写入失败不影响内存缓存。

        Args:
            image_id: 图片唯一标识
            session_id: 所属会话 ID
            base64_data: 图片 Base64 数据（720p原图）
            width: 原图宽度
            height: 原图高度
            thumbnail: 缩略图 Base64（240px）
            format: 图片格式 (jpeg/webp)

        Returns:
            是否成功（内存缓存成功即返回 True）
        """
        # 1. 先写入内存缓存
        self.set(image_id, base64_data, width, height, thumbnail, format)

        # 2. 持久化到数据库（惰性导入避免循环依赖）
        try:
            from backend.database.image_store import get_image_store
            store = get_image_store()
            store.save(
                image_id=image_id,
                session_id=session_id,
                base64_data=base64_data,
                thumbnail=thumbnail,
                width=width,
                height=height,
                format=format,
            )
        except Exception as e:
            logger.warning(f"[ImageCache] 持久化失败（内存缓存仍有效）: id={image_id}, error={e}")

        return True

    def get(self, image_id: str) -> Optional[Dict[str, Any]]:
        """获取缓存图片（内存 → DB 回退）

        优先从内存缓存读取；未命中时从数据库加载并回填内存。

        Args:
            image_id: 图片 ID

        Returns:
            图片数据字典或 None
        """
        cached = self._store.get(image_id)
        if cached is not None:
            # 检查过期
            if time.time() - cached.created_at > self._ttl_seconds:
                self.delete(image_id)
            else:
                return {
                    "image_id": cached.image_id,
                    "base64_data": cached.base64_data,
                    "width": cached.width,
                    "height": cached.height,
                    "thumbnail": cached.thumbnail,
                    "format": cached.format,
                }

        # 内存未命中 → 从数据库加载
        try:
            from backend.database.image_store import get_image_store
            store = get_image_store()
            row = store.get(image_id)
            if row is not None:
                # 回填内存缓存
                self.set(
                    image_id=row["image_id"],
                    base64_data=row["base64_data"],
                    width=row["width"],
                    height=row["height"],
                    thumbnail=row["thumbnail"],
                    format=row["format"],
                )
                logger.debug(f"[ImageCache] 📥 DB 回填内存: id={image_id}")
                return row
        except Exception as e:
            logger.warning(f"[ImageCache] DB 回退加载失败: id={image_id}, error={e}")

        return None

    def get_thumbnail(self, image_id: str) -> Optional[str]:
        """获取缩略图（内存 → DB 回退）

        优先从内存缓存读取；未命中时从数据库加载缩略图。

        Args:
            image_id: 图片 ID

        Returns:
            缩略图 Base64 或 None
        """
        cached = self._store.get(image_id)
        if cached is not None:
            if time.time() - cached.created_at > self._ttl_seconds:
                self.delete(image_id)
            else:
                return cached.thumbnail

        # 内存未命中 → 从数据库加载缩略图
        try:
            from backend.database.image_store import get_image_store
            store = get_image_store()
            thumb = store.get_thumbnail(image_id)
            if thumb is not None:
                logger.debug(f"[ImageCache] 📥 DB 回退缩略图: id={image_id}")
                return thumb
        except Exception as e:
            logger.warning(f"[ImageCache] DB 回退缩略图失败: id={image_id}, error={e}")

        return None

    def get_full(self, image_id: str) -> Optional[str]:
        """获取原图 Base64（内存 → DB 回退）

        优先从内存缓存读取；未命中时从数据库加载原图并回填内存。

        Args:
            image_id: 图片 ID

        Returns:
            原图 Base64 或 None
        """
        cached = self._store.get(image_id)
        if cached is not None:
            if time.time() - cached.created_at > self._ttl_seconds:
                self.delete(image_id)
            else:
                return cached.base64_data

        # 内存未命中 → 从数据库加载完整数据
        try:
            from backend.database.image_store import get_image_store
            store = get_image_store()
            full = store.get_full(image_id)
            if full is not None:
                logger.debug(f"[ImageCache] 📥 DB 回退原图: id={image_id}")
                return full
        except Exception as e:
            logger.warning(f"[ImageCache] DB 回退原图失败: id={image_id}, error={e}")

        return None

    def delete(self, image_id: str) -> bool:
        """删除缓存图片
        
        Args:
            image_id: 图片 ID
        
        Returns:
            是否成功
        """
        if image_id not in self._store:
            return False

        cached = self._store.pop(image_id)
        data_bytes = len(cached.base64_data.encode('utf-8'))
        thumb_bytes = len(cached.thumbnail.encode('utf-8'))
        self._total_bytes -= data_bytes + thumb_bytes
        logger.debug(f"[ImageCache] 删除图片: id={image_id}")
        return True

    def clear_expired(self) -> int:
        """清理过期图片
        
        Returns:
            清理数量
        """
        now = time.time()
        expired_ids = [
            img_id for img_id, cached in self._store.items()
            if now - cached.created_at > self._ttl_seconds
        ]

        for img_id in expired_ids:
            self.delete(img_id)

        if expired_ids:
            logger.info(f"[ImageCache] 清理过期图片: {len(expired_ids)} 张")

        return len(expired_ids)

    def clear_all(self) -> int:
        """清空所有缓存
        
        Returns:
            清理数量
        """
        count = len(self._store)
        self._store.clear()
        self._total_bytes = 0
        logger.info(f"[ImageCache] 清空全部缓存: {count} 张")
        return count

    @property
    def count(self) -> int:
        """当前缓存数量"""
        return len(self._store)

    @property
    def total_mb(self) -> float:
        """当前内存占用（MB）"""
        return self._total_bytes / (1024 * 1024)


# ===== 全局实例 =====

_image_cache: Optional[ImageCache] = None


def get_image_cache() -> ImageCache:
    """获取图片缓存实例"""
    global _image_cache
    if _image_cache is None:
        _image_cache = ImageCache(max_size_mb=200, ttl_seconds=3600)
    return _image_cache