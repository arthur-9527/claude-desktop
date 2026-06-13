"""
跨 Session 上下文记忆系统

通过 MCP 工具暴露给 AI，让 AI 自行决定何时检索和整合跨 session 的知识。

MCP 工具：
- memory_search: 关键词检索跨 session 的记忆片段
- memory_compact: AI 自行压缩整合多条记忆

后台自动保存：
- save_memory_index: 每轮对话后自动将首条 prompt 和关键词索引写入 DB

设计哲学：
- 检索用纯 SQLite 关键词匹配（无 LLM 调用，零延迟）
- 压缩由 AI 在自己的推理过程中完成（tools 返回拼接文本，AI 自行整合）
- AI 完全自主决策何时调用，不强制注入
"""

import json
import time
from typing import Dict, Any

from loguru import logger

from backend.database.db import get_db


# ===== 关键词提取（纯规则，无 LLM 调用） =====

_CN_KEYWORDS = [
    "数据库", "API", "架构", "部署", "性能", "安全", "认证", "缓存",
    "队列", "日志", "监控", "测试", "CI/CD", "Docker", "Kubernetes",
    "前端", "后端", "微服务", "Python", "JavaScript", "TypeScript",
    "React", "Vue", "Node", "PostgreSQL", "MySQL", "Redis", "MongoDB",
    "配置", "环境", "错误", "调试", "优化", "重构", "文档", "接口",
    "设计模式", "算法", "数据结构", "网络", "协议", "HTTP", "WebSocket",
    "并发", "异步", "多线程", "进程", "内存", "磁盘", "备份", "恢复",
    "权限", "用户", "会话", "Token", "OAuth", "JWT",
]

_EN_KEYWORDS = [
    "database", "API", "architecture", "deployment", "performance",
    "security", "authentication", "caching", "queue", "logging",
    "monitoring", "testing", "CI/CD", "Docker", "Kubernetes",
    "frontend", "backend", "microservice", "Python", "JavaScript",
    "TypeScript", "React", "Vue", "Node", "PostgreSQL", "MySQL",
    "Redis", "MongoDB", "config", "environment", "error", "debugging",
    "optimization", "refactor", "documentation", "interface",
    "design pattern", "algorithm", "network", "protocol", "HTTP",
    "WebSocket", "concurrency", "async", "multithreading",
    "memory", "disk", "backup", "permission", "user", "session",
    "Token", "OAuth", "JWT",
]


def extract_keywords(text: str) -> list[str]:
    """从文本中提取关键词（纯规则匹配，零延迟）

    Args:
        text: 用户 prompt 或对话摘要

    Returns:
        匹配到的关键词列表（去重，最多 10 个）
    """
    if not text:
        return []

    text_lower = text.lower()
    matched: list[str] = []

    # 先匹配中文关键词
    for kw in _CN_KEYWORDS:
        if kw in text:
            matched.append(kw)

    # 再匹配英文关键词
    for kw in _EN_KEYWORDS:
        if kw.lower() in text_lower and kw not in matched:
            matched.append(kw)

    return matched[:10]


# ===== 后台自动保存（非 MCP 工具，agent 层面调用） =====

def save_memory_index(
    session_id: str,
    summary: str,
    message_count: int = 0,
    tool_names: list[str] | None = None,
) -> bool:
    """保存跨 session 记忆索引（每轮对话完成后自动调用）

    Args:
        session_id: SDK 的 session UUID
        summary: 首条用户 prompt 或摘要文本
        message_count: 对话轮数（用于判断是否有知识价值）
        tool_names: 使用的工具名称列表

    Returns:
        是否保存成功
    """
    # 门槛：少于 2 轮的对话不保存（闲聊/简单问答无知识价值）
    if message_count < 2:
        return False

    # 提取关键词
    keywords = extract_keywords(summary)
    if not keywords:
        return False

    db = get_db()
    try:
        db.conn.execute(
            """
            INSERT OR REPLACE INTO context_memory (
                session_id, summary, keywords, message_count, tool_names, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                summary,
                json.dumps(keywords, ensure_ascii=False),
                message_count,
                json.dumps(tool_names or [], ensure_ascii=False),
                time.time(),
            ),
        )
        db.conn.commit()
        logger.info(
            f"[ContextMemory] 保存记忆索引: session={session_id[:8]}..., "
            f"keywords={keywords}, turns={message_count}"
        )
        return True
    except Exception as e:
        logger.warning(f"[ContextMemory] 保存失败: {e}")
        return False


# ===== MCP 工具 =====

def create_context_memory_server():
    """创建 context_memory MCP Server

    使用 claude_agent_sdk 的 @tool 和 create_sdk_mcp_server。
    注册两个工具：
    - memory_search: 检索跨 session 的记忆
    - memory_compact: 压缩整合多条记忆

    Returns:
        SDK MCP Server dict 或 None
    """
    try:
        from claude_agent_sdk import tool, create_sdk_mcp_server

        @tool(
            "memory_search",
            "搜索跨会话的相关历史记忆。传入查询关键词或问题描述，返回相关的历史会话摘要。"
            "当用户提及之前讨论过的内容但当前上下文中没有时使用此工具。",
            {
                "query": str,
                "limit": int,
            },
        )
        async def memory_search(args):
            return await _memory_search_handler(args)

        @tool(
            "memory_compact",
            "将多条记忆压缩整合为一条紧凑的上下文摘要。当 memory_search 返回的结果较多（>3 条）时，"
            "调用此工具将它们合并为一段紧凑文本，方便直接纳入当前推理。",
            {
                "memory_ids": str,  # JSON 数组字符串，如 "[1,2,3]"
            },
        )
        async def memory_compact(args):
            return await _memory_compact_handler(args)

        server = create_sdk_mcp_server(
            name="context_memory",
            version="1.0.0",
            tools=[memory_search, memory_compact],
        )

        logger.info("[ContextMemory] MCP Server 已创建")
        return server

    except ImportError:
        logger.warning("[ContextMemory] SDK 不可用，memory 工具未注册")
        return None


async def _memory_search_handler(args: dict) -> dict:
    """memory_search 工具处理函数

    纯 SQLite 关键词匹配，无 LLM 调用。
    策略：
    1. 提取查询中的关键词
    2. SQLite LIKE 匹配 keywords 字段
    3. 无匹配时尝试模糊匹配 summary 字段
    """
    query = args.get("query", "")
    limit = args.get("limit", 5)

    if not query:
        return {
            "content": [{
                "type": "text",
                "text": json.dumps({
                    "success": False,
                    "error": "缺少 query 参数",
                }, ensure_ascii=False),
            }],
        }

    # 提取查询关键词
    query_keywords = extract_keywords(query)
    db = get_db()

    rows = []
    if query_keywords:
        # 用第一个关键词做 LIKE 匹配
        like_pattern = f"%{query_keywords[0]}%"
        cursor = db.conn.execute(
            """
            SELECT id, session_id, summary, keywords, message_count, tool_names, created_at
            FROM context_memory
            WHERE keywords LIKE ?
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (like_pattern, limit),
        )
        rows = cursor.fetchall()

    # 如果没有匹配到，尝试模糊搜索 summary
    if not rows:
        # 取 query 的前 20 个字符做模糊匹配
        fuzzy = query[:20].strip()
        if fuzzy:
            like_pattern = f"%{fuzzy}%"
            cursor = db.conn.execute(
                """
                SELECT id, session_id, summary, keywords, message_count, tool_names, created_at
                FROM context_memory
                WHERE summary LIKE ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (like_pattern, limit),
            )
            rows = cursor.fetchall()

    if not rows:
        return {
            "content": [{
                "type": "text",
                "text": json.dumps({
                    "success": True,
                    "memories": [],
                    "count": 0,
                    "query": query,
                    "hint": "未找到相关历史记忆。如果是首次讨论此话题，这是正常的。",
                }, ensure_ascii=False),
            }],
        }

    memories = []
    for r in rows:
        memories.append({
            "id": r["id"],
            "session_id": r["session_id"],
            "summary": r["summary"],
            "keywords": json.loads(r["keywords"]) if isinstance(r["keywords"], str) else r["keywords"],
            "message_count": r["message_count"],
            "tool_names": json.loads(r["tool_names"]) if isinstance(r["tool_names"], str) else r["tool_names"],
            "created_at": r["created_at"],
        })

    result_text = json.dumps({
        "success": True,
        "memories": memories,
        "count": len(memories),
        "query": query,
        "hint": (
            f"找到 {len(memories)} 条相关记忆。"
            "如果结果较多（>3条），可使用 memory_compact(memory_ids=[...]) 压缩整合。"
            "如果结果合适，直接基于这些记忆回答用户即可。"
        ),
    }, ensure_ascii=False)

    return {
        "content": [{"type": "text", "text": result_text}],
    }


async def _memory_compact_handler(args: dict) -> dict:
    """memory_compact 工具处理函数

    接收 memory_ids 列表，将对应记忆的 summary 拼接为紧凑文本。
    不自己做 LLM 压缩 —— 返回拼接文本，让 AI 在自己的推理中整合。
    """
    memory_ids_str = args.get("memory_ids", "[]")

    # 解析 memory_ids（可能是 JSON 字符串或直接列表）
    if isinstance(memory_ids_str, str):
        try:
            memory_ids = json.loads(memory_ids_str)
        except json.JSONDecodeError:
            return {
                "content": [{
                    "type": "text",
                    "text": json.dumps({
                        "success": False,
                        "error": "memory_ids 格式错误，需要 JSON 数组，如 '[1,2,3]'",
                    }, ensure_ascii=False),
                }],
            }
    elif isinstance(memory_ids_str, list):
        memory_ids = memory_ids_str
    else:
        return {
            "content": [{
                "type": "text",
                "text": json.dumps({
                    "success": False,
                    "error": "memory_ids 必须是 JSON 数组",
                }, ensure_ascii=False),
            }],
        }

    if not memory_ids:
        return {
            "content": [{
                "type": "text",
                "text": json.dumps({
                    "success": False,
                    "error": "memory_ids 不能为空",
                }, ensure_ascii=False),
            }],
        }

    # 从数据库读取指定记忆
    db = get_db()
    placeholders = ",".join("?" * len(memory_ids))
    try:
        cursor = db.conn.execute(
            f"""
            SELECT id, session_id, summary, keywords, message_count
            FROM context_memory
            WHERE id IN ({placeholders})
            ORDER BY created_at DESC
            """,
            memory_ids,
        )
        rows = cursor.fetchall()
    except Exception as e:
        return {
            "content": [{
                "type": "text",
                "text": json.dumps({
                    "success": False,
                    "error": f"数据库查询失败: {e}",
                }, ensure_ascii=False),
            }],
        }

    if not rows:
        return {
            "content": [{
                "type": "text",
                "text": json.dumps({
                    "success": False,
                    "error": f"未找到指定的记忆: {memory_ids}",
                }, ensure_ascii=False),
            }],
        }

    # 拼接为紧凑文本
    parts = []
    for r in rows:
        kw_str = ", ".join(
            json.loads(r["keywords"])
            if isinstance(r["keywords"], str) else r["keywords"]
        )
        parts.append(
            f"## 历史对话 (session={r['session_id'][:8]}..., {r['message_count']}轮)\n"
            f"关键词: {kw_str}\n"
            f"内容: {r['summary']}"
        )

    compacted = "\n\n---\n\n".join(parts)

    return {
        "content": [{
            "type": "text",
            "text": json.dumps({
                "success": True,
                "compacted": compacted,
                "count": len(rows),
                "hint": (
                    "以上是压缩后的历史上下文。请在你的推理中整合这些信息来回答用户。"
                    "不需要逐条复述，提炼关键点即可。"
                ),
            }, ensure_ascii=False),
        }],
    }