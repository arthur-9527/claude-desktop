"""
数据库会话查询 MCP 工具

为 AI Agent 提供自主查询会话记忆数据库的能力。
AI 可以通过这些工具自行检索历史会话内容，无需手动注入。

工具列表：
- db_get_current_session: 获取当前会话信息和摘要
- db_get_session: 获取指定会话的信息和内容摘要
- db_list_sessions: 列出所有会话摘要（支持分页和关键词搜索）
- db_search_content: 在所有会话的消息中搜索关键词
- db_extract_summary: 为指定会话提取内容摘要段（AI 主动调用）

设计理念：
- AI 完全自主决定何时查询、如何查询
- 双层架构：先查 context_memory 关键词索引，再读完整摘要
- 增量提取：每 20 条消息为一个段落，已提取的段落固定
"""

import json
import time
from typing import Any
from loguru import logger

from backend.database.session_store import get_session_store
from backend.database.session_summarizer import (
    check_and_extract_sync,
    save_summary_block,
    get_need_extraction_blocks,
)
from backend.tools.context_memory import extract_keywords


def create_session_mcp_server():
    """创建 session_tools MCP Server

    注册数据库查询工具，让 AI 可以自主检索会话记忆。

    Returns:
        SDK MCP Server dict 或 None
    """
    try:
        from claude_agent_sdk import tool, create_sdk_mcp_server

        @tool(
            "db_get_current_session",
            "获取当前会话的完整信息，包括 session_id、消息条数、已提取摘要条数和内容摘要列表。"
            "当你需要了解当前上下文或回顾本次会话中的讨论内容时，首先调用此工具。",
            {},
        )
        async def db_get_current_session(args):
            return await _handle_get_current_session(args)

        @tool(
            "db_get_session",
            "获取指定会话的详细信息，包括内容摘要。传入 session_id 可查看该会话已经提取的摘要段落。"
            "用于回忆特定历史会话的内容。",
            {
                "session_id": str,
            },
        )
        async def db_get_session(args):
            return await _handle_get_session(args)

        @tool(
            "db_list_sessions",
            "列出自近到远的所有会话及其内容摘要。"
            "当用户询问之前的对话或需要跨会话检索信息时使用此工具。"
            "支持关键词搜索（search 参数）和分页。",
            {
                "limit": int,
                "offset": int,
                "search": str,
            },
        )
        async def db_list_sessions(args):
            return await _handle_list_sessions(args)

        @tool(
            "db_search_content",
            "在所有会话的消息内容中搜索关键词，返回匹配的消息片段和所属会话信息。"
            "当你需要精确查找某段具体对话内容时使用此工具。",
            {
                "query": str,
                "limit": int,
            },
        )
        async def db_search_content(args):
            return await _handle_search_content(args)

        @tool(
            "db_extract_summary",
            "【摘要提取技能】为指定会话提取内容摘要。"
            "系统会按 20 条消息为一个段落提取，已提取的段落不会变更。"
            "当你发现某个会话有新的未提取消息时，调用此工具进行提取。"
            "提取完成后，你会收到格式化的消息内容，需要在推理中整合为摘要。"
            "如果有多个段落，请逐段调用此工具。",
            {
                "session_id": str,
            },
        )
        async def db_extract_summary(args):
            return await _handle_extract_summary(args)

        @tool(
            "db_save_summary",
            "【摘要保存】保存你经过推理整合后的摘要内容到数据库。"
            "在调用 db_extract_summary 获取原始消息后，由你阅读并总结，然后调用此工具保存摘要。"
            "block_index 和 keywords 需要根据你分析的内容填写。",
            {
                "session_id": str,
                "block_index": int,
                "content_summary": str,
                "keywords": list,
            },
        )
        async def db_save_summary(args):
            return await _handle_save_summary(args)

        server = create_sdk_mcp_server(
            name="session_tools",
            version="1.0.0",
            tools=[
                db_get_current_session,
                db_get_session,
                db_list_sessions,
                db_search_content,
                db_extract_summary,
                db_save_summary,
            ],
        )

        logger.info("[SessionTools] MCP Server 已创建 (6 个工具)")
        return server

    except ImportError as e:
        logger.warning(f"[SessionTools] SDK 不可用，工具未注册: {e}")
        return None


async def _handle_get_current_session(args: dict) -> dict:
    """获取当前会话信息

    注意：此工具需要与 session_id 传递机制配合。
    当前 session_id 由调用上下文提供，这里查询最近的会话。
    """
    store = get_session_store()
    sessions = store.list_sessions(limit=1, offset=0)

    if not sessions:
        return _text_response({
            "success": True,
            "session": None,
            "hint": "当前没有活跃的会话。开始对话后将自动创建会话。",
        })

    session = sessions[0]
    session_id = session["session_id"]
    summary = store.get_content_summary(session_id)

    return _text_response({
        "success": True,
        "session": {
            "session_id": session_id,
            "custom_title": session.get("custom_title"),
            "summary": session.get("summary", "")[:200],
            "first_prompt": session.get("first_prompt", "")[:200],
            "message_count": summary["message_count"],
            "extracted_count": summary["extracted_count"],
            "total_turns": session.get("total_turns", 0),
            "last_modified": session.get("last_modified"),
            "summaries": summary["summaries"],
        },
        "hint": (
            f"当前会话有 {summary['message_count']} 条消息，"
            f"已提取 {summary['extracted_count']} 条（{len(summary['summaries'])} 个段落）。"
            "你可以调用 db_extract_summary 提取未处理的段落，"
            "或调用 db_get_session(session_id=...) 查看其他会话。"
        ),
    })


async def _handle_get_session(args: dict) -> dict:
    """获取指定会话信息"""
    session_id = args.get("session_id", "")
    if not session_id:
        return _text_response({
            "success": False,
            "error": "缺少 session_id 参数",
        })

    store = get_session_store()
    session = store.get_session(session_id)

    if not session:
        return _text_response({
            "success": True,
            "session": None,
            "hint": f"未找到会话 {session_id[:12]}... 可能已被删除。",
        })

    summary = store.get_content_summary(session_id)

    return _text_response({
        "success": True,
        "session": {
            "session_id": session_id,
            "custom_title": session.get("custom_title"),
            "summary": session.get("summary", "")[:200],
            "first_prompt": session.get("first_prompt", "")[:200],
            "message_count": summary["message_count"],
            "extracted_count": summary["extracted_count"],
            "total_turns": session.get("total_turns", 0),
            "last_modified": session.get("last_modified"),
            "summaries": summary["summaries"],
        },
        "hint": (
            f"该会话有 {summary['message_count']} 条消息，"
            f"已提取 {len(summary['summaries'])} 个摘要段落。"
            "如果摘要段落足够你回答用户，直接基于这些信息回答即可。"
            "如果需要更详细的内容，可以使用 db_search_content 搜索具体消息。"
        ),
    })


async def _handle_list_sessions(args: dict) -> dict:
    """列出所有会话"""
    limit = min(args.get("limit", 20), 100)
    offset = args.get("offset", 0)
    search = args.get("search", "")

    store = get_session_store()
    sessions = store.list_sessions(limit=limit * 2, offset=offset)  # 多取一些用于筛选

    results = []
    for session in sessions:
        session_id = session["session_id"]
        summary = store.get_content_summary(session_id)

        entry = {
            "session_id": session_id,
            "custom_title": session.get("custom_title"),
            "first_prompt": session.get("first_prompt", "")[:200],
            "message_count": summary["message_count"],
            "extracted_count": summary["extracted_count"],
            "summary_blocks": len(summary["summaries"]),
            "created_at": session.get("created_at"),
            "last_modified": session.get("last_modified"),
        }

        # 如果有搜索关键词，检查是否匹配
        if search:
            search_lower = search.lower()
            matched = False
            for s in summary["summaries"]:
                content = s.get("content", "").lower()
                kw = " ".join(s.get("keywords", []))
                if search_lower in content or search_lower in kw:
                    matched = True
                    break
            if not matched and search_lower not in session.get("first_prompt", "").lower():
                continue

        results.append(entry)
        if len(results) >= limit:
            break

    return _text_response({
        "success": True,
        "sessions": results,
        "count": len(results),
        "limit": limit,
        "offset": offset,
        "hint": (
            f"共返回 {len(results)} 个会话。"
            "你可以通过 db_get_session(session_id='...') 查看某个会话的详细摘要。"
        ),
    })


async def _handle_search_content(args: dict) -> dict:
    """在所有会话的消息中搜索关键词"""
    query = args.get("query", "")
    limit = min(args.get("limit", 10), 50)

    if not query:
        return _text_response({
            "success": False,
            "error": "缺少 query 参数",
        })

    store = get_session_store()
    sessions = store.list_sessions(limit=50)

    results = []
    for session in sessions:
        session_id = session["session_id"]
        # 搜索消息内容
        messages = store.get_messages(session_id, limit=500)

        for msg in messages:
            content = msg.get("content", "")
            if query.lower() in content.lower():
                results.append({
                    "session_id": session_id,
                    "message_type": msg.get("type"),
                    "role": msg.get("role"),
                    "content_preview": content[:300],
                    "turn_index": msg.get("turn_index"),
                    "created_at": msg.get("created_at"),
                })
                if len(results) >= limit:
                    break

        if len(results) >= limit:
            break

    return _text_response({
        "success": True,
        "results": results,
        "count": len(results),
        "query": query,
        "hint": (
            f"找到 {len(results)} 条匹配消息。"
            "如果结果合适，直接基于这些消息回答用户。"
            "如果需要查看某个会话的更多上下文，使用 db_get_session(session_id='...')。"
        ),
    })


async def _handle_extract_summary(args: dict) -> dict:
    """提取会话摘要

    准备格式化后的消息数据，供 AI 在推理中阅读并整合摘要。
    """
    session_id = args.get("session_id", "")
    if not session_id:
        return _text_response({
            "success": False,
            "error": "缺少 session_id 参数",
        })

    result = check_and_extract_sync(session_id)

    if not result["need_extraction"]:
        store = get_session_store()
        summary = store.get_content_summary(session_id)
        return _text_response({
            "success": True,
            "need_extraction": False,
            "message_count": result["message_count"],
            "extracted_count": result["extracted_count"],
            "existing_summaries": summary["summaries"],
            "hint": (
                f"会话 {session_id[:8]}... 已全部提取完毕，无需额外操作。"
                f"消息 {result['extracted_count']} 条，摘要段落 {len(summary['summaries'])} 个。"
            ),
        })

    # 返回第一个待提取段落的消息数据
    block = result["pending_blocks"][0]

    return _text_response({
        "success": True,
        "need_extraction": True,
        "session_id": session_id,
        "block_index": block["block_index"],
        "message_count": block["messages_count"],
        "message_range": [block["start"], block["end"]],
        "formatted_messages": block["formatted"],
        "hint": (
            f"这是会话 {session_id[:8]}... 的第 {block['block_index'] + 1} 个段落 "
            f"（消息 {block['start']}~{block['end']}，共 {block['messages_count']} 条）。\n"
            "请在推理中阅读上述消息内容，归纳总结为一个段落（200-500字），"
            "然后用 db_save_summary 保存摘要。\n"
            f"当前段落的关键词建议（供参考）：{extract_keywords(block['formatted'])[:8]}"
        ),
    })


async def _handle_save_summary(args: dict) -> dict:
    """保存 AI 整合后的摘要"""
    session_id = args.get("session_id", "")
    block_index = args.get("block_index", 0)
    content_summary = args.get("content_summary", "")
    keywords = args.get("keywords", [])

    if not session_id or not content_summary:
        return _text_response({
            "success": False,
            "error": "缺少必需参数: session_id, content_summary",
        })

    if isinstance(keywords, str):
        try:
            keywords = json.loads(keywords)
        except json.JSONDecodeError:
            keywords = extract_keywords(content_summary)

    success = save_summary_block(
        session_id=session_id,
        block_index=block_index,
        content_summary=content_summary,
        keywords=keywords,
    )

    if success:
        store = get_session_store()
        summary = store.get_content_summary(session_id)
        remaining = summary["message_count"] - summary["extracted_count"]

        hint = (
            f"段落 {block_index + 1} 摘要已保存。"
            f"当前已提取: {summary['extracted_count']}/{summary['message_count']} 条消息 "
            f"（{len(summary['summaries'])} 个段落）。"
        )
        if remaining > 0:
            hint += (
                f"还有约 {(remaining + 19) // 20} 个段落未提取。"
                f"请继续调用 db_extract_summary 处理后续段落。"
            )

        return _text_response({
            "success": True,
            "session_id": session_id,
            "block_index": block_index,
            "extracted_count": summary["extracted_count"],
            "message_count": summary["message_count"],
            "hint": hint,
        })
    else:
        return _text_response({
            "success": False,
            "error": "保存摘要失败",
        })


def _text_response(data: dict) -> dict:
    """创建文本响应（MCP 格式）"""
    return {
        "content": [{
            "type": "text",
            "text": json.dumps(data, ensure_ascii=False),
        }],
    }