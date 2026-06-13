"""
输出解析模块

从 agent.py 提取，负责解析 LLM 输出中的 content 和 panel_html。
支持三种格式：【Panel】、Markdown 分隔、JSON。
"""

import json
import re
from typing import Tuple, Optional, Dict, Any
from loguru import logger


def parse_output(text: str) -> Tuple[str, Optional[Dict[str, Any]]]:
    """解析 LLM 输出，提取 content 和 panel_html

    支持三种格式：
    1. 【Panel】格式（Skill 定义格式）：
       【Panel】
       content: ...
       html: ...
       【/Panel】

    2. Markdown 分隔格式：
       ## content（语音播报文本）
       ...
       ---
       ## html（前端展示内容）
       ```html
       ...
       ```
       ---

    3. JSON 格式：
       {"content": "...", "panel_html": {...}}
    """
    if not text:
        return "", None

    text = text.strip()

    # ⭐ 优先尝试【Panel】格式（Skill 定义格式）
    bracket_panel_match = re.search(r'【Panel】(.*?)【/Panel】', text, re.DOTALL)
    if bracket_panel_match:
        content, panel_html = _parse_bracket_panel_format(bracket_panel_match.group(1))
        if content or panel_html:
            logger.info(f"[OutputParser] 解析【Panel】格式成功: content_len={len(content)}, html_len={len(panel_html.get('html', '')) if panel_html else 0}")
            return content, panel_html

    # ⭐ 尝试 Markdown 分隔格式
    if "---" in text and ("## content" in text.lower() or "## html" in text.lower()):
        content, panel_html = _parse_panel_format(text)
        if content or panel_html:
            return content, panel_html

    # 去除 ```json 包裹
    if text.startswith("```json"):
        text = text[7:]
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()

    # 尝试解析 JSON
    if text.startswith("{"):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                content = parsed.get("content", text)
                panel_html = parsed.get("panel_html")
                if isinstance(panel_html, str):
                    try:
                        panel_html = json.loads(panel_html)
                    except json.JSONDecodeError:
                        pass
                return content, panel_html
        except json.JSONDecodeError:
            pass

    return text, None


def _parse_panel_format(text: str) -> Tuple[str, Optional[Dict[str, Any]]]:
    """解析 Panel 格式输出（Markdown 分隔格式）"""
    content = ""
    panel_html = None

    # 提取 content 部分
    content_patterns = [
        r'##\s*content[^:]*:\s*\n(.*?)(?=\n---|\n##\s*html|\Z)',
        r'##\s*content\s*\n(.*?)(?=\n---|\n##\s*html|\Z)',
    ]
    for pattern in content_patterns:
        content_match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
        if content_match:
            content = content_match.group(1).strip()
            break

    # 提取 html 部分
    html_match = re.search(
        r'```html\s*\n(.*?)\n```',
        text, re.DOTALL
    )
    if html_match:
        html_content = html_match.group(1).strip()
        panel_html = {"html": html_content}
        logger.info(f"[OutputParser] 解析 Panel 格式成功: content_len={len(content)}, html_len={len(html_content)}")

    return content, panel_html


def _parse_bracket_panel_format(text: str) -> Tuple[str, Optional[Dict[str, Any]]]:
    """解析【Panel】格式输出"""
    content = ""
    panel_html = None

    # 提取 content: 后的内容
    content_match = re.search(
        r'content:\s*(.*?)(?=\nhtml:)',
        text, re.DOTALL
    )
    if content_match:
        content = content_match.group(1).strip()

    # 提取 html: 后的内容
    html_match = re.search(
        r'html:\s*\n(.*)',
        text, re.DOTALL
    )
    if html_match:
        html_content = html_match.group(1).strip()
        panel_html = {
            "html": html_content,
            "duration": 0,
        }

    return content, panel_html
