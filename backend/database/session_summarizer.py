"""
会话内容摘要提取器

提供增量式会话内容提取功能。每次提取 20 条消息作为一个段落，
已提取的段落固定不变，后续有新消息时提取新的段落或更新最后一个未满段落。

设计：
- 每 20 条消息为一个段落（block）
- 已满 20 条的段落固定不变
- 最后不满 20 条的段落持续更新
- 同时更新 context_memory 表的关键词索引（加速检索）

触发方式：
1. 系统启动时后台扫描所有会话
2. 会话切换时触发
3. 对话结束时触发
"""

import json
import time
from typing import Optional
from loguru import logger

from backend.database.session_store import get_session_store

# 每块消息条数
BLOCK_SIZE = 20


def get_need_extraction_blocks(session_id: str) -> list:
    """获取需要提取的段落范围

    分析 message_count 和 extracted_count 的差值，
    返回需要提取的 (block_index, start_idx, end_idx) 列表。

    Args:
        session_id: 会话 ID

    Returns:
        需要提取的段落列表 [(block_index, start_idx, end_idx), ...]
    """
    store = get_session_store()
    summary = store.get_content_summary(session_id)
    message_count = summary["message_count"]
    extracted_count = summary["extracted_count"]

    if message_count <= extracted_count:
        return []

    # 计算完整的段落数
    total_blocks = (message_count + BLOCK_SIZE - 1) // BLOCK_SIZE  # 向上取整
    extracted_blocks = extracted_count // BLOCK_SIZE

    blocks = []
    for i in range(extracted_blocks, total_blocks):
        start = i * BLOCK_SIZE
        end = min(start + BLOCK_SIZE - 1, message_count - 1)
        blocks.append((i, start, end))

    return blocks


def format_messages_for_summary(messages: list) -> str:
    """将消息列表格式化为 LLM 可读的文本

    Args:
        messages: 消息列表，每项包含 role, content, type

    Returns:
        格式化后的文本
    """
    lines = []
    for msg in messages:
        role = msg.get("role", "unknown")
        content = msg.get("content", "")
        # 只保留 user 和 assistant 的消息
        if role in ("user", "assistant"):
            label = "用户" if role == "user" else "AI"
            # 截取前 500 字符
            text = content[:500] if content else "(空)"
            lines.append(f"{label}: {text}")
    return "\n".join(lines)


def summarize_block(messages: list, block_index: int) -> str:
    """用 LLM 提取一个段落的摘要

    注意：这是一个同步函数。实际调用是在 MCP 工具中完成的，
    由 AI 在自己的推理过程中调用。这里返回格式化的消息文本，
    让 AI 在工具调用中自行整合。

    Args:
        messages: 消息列表
        block_index: 段落索引

    Returns:
        格式化的消息文本（供 AI 阅读并提取摘要）
    """
    formatted = format_messages_for_summary(messages)
    return (
        f"【会话段落 {block_index + 1}】（消息索引 {block_index * BLOCK_SIZE}~{min((block_index + 1) * BLOCK_SIZE - 1, 9999)}）\n"
        f"{formatted}"
    )


def check_and_extract_sync(session_id: str) -> dict:
    """检查并提取会话摘要（供后台任务使用）

    这是一个同步版本，不会调用 LLM。
    它返回需要由 AI 处理的数据结构，供后续 AI 调用时处理。

    Args:
        session_id: 会话 ID

    Returns:
        提取结果字典
    """
    store = get_session_store()
    summary = store.get_content_summary(session_id)
    summaries = summary["summaries"]
    message_count = summary["message_count"]
    extracted_count = summary["extracted_count"]

    if message_count <= extracted_count:
        logger.debug(
            f"[SessionSummarizer] 无需提取: {session_id[:8]}..., "
            f"msg={message_count}, extracted={extracted_count}"
        )
        return {
            "session_id": session_id,
            "need_extraction": False,
            "message_count": message_count,
            "extracted_count": extracted_count,
            "pending_blocks": [],
        }

    # 获取需要提取的段落
    blocks = get_need_extraction_blocks(session_id)
    pending = []

    for block_index, start, end in blocks:
        messages = store.get_session_messages_range(session_id, start, end)
        if messages:
            formatted = summarize_block(messages, block_index)
            pending.append({
                "block_index": block_index,
                "start": start,
                "end": end,
                "messages_count": len(messages),
                "formatted": formatted,
            })

    logger.info(
        f"[SessionSummarizer] 待提取段落: session={session_id[:8]}..., "
        f"pending={len(pending)}个段落"
    )

    return {
        "session_id": session_id,
        "need_extraction": len(pending) > 0,
        "message_count": message_count,
        "extracted_count": extracted_count,
        "pending_blocks": pending,
    }


def save_summary_block(
    session_id: str,
    block_index: int,
    content_summary: str,
    keywords: list[str],
) -> bool:
    """保存一个段落的摘要

    同时更新：
    1. sessions.content_summary - 完整摘要（JSON 数组）
    2. context_memory - 关键词索引（加速检索）

    Args:
        session_id: 会话 ID
        block_index: 段落索引（0-based）
        content_summary: 摘要文本
        keywords: 关键词列表

    Returns:
        是否成功
    """
    store = get_session_store()

    # 1. 读取现有的 content_summary
    existing = store.get_content_summary(session_id)
    summaries = existing["summaries"]

    # 2. 添加或更新段落
    block_data = {
        "range": [
            block_index * BLOCK_SIZE,
            min((block_index + 1) * BLOCK_SIZE - 1, existing["message_count"] - 1),
        ],
        "content": content_summary,
        "keywords": keywords,
        "extracted_at": time.time(),
    }

    # 替换同索引的段落或追加
    if block_index < len(summaries):
        summaries[block_index] = block_data
    else:
        summaries.append(block_data)

    # 3. 计算新的 extracted_count
    new_extracted = (block_index + 1) * BLOCK_SIZE
    if new_extracted > existing["message_count"]:
        new_extracted = existing["message_count"]

    # 4. 更新 sessions 表
    store.update_content_summary(session_id, summaries, new_extracted)

    # 5. 更新 context_memory 表（关键词索引，加速检索）
    _update_context_memory(
        session_id=session_id,
        summaries=summaries,
        max_keywords=15,
    )

    logger.info(
        f"[SessionSummarizer] ✅ 摘要已保存: session={session_id[:8]}..., "
        f"block={block_index}, keywords={keywords[:5]}..."
    )

    return True


def _update_context_memory(
    session_id: str,
    summaries: list,
    max_keywords: int = 15,
) -> bool:
    """更新 context_memory 表中的关键词索引

    从最新的摘要段落中提取关键词，合并去重后保存。

    Args:
        session_id: 会话 ID
        summaries: 摘要段落列表
        max_keywords: 最大关键词数量

    Returns:
        是否成功
    """
    try:
        from backend.tools.context_memory import extract_keywords, save_memory_index

        # 收集所有摘要的内容
        all_keywords = []
        for s in summaries:
            kw = s.get("keywords", [])
            if isinstance(kw, list):
                all_keywords.extend(kw)
            elif isinstance(kw, str):
                all_keywords.append(kw)

        # 去重并限制数量
        unique_keywords = list(dict.fromkeys(all_keywords))[:max_keywords]

        # 构建摘要文本
        summary_text = "; ".join(
            f"[{s.get('range', [0, 0])[0]}-{s.get('range', [0, 0])[1]}] {s.get('content', '')[:200]}"
            for s in summaries[-3:]  # 只取最近 3 个段落
        )

        # 保存到 context_memory
        save_memory_index(
            session_id=session_id,
            summary=summary_text or "（内容摘要已提取）",
            message_count=len(summaries),
            tool_names=["session_extract_summary"],
        )

        return True
    except Exception as e:
        logger.warning(f"[SessionSummarizer] context_memory 更新失败: {e}")
        return False


def scan_all_sessions() -> list:
    """扫描所有会话，返回需要提取的会话列表

    供系统启动时调用。

    Returns:
        需要提取摘要的会话信息列表
    """
    store = get_session_store()
    need_extract = store.get_need_extraction_sessions(BLOCK_SIZE)

    results = []
    for session_id, message_count, extracted_count in need_extract:
        result = check_and_extract_sync(session_id)
        if result["need_extraction"]:
            results.append(result)
            logger.info(
                f"[SessionSummarizer] 🔍 会话需要提取: "
                f"{session_id[:8]}..., msg={message_count}, "
                f"extracted={extracted_count}, pending={len(result['pending_blocks'])}个段落"
            )
        else:
            logger.debug(
                f"[SessionSummarizer] 会话已提取完成: {session_id[:8]}..."
            )

    logger.info(
        f"[SessionSummarizer] 扫描完成: 共 {len(need_extract)} 个待检查会话, "
        f"{len(results)} 个需要提取"
    )

    return results