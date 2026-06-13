"""
图片读取 MCP 工具

提供 read_image(image_id) 工具，让 LLM 按需从 ImageCache（内存 → SQLite 回退）
获取图片并写出到临时文件，返回文件路径供模型后续使用。
"""

import base64
import json
import os
import time
from pathlib import Path
from typing import Any
from loguru import logger


_IMAGES_TEMP_DIR: str | None = None
# 与 ImageCache 默认 TTL 保持一致
_CLEANUP_TTL: int = 3600


def _cleanup_old_files(temp_dir: str) -> None:
    """清理过期临时文件（超过 TTL 的删除）"""
    now = time.time()
    count = 0
    try:
        for fname in os.listdir(temp_dir):
            fpath = os.path.join(temp_dir, fname)
            if not os.path.isfile(fpath):
                continue
            if now - os.path.getmtime(fpath) > _CLEANUP_TTL:
                os.remove(fpath)
                count += 1
        if count:
            logger.info(f"[ImageTools] 清理过期临时文件: {count} 个")
    except Exception as e:
        logger.warning(f"[ImageTools] 清理临时文件失败: {e}")


def _get_images_temp_dir() -> str:
    """获取图片临时目录（.claude/images_temp/）"""
    global _IMAGES_TEMP_DIR
    if _IMAGES_TEMP_DIR is None:
        from backend.core.config import get_config
        claude_dir = get_config().claude_dir_path
        temp_dir = claude_dir / "images_temp"
        temp_dir.mkdir(parents=True, exist_ok=True)
        _IMAGES_TEMP_DIR = str(temp_dir)
        logger.info(f"[ImageTools] 图片临时目录: {_IMAGES_TEMP_DIR}")
        # 启动时清理一次
        _cleanup_old_files(_IMAGES_TEMP_DIR)
    return _IMAGES_TEMP_DIR


def create_image_mcp_server():
    """创建图片读取 MCP Server

    注册 read_image 工具，使 LLM 可以通过 image_id 按需获取图片数据。
    该工具将图片解码后写入 .claude/images_temp/，返回文件路径。
    """
    try:
        from claude_agent_sdk import tool, create_sdk_mcp_server

        @tool(
            "read_image",
            "读取指定 image_id 的图片并返回文件路径。"
            "图片会解码到 .claude/images_temp/ 目录下，返回包含 image_id、"
            "分辨率、文件路径和格式的 JSON。你可以用返回的 file_path 做后续处理。",
            {
                "image_id": str,
            },
        )
        async def read_image(args):
            image_id = args.get("image_id", "")
            if not image_id:
                logger.warning("[ImageTools] read_image 缺少 image_id 参数")
                return {
                    "content": [{
                        "type": "text",
                        "text": json.dumps({"error": "image_id 参数不能为空", "image_id": ""}),
                    }],
                }

            logger.info(f"[ImageTools] read_image 被调用: image_id={image_id}")

            # 每次调用时顺便清理过期临时文件
            _cleanup_old_files(_get_images_temp_dir())

            # 从 ImageCache 获取（内存 → DB 回退）
            from backend.database.image_cache import get_image_cache
            cache = get_image_cache()
            cached = cache.get(image_id)

            if cached is None:
                logger.warning(f"[ImageTools] 图片未找到: {image_id}")
                return {
                    "content": [{
                        "type": "text",
                        "text": json.dumps({"error": f"图片未找到: {image_id}，可能已过期或已被删除。", "image_id": image_id}),
                    }],
                }

            base64_data = cached.get("base64_data", "")
            img_format = cached.get("format", "jpeg")
            width = cached.get("width", 0)
            height = cached.get("height", 0)
            size_kb = len(base64_data) / 1024 if base64_data else 0

            # 解码 base64 并写入临时文件
            try:
                img_bytes = base64.b64decode(base64_data)
                temp_dir = _get_images_temp_dir()
                file_name = f"{image_id}.{img_format}"
                file_path = os.path.join(temp_dir, file_name)
                with open(file_path, "wb") as f:
                    f.write(img_bytes)
                logger.info(
                    f"[ImageTools] 图片已写出到文件: {file_path}, "
                    f"{len(img_bytes)} bytes"
                )
            except Exception as e:
                logger.error(f"[ImageTools] 图片写出失败: image_id={image_id}, error={e}")
                return {
                    "content": [{
                        "type": "text",
                        "text": json.dumps({"error": f"图片写出失败: {e}", "image_id": image_id}),
                    }],
                }

            logger.info(
                f"[ImageTools] read_image 成功: "
                f"image_id={image_id}, {width}x{height}, "
                f"{size_kb:.1f}KB, format={img_format}, "
                f"file_path={file_path}"
            )

            return {
                "content": [{
                    "type": "text",
                    "text": json.dumps({
                        "image_id": image_id,
                        "resolution": f"{width}x{height}",
                        "width": width,
                        "height": height,
                        "image_type": img_format,
                        "size_kb": round(size_kb, 1),
                        "file_path": file_path,
                    }),
                }],
            }

        server = create_sdk_mcp_server(
            name="image_tools",
            version="1.0.0",
            tools=[read_image],
        )

        logger.info("[ImageTools] MCP Server 已创建 (1 个工具: read_image)")
        return server

    except ImportError as e:
        logger.warning(f"[ImageTools] SDK 不可用，工具未注册: {e}")
        return None
