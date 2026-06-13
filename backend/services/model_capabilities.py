"""
模型能力检测与缓存

启动时后台检测每个模型的连通性和多模态支持能力。
通过一次最小图片请求同时检测两个指标。

检测结果缓存到本地文件，后续直接使用。

缓存结构：
{
    "model_name": {
        "connected": true,      # 模型是否能连通
        "vision": false,        # 是否支持多模态
        "error": null,          # 错误信息（可选）
        "checked_at": "..."     # 检测时间
    }
}
"""

import json
import os
import time
import asyncio
import base64
import urllib.request
import urllib.error
from pathlib import Path
from typing import Dict, Optional, Any

from loguru import logger

# ===== 最小测试图片 =====

# 1x1 像素红色 WEBP 图片的 base64（最小可达的图片，~ 50 bytes）
# 这是合法的 WEBP 格式，任何支持多模态的模型都能处理
MIN_TEST_IMAGE_B64 = (
    "UklGRiQAAABXRUJQVlA4IBgAAAAwAQCdASoBAAEAAQAcJaQAA3AA/v+"
    "AAAA="
)

# 验证这个 base64 是否合法（解码后至少不是空）
assert len(base64.b64decode(MIN_TEST_IMAGE_B64)) > 0, "测试图片 base64 无效"


# ===== 缓存管理 =====

def _get_cache_path() -> Path:
    """获取缓存文件路径

    优先使用 CLAUDE_CONFIG_DIR 环境变量（由 Electron 注入），
    确保打包后指向持久化目录而非临时解压目录。
    """
    claude_config_dir = os.getenv("CLAUDE_CONFIG_DIR")
    if claude_config_dir:
        cache_dir = Path(claude_config_dir) / "model_cache"
    else:
        # 开发环境回退
        # model_capabilities.py 在 backend/services/ 下，需上溯两级
        cache_dir = Path(__file__).parent.parent / ".claude" / "model_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / "capabilities.json"


def _load_cache() -> Dict[str, Any]:
    """读取本地缓存"""
    path = _get_cache_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        # 清理过期缓存（超过 24 小时）
        now = time.time()
        expired = [k for k, v in data.items()
                   if v.get("checked_at", 0) < now - 86400]
        for k in expired:
            del data[k]
        if expired:
            logger.debug(f"[ModelCapabilities] 清理过期缓存: {expired}")
        return data
    except Exception as e:
        logger.warning(f"[ModelCapabilities] 读取缓存失败: {e}")
        return {}


def _save_cache(cache: Dict[str, Any]) -> None:
    """写入本地缓存"""
    try:
        path = _get_cache_path()
        path.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as e:
        logger.warning(f"[ModelCapabilities] 保存缓存失败: {e}")


# ===== 检测逻辑 =====

def _check_single_model(
    model_name: str,
    base_url: str,
    auth_token: str,
) -> Dict[str, Any]:
    """检测单个模型的能力

    发送最小图片请求，根据响应的 HTTP 状态码判断：
    - 200: 连通 + 支持图片
    - 400: 连通 + 不支持图片（模型拒绝图片输入）
    - 500: 不连通（连接错误、认证失败等）

    Args:
        model_name: 模型名称
        base_url: API 端点
        auth_token: 认证令牌

    Returns:
        检测结果 dict
    """
    if not base_url:
        return {
            "connected": None,
            "vision": None,
            "error": "未配置 base_url",
        }

    url = f"{base_url.rstrip('/')}/v1/messages"

    body = json.dumps({
        "model": model_name,
        "max_tokens": 10,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/webp",
                            "data": MIN_TEST_IMAGE_B64,
                        },
                    },
                    {"type": "text", "text": "hi"},
                ],
            }
        ],
    }).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {auth_token}",
            "anthropic-version": "2023-06-01",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            # 200 → 连通 + 支持图片
            logger.info(f"[ModelCapabilities] ✅ {model_name}: connected=true, vision=true")
            return {
                "connected": True,
                "vision": True,
                "error": None,
            }

    except urllib.error.HTTPError as e:
        status = e.code
        body_text = e.read().decode("utf-8", errors="replace")[:200]

        if status == 400:
            # 400 → 连通，但不支持图片
            logger.info(f"[ModelCapabilities] ⚠️ {model_name}: connected=true, vision=false ({body_text[:80]})")
            return {
                "connected": True,
                "vision": False,
                "error": body_text,
            }
        else:
            # 500+ → 不连通
            logger.warning(f"[ModelCapabilities] ❌ {model_name}: connected=false (HTTP {status}: {body_text[:80]})")
            return {
                "connected": False,
                "vision": None,
                "error": f"HTTP {status}: {body_text[:100]}",
            }

    except urllib.error.URLError as e:
        logger.warning(f"[ModelCapabilities] ❌ {model_name}: connected=false (网络错误: {e.reason})")
        return {
            "connected": False,
            "vision": None,
            "error": f"网络错误: {e.reason}",
        }

    except Exception as e:
        logger.warning(f"[ModelCapabilities] ❌ {model_name}: connected=false (未知错误: {e})")
        return {
            "connected": False,
            "vision": None,
            "error": str(e),
        }


# ===== 公共 API =====

class ModelCapabilities:
    """模型能力管理器

    提供类方法：
    - load() → 返回缓存的检测结果
    - detect(models: list) → 后台检测所有模型
    - get_model_capability(model_name) → 获取某个模型的能力
    - get_connected_models() → 获取所有能连通的模型
    """

    _cache: Dict[str, Any] = {}
    _loaded = False
    _model_ids: list = []  # 缓存的模型 ID 列表（从 /v1/models 获取）

    @classmethod
    def load(cls) -> Dict[str, Any]:
        """加载缓存"""
        if not cls._loaded:
            cls._cache = _load_cache()
            cls._loaded = True
        return cls._cache

    @classmethod
    def get(cls, model_name: str) -> Dict[str, Any]:
        """获取某个模型的能力（从缓存）"""
        cls.load()
        return cls._cache.get(model_name, {})

    @classmethod
    def get_connected_models(cls) -> list:
        """获取所有能连通的模型名称列表"""
        cls.load()
        return [
            name for name, cap in cls._cache.items()
            if cap.get("connected") is True
        ]

    @classmethod
    def supports_vision(cls, model_name: str) -> Optional[bool]:
        """模型是否支持多模态

        Returns:
            True: 支持
            False: 不支持
            None: 未知（未检测或缓存过期）
        """
        cls.load()
        cap = cls._cache.get(model_name, {})
        return cap.get("vision")

    @classmethod
    async def detect_all(
        cls,
        models: list,
        base_url: str,
        auth_token: str,
    ) -> None:
        """后台检测所有模型（异步并行）

        Args:
            models: 模型名称列表
            base_url: API 端点
            auth_token: 认证令牌
        """
        if not models:
            logger.info("[ModelCapabilities] 模型列表为空，跳过检测")
            return

        logger.info(f"[ModelCapabilities] 开始检测 {len(models)} 个模型...")

        def _run_single(name: str) -> tuple:
            result = _check_single_model(name, base_url, auth_token)
            return name, result

        loop = asyncio.get_event_loop()
        tasks = [loop.run_in_executor(None, _run_single, name) for name in models]

        results = await asyncio.gather(*tasks, return_exceptions=True)

        cache = cls.load()
        for item in results:
            if isinstance(item, Exception):
                logger.error(f"[ModelCapabilities] 检测异常: {item}")
                continue
            name, result = item
            result["checked_at"] = time.time()
            cache[name] = result
            logger.info(
                f"[ModelCapabilities] {name}: "
                f"connected={result['connected']}, "
                f"vision={result['vision']}"
            )

        _save_cache(cache)
        cls._cache = cache

        success_count = sum(1 for v in cache.values() if v.get("connected") is True)
        logger.info(
            f"[ModelCapabilities] 检测完成: "
            f"{len(cache)}/={len(models)} 个模型已检测, "
            f"{success_count} 个可连通"
        )

    @classmethod
    def is_fresh(cls, max_age_hours: float = 4) -> bool:
        """检查缓存文件是否在指定时间内更新过

        Returns:
            True: 缓存文件存在且在 max_age_hours 内被修改过
            False: 缓存不存在或已过期
        """
        path = _get_cache_path()
        if not path.exists():
            return False
        mtime = path.stat().st_mtime
        age_seconds = time.time() - mtime
        return age_seconds < max_age_hours * 3600

    @classmethod
    def set_model_ids(cls, model_ids: list) -> None:
        """缓存从 API 获取的模型 ID 列表"""
        cls._model_ids = list(model_ids)

    @classmethod
    def get_model_ids(cls) -> list:
        """获取缓存的模型 ID 列表"""
        return list(cls._model_ids)

    @classmethod
    def add_model(cls, model_name: str, capability: Dict[str, Any]) -> None:
        """手动添加/更新模型能力（来自运行时检测）"""
        cls.load()
        capability["checked_at"] = time.time()
        cls._cache[model_name] = capability
        _save_cache(cls._cache)

    @classmethod
    def clear_cache(cls) -> None:
        """清空缓存"""
        cls._cache = {}
        cls._loaded = False
        path = _get_cache_path()
        if path.exists():
            path.unlink()
        logger.info("[ModelCapabilities] 缓存已清空")