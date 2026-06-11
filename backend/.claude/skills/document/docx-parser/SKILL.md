---
id: document-docx-parser
name: "DOCX Parser"
en_name: "DOCX Parser"
emoji: 📝
description: "Word 文档解析：段落提取、样式分析、表格处理、图片提取、文档比较"
category: document
tags: ["document", "docx", "word", "parsing"]
---

## 功能概述

解析 Microsoft Word (.docx) 文件，提取结构化文档内容，包括文本、样式、表格、图片和文档属性。

## 支持的操作

| 操作 | 说明 | 依赖库 |
|------|------|--------|
| 段落提取 | 按顺序提取所有段落及其样式 | python-docx |
| 样式分析 | 提取字体、字号、颜色、粗斜体等格式信息 | python-docx |
| 表格处理 | 提取 Word 中的表格（含合并单元格） | python-docx |
| 图片提取 | 从文档中提取嵌入图片 | python-docx |
| 标题结构 | 提取文档的大纲/目录结构（Heading 1-9） | python-docx |
| 列表解析 | 提取有序/无序列表项 | python-docx |
| 超链接 | 提取文档中的所有超链接（含锚点） | python-docx |
| 文档属性 | 读取作者、创建时间、修改时间等元数据 | python-docx |
| 页眉页脚 | 读取页眉页脚内容 | python-docx |
| 注释/批注 | 提取文档中的批注（评论） | python-docx |

## 推荐 Python 库

```python
# python-docx - 唯一成熟的 python-docx 库
#    pip install python-docx
from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH

# 注意：python-docx 不支持 .doc（旧格式）
# 需要先使用 LibreOffice 或 win32com 转换
```

## 使用方式

### 基础文本提取

```python
from docx import Document

def extract_docx_text(docx_path: str) -> dict:
    """提取 Word 文档的完整结构"""
    doc = Document(docx_path)
    result = {
        "properties": _get_doc_properties(doc),
        "headings": [],
        "paragraphs": [],
        "tables": [],
        "lists": [],
        "hyperlinks": []
    }
    
    for para in doc.paragraphs:
        if para.style.name.startswith("Heading"):
            result["headings"].append({
                "level": para.style.name.replace("Heading ", ""),
                "text": para.text,
                "style": _get_paragraph_style(para)
            })
        else:
            result["paragraphs"].append({
                "text": para.text,
                "style": para.style.name,
                "format": _get_paragraph_style(para)
            })
        
        # 检查超链接
        for run in para.runs:
            if run.hyperlink:
                result["hyperlinks"].append({
                    "text": run.text,
                    "url": run.hyperlink.target or run.hyperlink.ref
                })
    
    # 提取表格
    for table in doc.tables:
        result["tables"].append(_extract_table(table))
    
    return result

def _get_doc_properties(doc: Document) -> dict:
    props = doc.core_properties
    return {
        "title": props.title,
        "author": props.author,
        "created": str(props.created) if props.created else None,
        "modified": str(props.modified) if props.modified else None,
        "category": props.category,
        "keywords": props.keywords,
        "comments": props.comments,
    }

def _get_paragraph_style(para) -> dict:
    """获取段落格式细节"""
    style = {
        "alignment": str(para.alignment) if para.alignment else None,
        "space_before": para.paragraph_format.space_before.pt if para.paragraph_format.space_before else 0,
        "space_after": para.paragraph_format.space_after.pt if para.paragraph_format.space_after else 0,
        "runs": []
    }
    for run in para.runs:
        font = run.font
        style["runs"].append({
            "text": run.text[:100],  # 截断避免过长
            "bold": font.bold,
            "italic": font.italic,
            "size": str(font.size) if font.size else None,
            "color": str(font.color.rgb) if font.color and font.color.rgb else None,
            "font_name": font.name,
            "underline": font.underline,
        })
    return style
```

### 表格提取

```python
def _extract_table(table) -> dict:
    """提取 Word 表格结构"""
    result = {
        "rows": len(table.rows),
        "columns": len(table.columns),
        "data": []
    }
    for row in table.rows:
        row_data = []
        for cell in row.cells:
            row_data.append(cell.text.strip())
        result["data"].append(row_data)
    return result
```

### 图片提取

```python
from docx.opc.constants import RELATIONSHIP_TYPE as RT
import os

def extract_docx_images(docx_path: str, output_dir: str) -> list:
    """从 Word 文档中提取所有图片"""
    doc = Document(docx_path)
    images = []
    
    for rel in doc.part.rels.values():
        if "image" in rel.reltype:
            image = rel.target_part
            ext = os.path.splitext(image.partname)[1]
            filename = f"image_{len(images)}{ext}"
            filepath = os.path.join(output_dir, filename)
            
            with open(filepath, "wb") as f:
                f.write(image.blob)
            
            images.append({
                "filename": filename,
                "format": ext.lstrip("."),
                "size": len(image.blob),
                "path": filepath
            })
    
    return images
```

### 转换为纯文本 / Markdown

```python
def docx_to_markdown(docx_path: str) -> str:
    """将 Word 文档转换为 Markdown 格式"""
    doc = Document(docx_path)
    md_lines = []
    
    for para in doc.paragraphs:
        if not para.text.strip():
            md_lines.append("")
            continue
            
        if para.style.name.startswith("Heading"):
            level = int(para.style.name.replace("Heading ", ""))
            md_lines.append(f"{'#' * level} {para.text}")
        elif para.style.name == "List Bullet":
            md_lines.append(f"- {para.text}")
        elif para.style.name == "List Number":
            md_lines.append(f"1. {para.text}")
        else:
            # 处理粗体、斜体等行内格式
            text = para.text
            for run in para.runs:
                if run.font.bold:
                    text = text.replace(run.text, f"**{run.text}**")
                if run.font.italic:
                    text = text.replace(run.text, f"*{run.text}*")
            md_lines.append(text)
    
    return "\n\n".join(md_lines)
```

## 示例场景

### 场景 1：简历解析

```python
# 从 Word 简历中提取结构化信息
doc = Document("resume.docx")
sections = {"个人概况": "", "工作经历": "", "教育背景": "", "技能": ""}
current_section = "个人概况"

for para in doc.paragraphs:
    if para.style.name.startswith("Heading"):
        current_section = para.text
        if current_section not in sections:
            sections[current_section] = ""
    else:
        sections[current_section] += para.text + "\n"
```

### 场景 2：报告批量处理

```python
# 批量处理多个 Word 报告，提取表格数据
import pandas as pd
from pathlib import Path

all_tables = []
for docx_path in Path("reports/").glob("*.docx"):
    doc = Document(docx_path)
    for i, table in enumerate(doc.tables):
        data = [[cell.text for cell in row.cells] for row in table.rows]
        df = pd.DataFrame(data[1:], columns=data[0])
        all_tables.append({"source": docx_path.name, "table": i, "data": df})
```

### 场景 3：法律文书分析

```python
# 提取合同中的条款和定义
doc = Document("contract.docx")
clauses = []
current_clause = ""

for para in doc.paragraphs:
    if para.style.name.startswith("Heading"):
        if current_clause:
            clauses.append(current_clause)
        current_clause = f"## {para.text}\n\n"
    else:
        current_clause += para.text + "\n"

if current_clause:
    clauses.append(current_clause)
```

## 常见问题

| 问题 | 解决方案 |
|------|---------|
| 无法读取 .doc 格式 | 使用 LibreOffice 或 win32com 转换为 .docx |
| 表格合并单元格 | python-docx 返回空字符串给被合并的单元格 |
| 中文编码 | python-docx 默认使用 Unicode，通常无需特殊处理 |
| 图片无法提取 | 检查 rels 中是否有 target_part 属性 |
| 批注丢失 | python-docx 对 comments 支持有限，可考虑 lxml 直接操作 XML |