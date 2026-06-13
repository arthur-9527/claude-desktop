"""
用户偏好 MCP 工具

通过 MCP 工具暴露给 AI，让 AI 在对话中自行记录和检索用户偏好。
偏好数据持久化到 .claude/preferences.md，同时内存缓存加速读取。

MCP 工具：
- prefs_set: 记录一条用户偏好
- prefs_get: 读取指定偏好
- prefs_list: 列出所有已知偏好

preferences.md 格式：
    ---
    updated: "2026-06-09T12:00:00"
    version: "1.0"
    ---

    # 用户偏好

    ## 称呼
    - 小明

    ## 电影偏好
    - 科幻、悬疑

每个 ## 二级标题是一个偏好类别，下方列表项是值。
"""

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from loguru import logger


# ===== 内存缓存 =====
_prefs_cache: Dict[str, List[str]] = {}
_prefs_file: Optional[Path] = None


def _get_prefs_path() -> Path:
    """获取 preferences.md 路径（优先使用 config，确保打包后正确）"""
    global _prefs_file
    if _prefs_file is None:
        try:
            from backend.core.config import get_config
            _prefs_file = get_config().preferences_file_path
        except Exception:
            # 开发环境回退（user_prefs.py 在 backend/tools/ 下，需上溯两级）
            _prefs_file = Path(__file__).parent.parent / ".claude" / "preferences.md"
    return _prefs_file


def init_prefs() -> Dict[str, List[str]]:
    """初始化偏好缓存（启动时调用一次）

    从 preferences.md 读取所有偏好到内存。
    """
    global _prefs_cache
    _prefs_cache = _parse_prefs_file(_get_prefs_path())
    logger.info(f"[UserPrefs] 已加载 {len(_prefs_cache)} 条偏好")
    return _prefs_cache


def _parse_prefs_file(path: Path) -> Dict[str, List[str]]:
    """解析 preferences.md 文件

    提取所有 ## 标题和其下的列表项。
    """
    if not path.exists():
        return {}

    try:
        content = path.read_text(encoding="utf-8")
    except Exception:
        return {}

    # 跳过 YAML frontmatter
    body = content
    if content.startswith("---"):
        end = content.find("---", 3)
        if end != -1:
            body = content[end + 3:]

    prefs: Dict[str, List[str]] = {}
    current_key: Optional[str] = None

    for line in body.split("\n"):
        line = line.strip()

        # HTML 注释跳过
        if line.startswith("<!--") or line.startswith("-->"):
            continue

        # 二级标题 → 新类别
        if line.startswith("## "):
            current_key = line[3:].strip()
            if current_key not in prefs:
                prefs[current_key] = []
            continue

        # 列表项
        if line.startswith("- ") and current_key:
            value = line[2:].strip()
            if value and value not in prefs[current_key]:
                prefs[current_key].append(value)

    # 清理空类别
    return {k: v for k, v in prefs.items() if v}


def _write_prefs_file(path: Path, prefs: Dict[str, List[str]]) -> bool:
    """将偏好写入 preferences.md"""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    lines = ["---", f'updated: "{now}"', 'version: "1.0"', "---", "", "# 用户偏好", ""]
    lines.append("<!--")
    lines.append("此文件由 AI 自动维护。AI 会在对话中调用 prefs_set 工具记录你的偏好。")
    lines.append("你也可以手动编辑此文件，AI 会在下次对话时读取。")
    lines.append("-->")
    lines.append("")

    if not prefs:
        lines.append("_还没有记录的偏好，AI 会在对话中自动学习~_")
        lines.append("")
    else:
        for key in sorted(prefs.keys()):
            values = prefs[key]
            if not values:
                continue
            lines.append(f"## {key}")
            for v in values:
                lines.append(f"- {v}")
            lines.append("")

    try:
        path.write_text("\n".join(lines), encoding="utf-8")
        return True
    except Exception as e:
        logger.warning(f"[UserPrefs] 写入失败: {e}")
        return False


# ===== MCP 工具处理函数 =====

async def prefs_set_handler(args: dict) -> dict:
    """prefs_set 工具处理函数

    记录一条用户偏好。如果 key 已存在，追加 value（不重复）。
    """
    global _prefs_cache

    key = (args.get("key") or "").strip()
    value = (args.get("value") or "").strip()

    if not key:
        return _error("缺少 key 参数")
    if not value:
        return _error("缺少 value 参数")

    # 更新缓存
    if key not in _prefs_cache:
        _prefs_cache[key] = []
    if value not in _prefs_cache[key]:
        _prefs_cache[key].append(value)

    # 写回文件
    _write_prefs_file(_get_prefs_path(), _prefs_cache)

    logger.info(f"[UserPrefs] prefs_set: {key} = {value}")
    return {
        "content": [{
            "type": "text",
            "text": json.dumps({
                "success": True,
                "key": key,
                "value": value,
                "current_values": _prefs_cache[key],
            }, ensure_ascii=False),
        }],
    }


async def prefs_get_handler(args: dict) -> dict:
    """prefs_get 工具处理函数

    读取指定 key 的偏好值列表。
    """
    global _prefs_cache

    key = (args.get("key") or "").strip()
    if not key:
        return _error("缺少 key 参数")

    # 模糊匹配：支持部分匹配
    values = _prefs_cache.get(key, [])

    if not values:
        # 尝试模糊匹配
        for k, v in _prefs_cache.items():
            if key in k:
                values = v
                key = k
                break

    return {
        "content": [{
            "type": "text",
            "text": json.dumps({
                "success": True,
                "key": key,
                "values": values,
                "found": len(values) > 0,
                "hint": "未找到偏好" if not values else None,
            }, ensure_ascii=False),
        }],
    }


async def prefs_list_handler(args: dict) -> dict:
    """prefs_list 工具处理函数

    列出所有已知偏好。
    """
    global _prefs_cache

    if not _prefs_cache:
        return {
            "content": [{
                "type": "text",
                "text": json.dumps({
                    "success": True,
                    "preferences": {},
                    "count": 0,
                    "hint": "还没有记录任何偏好。当你注意到用户的习惯或偏好时，用 prefs_set 记录下来。",
                }, ensure_ascii=False),
            }],
        }

    return {
        "content": [{
            "type": "text",
            "text": json.dumps({
                "success": True,
                "preferences": _prefs_cache,
                "count": sum(len(v) for v in _prefs_cache.values()),
            }, ensure_ascii=False),
        }],
    }


def _error(message: str) -> dict:
    return {
        "content": [{
            "type": "text",
            "text": json.dumps({"success": False, "error": message}, ensure_ascii=False),
        }],
    }


# ===== MCP Server 创建 =====

def create_user_prefs_server():
    """创建 user_prefs MCP Server

    使用 claude_agent_sdk 的 @tool 和 create_sdk_mcp_server。
    注册三个工具：
    - prefs_set: 记录用户偏好
    - prefs_get: 读取指定偏好
    - prefs_list: 列出所有偏好

    Returns:
        SDK MCP Server dict 或 None
    """
    try:
        from claude_agent_sdk import tool, create_sdk_mcp_server

        @tool(
            "prefs_set",
            "记录一条用户偏好或习惯。当你注意到用户说「叫我XX」「我喜欢XX」「我习惯XX」「我常用XX」"
            "等表达个人偏好时，调用此工具记录下来。key 是偏好类别（如'称呼'、'电影偏好'），value 是具体内容。",
            {
                "key": str,
                "value": str,
            },
        )
        async def prefs_set(args):
            return await prefs_set_handler(args)

        @tool(
            "prefs_get",
            "读取用户之前记录的偏好。传入 key（偏好类别名）查询。支持模糊匹配。"
            "在对话开始时或用户问「你还记得我喜欢什么吗」时使用。",
            {
                "key": str,
            },
        )
        async def prefs_get(args):
            return await prefs_get_handler(args)

        @tool(
            "prefs_list",
            "列出所有已记录的用户偏好。在对话开始时调用，了解用户的习惯和喜好。",
            {},
        )
        async def prefs_list(args):
            return await prefs_list_handler(args)

        server = create_sdk_mcp_server(
            name="user_prefs",
            version="1.0.0",
            tools=[prefs_set, prefs_get, prefs_list],
        )

        logger.info("[UserPrefs] MCP Server 已创建")
        return server

    except ImportError:
        logger.warning("[UserPrefs] SDK 不可用，prefs 工具未注册")
        return None