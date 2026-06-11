# PDF 处理 Python 库参考

## 核心库对比

| 库 | 优点 | 缺点 | 适用场景 |
|----|------|------|---------|
| **PyMuPDF (fitz)** | 速度快、功能全面、支持多种输出格式 | 文档较少、社区较小 | 通用 PDF 处理、文本提取、图片提取 |
| **pdfplumber** | 表格提取能力强、API 直观 | 速度较慢 | 表格数据提取、精确文本定位 |
| **pdfminer.six** | 布局分析精度高、纯 Python | API 复杂、速度慢 | 需要精确布局还原的场景 |
| **camelot** | 专业表格提取、支持 Lattice/Stream 模式 | 依赖较多、文件支持有限 | 复杂表格提取 |
| **pypdf** | 轻量级、纯 Python | 功能单一 | 简单的 PDF 元数据读取 |
| **pdf2image** | 将 PDF 转为图片 | 仅转换不解析 | OCR 预处理 |

## 安装命令

```bash
# 全功能安装
pip install pymupdf pdfplumber pdfminer.six

# 表格提取
pip install camelot-py[cv]

# OCR
pip install pytesseract pdf2image Pillow
```

## 快速参考

### PyMuPDF 常用 API

```python
import fitz

doc = fitz.open("file.pdf")
doc.page_count          # 页数
doc.metadata           # 元数据 dict
doc.get_toc()          # 书签/目录

page = doc[0]
page.get_text()        # 文本
page.get_images()      # 图片列表
page.get_links()       # 链接列表
page.rect              # 页面尺寸
page.rotation          # 旋转角度
```

### pdfplumber 常用 API

```python
import pdfplumber

with pdfplumber.open("file.pdf") as pdf:
    page = pdf.pages[0]
    page.extract_text()           # 文本
    page.extract_tables()         # 表格
    page.extract_words()          # 单词级
    page.chars                    # 字符级信息
    page.images                   # 图片信息
    page.rects / page.lines       # 矩形/线条信息