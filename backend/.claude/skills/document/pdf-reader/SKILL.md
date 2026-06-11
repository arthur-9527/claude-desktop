---
id: document-pdf-reader
name: "PDF Reader"
en_name: "PDF Reader"
emoji: 📄
description: "PDF 文档读取与解析：文本提取、表格识别、元数据读取、图片提取、OCR 支持"
category: document
tags: ["document", "pdf", "parsing", "ocr"]
---

## 功能概述

从 PDF 文件中提取结构化内容，支持文本、表格、图片和元数据的全面解析。

## 支持的操作

| 操作 | 说明 | 依赖库 |
|------|------|--------|
| 文本提取 | 按页提取纯文本，保留段落顺序 | PyMuPDF / pdfplumber |
| 表格识别 | 检测并提取 PDF 中的表格（含边框表格和无边框表格） | pdfplumber / camelot |
| 元数据读取 | 提取 PDF 元数据（作者、标题、创建日期等） | PyMuPDF |
| 图片提取 | 从 PDF 中提取嵌入图片 | PyMuPDF |
| OCR 识别 | 对扫描件/图片型 PDF 进行文字识别 | pytesseract + pdf2image |
| 页面信息 | 获取页数、页面尺寸、旋转角度等 | PyMuPDF |
| 书签/目录 | 提取 PDF 书签结构（目录大纲） | PyMuPDF |
| 文本搜索 | 在 PDF 内容中搜索关键词并返回上下文 | pdfplumber |

## 推荐 Python 库

```python
# 1. PyMuPDF (fitz) - 综合能力最强
#    pip install pymupdf
import fitz
doc = fitz.open("document.pdf")
for page_num in range(len(doc)):
    page = doc[page_num]
    text = page.get_text()
    images = page.get_images()
    links = page.get_links()

# 2. pdfplumber - 表格提取最佳
#    pip install pdfplumber
import pdfplumber
with pdfplumber.open("document.pdf") as pdf:
    for page in pdf.pages:
        text = page.extract_text()
        tables = page.extract_tables()
        for table in tables:
            # 处理表格数据
            pass

# 3. pdfminer.six - 精细布局分析
#    pip install pdfminer.six
#    适合需要保留原始格式的场景

# 4. camelot - 专业表格提取
#    pip install camelot-py[cv]
#    支持 Lattice（有边框）和 Stream（无边框）模式
```

## 使用方式

### 快速文本提取

```python
from pathlib import Path
import fitz

def extract_pdf_text(pdf_path: str) -> dict:
    """提取 PDF 所有文本内容"""
    doc = fitz.open(pdf_path)
    result = {
        "pages": len(doc),
        "metadata": doc.metadata,
        "toc": doc.get_toc(),
        "text_by_page": {}
    }
    for i, page in enumerate(doc):
        result["text_by_page"][i + 1] = page.get_text()
    doc.close()
    return result
```

### 表格提取

```python
import pdfplumber
import pandas as pd

def extract_tables(pdf_path: str) -> list:
    """提取 PDF 中的表格"""
    tables = []
    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages):
            page_tables = page.extract_tables()
            for table in page_tables:
                df = pd.DataFrame(table[1:], columns=table[0])
                tables.append({
                    "page": page_num + 1,
                    "data": df.to_dict(orient="records"),
                    "columns": table[0],
                    "rows": len(table) - 1
                })
    return tables
```

### OCR 扫描件

```python
# pip install pytesseract pdf2image Pillow
from pdf2image import convert_from_path
import pytesseract

def ocr_pdf(pdf_path: str, lang: str = "chi_sim+eng") -> list:
    """对扫描版 PDF 进行 OCR 识别"""
    images = convert_from_path(pdf_path, dpi=300)
    results = []
    for i, img in enumerate(images):
        text = pytesseract.image_to_string(img, lang=lang)
        results.append({"page": i + 1, "text": text})
    return results
```

## 示例场景

### 场景 1：发票批量处理

```python
# 从一批 PDF 发票中提取关键字段
pdf_paths = list(Path("invoices/").glob("*.pdf"))
for pdf_path in pdf_paths:
    doc = fitz.open(pdf_path)
    text = ""
    for page in doc:
        text += page.get_text()
    # 使用正则或 LLM 提取发票号、金额、日期
    doc.close()
```

### 场景 2：学术论文分析

```python
# 提取论文的标题、摘要、章节和参考文献
pdf_path = "paper.pdf"
doc = fitz.open(pdf_path)
metadata = doc.metadata  # 标题、作者
toc = doc.get_toc()      # 目录结构
full_text = ""
for page in doc:
    full_text += page.get_text()
doc.close()
# 可使用 LLM 进一步结构化提取
```

### 场景 3：合同审查

```python
# 对合同 PDF 进行关键词搜索和条款提取
with pdfplumber.open("contract.pdf") as pdf:
    for page in pdf.pages:
        text = page.extract_text()
        if "违约金" in text or "liability" in text.lower():
            print(f"关键条款在第 {page.page_number} 页")
            print(text[:500])
```

## 常见问题

| 问题 | 解决方案 |
|------|---------|
| 中文乱码 | 确保安装了中文字体，使用 `get_text("text")` 而非 `get_text("raw")` |
| 表格识别不准 | 尝试 camelot 的 Lattice 和 Stream 两种模式 |
| 大文件处理慢 | 按页读取，使用 `with` 语句确保资源释放 |
| 扫描件无法提取 | 使用 OCR 流程（pdf2image + pytesseract） |