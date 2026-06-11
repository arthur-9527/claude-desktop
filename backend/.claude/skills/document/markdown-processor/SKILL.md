---
id: document-markdown-processor
name: "Markdown Processor"
en_name: "Markdown Processor"
emoji: 📑
description: "Markdown 文档处理：格式转换、TOC 生成、代码块处理、表格增强、多格式导出"
category: document
tags: ["document", "markdown", "conversion", "writing"]
---

## 功能概述

高效处理 Markdown 文档，支持格式转换、语法分析、内容提取、代码高亮和批量化处理。

## 支持的操作

| 操作 | 说明 | 依赖库 |
|------|------|--------|
| HTML 转换 | Markdown → HTML 渲染 | markdown-it-py / mistune |
| TOC 生成 | 自动生成文档目录（Table of Contents） | markdown-it-py |
| 代码高亮 | 代码块语法高亮渲染 | pygments |
| 元数据解析 | 提取 YAML frontmatter 元数据 | PyYAML |
| 格式转换 | Markdown ↔ HTML / PDF / DOCX | markdown + weasyprint / pandoc |
| 内容提取 | 提取标题、链接、图片、代码块 | markdown-it-py / mistune |
| 表格增强 | 格式化、对齐、数据提取 | pandas / tabulate |
| 拼写检查 | 中文/英文拼写和语法检查 | language_tool_python |
| 批处理 | 批量处理多个 MD 文件 | pathlib + 上述工具 |
| 数学公式 | 渲染 LaTex 数学公式 | markdown-it-py + mdit-py-plugins |

## 推荐 Python 库

```python
# 1. markdown-it-py - 现代 markdown 解析器（支持插件）
#    pip install markdown-it-py mdit-py-plugins pygments
from markdown_it import MarkdownIt
from mdit_py_plugins.front_matter import front_matter_plugin
from mdit_py_plugins.toc import toc_plugin
from mdit_py_plugins.tasklists import tasklists_plugin

# 2. mistune - 轻量级 markdown 解析器
#    pip install mistune
import mistune

# 3. pandoc - 万能文档转换（需单独安装 pandoc）
#    pip install pypandoc
import pypandoc

# 4. tabulate - 表格格式化
#    pip install tabulate
from tabulate import tabulate
```

## 使用方式

### Markdown 元数据解析

```python
import yaml
import re

def parse_markdown_frontmatter(content: str) -> dict:
    """解析 Markdown 文件的 YAML frontmatter"""
    if not content.startswith("---"):
        return {}, content
    
    end_idx = content.find("---", 3)
    if end_idx == -1:
        return {}, content
    
    fm_text = content[3:end_idx].strip()
    body = content[end_idx + 3:].strip()
    
    try:
        frontmatter = yaml.safe_load(fm_text) or {}
    except yaml.YAMLError:
        return {}, content
    
    return frontmatter, body
```

### 内容提取

```python
from markdown_it import MarkdownIt
import re

def extract_markdown_structure(content: str) -> dict:
    """提取 Markdown 文档的结构化信息"""
    md = MarkdownIt()
    tokens = md.parse(content)
    
    result = {
        "headings": [],
        "links": [],
        "images": [],
        "code_blocks": [],
        "lists": [],
        "tables": [],
    }
    
    for i, token in enumerate(tokens):
        if token.type == "heading_open":
            # 标题
            next_token = tokens[i + 1] if i + 1 < len(tokens) else None
            if next_token and next_token.type == "inline":
                result["headings"].append({
                    "level": token.tag.replace("h", ""),
                    "text": next_token.content,
                    "anchor": _slugify(next_token.content),
                })
        
        elif token.type == "inline":
            # 链接
            for child in token.children or []:
                if child.type == "link_open":
                    href = child.attrs.get("href", "") if child.attrs else ""
                    result["links"].append({
                        "url": href,
                        "text": _get_link_text(token.children, child),
                    })
                elif child.type == "image":
                    src = child.attrs.get("src", "") if child.attrs else ""
                    alt = child.content
                    result["images"].append({"src": src, "alt": alt})
        
        elif token.type == "fence":
            # 代码块
            result["code_blocks"].append({
                "language": token.info,
                "content": token.content,
                "lines": len(token.content.split("\n")),
            })
    
    return result

def _slugify(text: str) -> str:
    """将标题文本转换为锚点 ID"""
    slug = text.lower()
    slug = re.sub(r'[^a-z0-9\u4e00-\u9fff]+', '-', slug)
    return slug.strip('-')

def _get_link_text(tokens, link_open_token) -> str:
    """获取链接的显示文本"""
    found_link = False
    text_parts = []
    for t in tokens:
        if t is link_open_token:
            found_link = True
            continue
        if found_link:
            if t.type == "link_close":
                break
            text_parts.append(t.content)
    return "".join(text_parts)
```

### HTML 渲染（含代码高亮和 TOC）

```python
from markdown_it import MarkdownIt
from mdit_py_plugins.front_matter import front_matter_plugin
from mdit_py_plugins.toc import toc_plugin
from mdit_py_plugins.tasklists import tasklists_plugin
from pygments import highlight
from pygments.lexers import get_lexer_by_name
from pygments.formatters import HtmlFormatter

def render_markdown_to_html(markdown_content: str, full_page: bool = False) -> str:
    """将 Markdown 渲染为 HTML，支持代码高亮"""
    md = (
        MarkdownIt("commonmark", {"breaks": True, "html": True})
        .use(front_matter_plugin)
        .use(toc_plugin)
        .use(tasklists_plugin)
        .enable("table")
    )
    
    # 自定义代码块渲染（带高亮）
    def highlight_code(html_code: str) -> str:
        # 使用 markdown-it 默认渲染，然后通过 CSS 高亮
        return html_code
    
    html = md.render(markdown_content)
    
    if full_page:
        formatter = HtmlFormatter(style="monokai", linenos=True)
        css = formatter.get_style_defs(".highlight")
        
        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<style>
body {{ max-width: 800px; margin: 0 auto; padding: 20px; font-family: -apple-system, sans-serif; line-height: 1.6; }}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border: 1px solid #ddd; padding: 8px; }}
{css}
</style>
</head>
<body>
{html}
</body>
</html>"""
    
    return html
```

### 格式转换

```python
# 方法 1：使用 pandoc（最强大）
import pypandoc

def convert_via_pandoc(input_path: str, to_format: str, output_path: str = None):
    """使用 pandoc 进行格式转换
    
    Args:
        input_path: 输入文件路径
        to_format: 目标格式（如 'pdf', 'docx', 'html', 'latex', 'rst'）
        output_path: 输出路径（可选）
    """
    output_path = output_path or input_path.rsplit(".", 1)[0] + f".{to_format}"
    pypandoc.convert_file(input_path, to_format, outputfile=output_path)
    return output_path


# 方法 2：Markdown → 结构化文本（无外部依赖）
def markdown_to_plain_text(markdown_content: str) -> str:
    """将 Markdown 转换为纯文本（移除格式标记）"""
    import re
    
    text = markdown_content
    
    # 移除 frontmatter
    text = re.sub(r'^---[\s\S]*?---\n*', '', text)
    
    # 移除代码块标记
    text = re.sub(r'```[\s\S]*?```', '', text)
    
    # 移除行内代码标记
    text = re.sub(r'`([^`]+)`', r'\1', text)
    
    # 移除图片标记
    text = re.sub(r'!\[([^\]]*)\]\([^)]+\)', r'\1', text)
    
    # 移除链接标记，保留文本
    text = re.sub(r'\[([^\]]*)\]\([^)]+\)', r'\1', text)
    
    # 移除加粗/斜体标记
    text = re.sub(r'\*\*([^*]+)\*\*', r'\1', text)
    text = re.sub(r'\*([^*]+)\*', r'\1', text)
    
    # 移除标题标记
    text = re.sub(r'^#{1,6}\s+', '', text, flags=re.MULTILINE)
    
    # 移除水平线
    text = re.sub(r'^---+\s*$', '', text, flags=re.MULTILINE)
    
    return text.strip()
```

### 表格处理

```python
import pandas as pd
from tabulate import tabulate
import re

def parse_markdown_table(markdown_content: str) -> list:
    """从 Markdown 中提取并解析表格"""
    table_pattern = r'^\|(.+)\|\s*$\n^\|[-:| ]+\|\s*$\n((?:^\|.+\|\s*$\n?)*)'
    
    tables = []
    for match in re.finditer(table_pattern, markdown_content, re.MULTILINE):
        lines = match.group(0).strip().split('\n')
        if len(lines) < 2:
            continue
        
        # 解析表头
        headers = [h.strip() for h in lines[0].strip('|').split('|')]
        
        # 解析数据行
        data = []
        for line in lines[2:]:
            cells = [c.strip() for c in line.strip('|').split('|')]
            if len(cells) == len(headers):
                data.append(cells)
        
        tables.append({
            "headers": headers,
            "rows": data,
            "row_count": len(data),
            "column_count": len(headers),
        })
    
    return tables

def format_data_as_table(data: list, headers: list = None, fmt: str = "pipe") -> str:
    """将数据格式化为 Markdown 表格
    
    Args:
        data: 数据行列表（每个元素是列表或字典）
        headers: 表头列表（如果 data 是字典列表则自动推断）
        fmt: tabulate 支持的格式（pipe / grid / simple / github 等）
    
    Returns:
        Markdown 表格字符串
    """
    if isinstance(data[0], dict):
        headers = headers or list(data[0].keys())
        table_data = [[row.get(h, "") for h in headers] for row in data]
    else:
        table_data = data
    
    return tabulate(table_data, headers=headers, tablefmt=fmt)
```

### 批处理工具

```python
from pathlib import Path
import json

def batch_process_markdown(
    input_dir: str,
    output_dir: str = None,
    process_func=None
) -> list:
    """批量处理 Markdown 文件
    
    Args:
        input_dir: 输入目录
        output_dir: 输出目录（可选）
        process_func: 处理函数（接收文件内容，返回处理后的内容）
    
    Returns:
        处理结果列表
    """
    input_path = Path(input_dir)
    output_path = Path(output_dir) if output_dir else input_path / "processed"
    output_path.mkdir(parents=True, exist_ok=True)
    
    results = []
    for md_file in input_path.glob("*.md"):
        content = md_file.read_text(encoding="utf-8")
        
        if process_func:
            processed = process_func(content)
        else:
            processed = content
        
        output_file = output_path / md_file.name
        output_file.write_text(processed, encoding="utf-8")
        
        results.append({
            "input": str(md_file),
            "output": str(output_file),
            "size_before": len(content),
            "size_after": len(processed),
        })
    
    return results
```

## 示例场景

### 场景 1：文档网站生成

```python
# 将多个 MD 文件合并生成为 HTML 文档站
def generate_docs(input_dir: str, output_dir: str):
    files = sorted(Path(input_dir).glob("*.md"))
    nav = []
    
    for md_file in files:
        content = md_file.read_text(encoding="utf-8")
        fm, body = parse_markdown_frontmatter(content)
        title = fm.get("title", md_file.stem)
        nav.append({"title": title, "file": md_file.name})
        
        html = render_markdown_to_html(body, full_page=True)
        (Path(output_dir) / md_file.with_suffix(".html").name).write_text(html, encoding="utf-8")
    
    # 写入导航 index
    index_html = "<ul>" + "".join(f'<li><a href="{n["file"].replace(".md", ".html")}">{n["title"]}</a></li>' for n in nav) + "</ul>"
    (Path(output_dir) / "index.html").write_text(index_html, encoding="utf-8")
```

### 场景 2：CHANGELOG 自动化

```python
# 解析 CHANGELOG.md 结构化版本信息
def parse_changelog(changelog_path: str) -> list:
    content = Path(changelog_path).read_text(encoding="utf-8")
    structure = extract_markdown_structure(content)
    
    versions = []
    for h in structure["headings"]:
        if h["level"] == "2":  # ## 表示版本号
            version_text = h["text"]
            # 提取版本号和时间
            match = re.match(r'v?(\d+\.\d+\.\d+)\s*[-–]\s*(\d{4}-\d{2}-\d{2})', version_text)
            if match:
                versions.append({
                    "version": match.group(1),
                    "date": match.group(2),
                })
    
    return versions
```

### 场景 3：技术文档质量检查

```python
def check_markdown_quality(file_path: str) -> dict:
    """检查 Markdown 文档质量"""
    content = Path(file_path).read_text(encoding="utf-8")
    issues = []
    
    lines = content.split("\n")
    for i, line in enumerate(lines):
        # 检查超长行
        if len(line) > 120 and not line.startswith("```"):
            issues.append(f"第 {i+1} 行过长（{len(line)} 字符）")
        
        # 检查中英文混排空格
        if re.search(r'[\u4e00-\u9fff][a-zA-Z]', line) or re.search(r'[a-zA-Z][\u4e00-\u9fff]', line):
            issues.append(f"第 {i+1} 行中英文间缺少空格")
        
        # 检查连续空行
        if i > 0 and line == "" and lines[i-1] == "":
            issues.append(f"第 {i+1} 行有多余空行")
    
    structure = extract_markdown_structure(content)
    
    return {
        "file": file_path,
        "total_lines": len(lines),
        "issues": issues,
        "issue_count": len(issues),
        "headings": structure["headings"],
        "code_blocks": len(structure["code_blocks"]),
        "links": len(structure["links"]),
        "images": len(structure["images"]),
        "quality_score": max(0, 100 - len(issues) * 5),
    }
```

## 常见问题

| 问题 | 解决方案 |
|------|---------|
| 中文分词问题 | 使用 re 正则表达式处理中文，或配合 jieba 分词 |
| 代码块语言检测 | 显式指定 fence info（如 ```python），或使用 pygments 自动检测 |
| 大文件渲染慢 | 分页处理，或使用 mistune 的流式解析 |
| TOC 中文化 | 使用 `slugify` 将中文标题转为拼音或 uuid |
| 特殊字符转义 | 在渲染前预处理，使用 `html.escape()` 转义 HTML 敏感字符 |