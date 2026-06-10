"""
图片内存缓存

提供基于内存的图片缓存，按 image_id 索引。
后续将扩展数据库持久化支持。

使用方式：
    cache = get_image_cache()
    cache.set(image_id, base64_data, format="webp")
    data = cache.get(image_id)
    cache.delete(image_id)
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
                f"[ImageCache] ⚠️ 内存占用 {total_mb:.1f}MB 超过限制 {self._max_size_mb}MB，请考虑清理"
            )

        return True

    def get(self, image_id: str) -> Optional[Dict[str, Any]]:
        """获取缓存图片
        
        Args:
            image_id: 图片 ID
        
        Returns:
            图片数据字典或 None
        """
        cached = self._store.get(image_id)
        if cached is None:
            return None

        # 检查过期
        if time.time() - cached.created_at > self._ttl_seconds:
            self.delete(image_id)
            return None

        return {
            "image_id": cached.image_id,
            "base64_data": cached.base64_data,
            "width": cached.width,
            "height": cached.height,
            "thumbnail": cached.thumbnail,
            "format": cached.format,
        }

    def get_thumbnail(self, image_id: str) -> Optional[str]:
        """获取缩略图
        
        Args:
            image_id: 图片 ID
        
        Returns:
            缩略图 Base64 或 None
        """
        cached = self._store.get(image_id)
        if cached is None:
            return None

        if time.time() - cached.created_at > self._ttl_seconds:
            self.delete(image_id)
            return None

        return cached.thumbnail

    def get_full(self, image_id: str) -> Optional[str]:
        """获取原图 Base64
        
        Args:
            image_id: 图片 ID
        
        Returns:
            原图 Base64 或 None
        """
        cached = self._store.get(image_id)
        if cached is None:
            return None

        if time.time() - cached.created_at > self._ttl_seconds:
            self.delete(image_id)
            return None

        return cached.base64_data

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