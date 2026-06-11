# Word 处理 Python 库参考

## 核心库

### python-docx
唯一的成熟 python-docx 操作库。

```bash
pip install python-docx
```

```python
from docx import Document
from docx.shared import Inches, Pt, RGBColor, Cm, Emu
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
```

### 读取 .doc（旧格式）
python-docx 不支持 .doc，需先转换：

```bash
# 方法1: LibreOffice 转换
libreoffice --headless --convert-to docx input.doc

# 方法2: win32com (Windows Only)
pip install pywin32
python -c "import win32com.client; w=win32com.client.Dispatch('Word.Application'); w.Documents.Open('input.doc'); w.ActiveDocument.SaveAs('output.docx', 16); w.Quit()"
```

## 常用 API

```python
# 打开文档
doc = Document("file.docx")

# 段落处理
for para in doc.paragraphs:
    para.text              # 文本内容
    para.style.name        # 样式名称
    para.runs              # Run 对象列表（同一格式的文本块）

# Run 对象
run = para.runs[0]
run.font.bold             # 粗体
run.font.italic           # 斜体
run.font.size             # 字号 (Pt)
run.font.name             # 字体名称
run.font.color.rgb        # 颜色
run.font.underline        # 下划线

# 表格
table = doc.tables[0]
table.rows                # 行
table.columns             # 列
row = table.rows[0]
cell = row.cells[0]
cell.text                 # 单元格内容

# 添加内容
doc.add_paragraph("text")
doc.add_heading("title", level=1)
doc.add_table(rows=3, cols=4)
doc.add_picture("image.png", width=Inches(4))

# 设置页边距
from docx.shared import Cm
for section in doc.sections:
    section.top_margin = Cm(2.5)
    section.bottom_margin = Cm(2.5)
```

## 注意事项

1. **合并单元格**: python-docx 返回空字符串给被合并的单元格
2. **图片**: 通过 `doc.part.rels` 访问嵌入图片
3. **样式**: 自定义样式需操纵底层 XML (oxml)
4. **性能**: 大文档 (>100 页) 处理较慢