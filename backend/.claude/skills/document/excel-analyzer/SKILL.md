---
id: document-excel-analyzer
name: "Excel Analyzer"
en_name: "Excel Analyzer"
emoji: 📊
description: "Excel 数据分析：工作表读取、公式分析、数据清洗、图表生成、CSV/XLSX 转换"
category: document
tags: ["document", "excel", "data", "analysis"]
---

## 功能概述

读取、分析和处理 Excel 文件（.xlsx / .xls / .xlsm），支持多工作表、公式计算、数据透视分析和可视化。

## 支持的操作

| 操作 | 说明 | 依赖库 |
|------|------|--------|
| 工作表读取 | 列出所有工作表名称和数据范围 | openpyxl / pandas |
| 单元格读取 | 按坐标或命名范围读取单元格值 | openpyxl |
| 公式分析 | 提取和解析 Excel 公式 | openpyxl |
| 数据清洗 | 空值处理、去重、类型转换 | pandas |
| 统计摘要 | 均值、中位数、标准差等描述性统计 | pandas |
| 图表生成 | 从数据生成图表（matplotlib / plotly） | matplotlib / plotly |
| 条件格式 | 读取条件格式规则信息 | openpyxl |
| 数据透视 | 类 pivot table 数据聚合分析 | pandas |
| 格式转换 | XLSX ↔ CSV / JSON / HTML | pandas |
| 合并文件 | 合并多个 Excel 文件/工作表 | pandas |

## 推荐 Python 库

```python
# 1. pandas - 数据分析核心
#    pip install pandas openpyxl
import pandas as pd

# 2. openpyxl - Excel 原始操作
#    pip install openpyxl
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

# 3. xlsxwriter - 写入 Excel（含图表）
#    pip install xlsxwriter
```

## 使用方式

### 基础读取

```python
import pandas as pd

def read_excel_basic(file_path: str) -> dict:
    """读取 Excel 文件基本信息"""
    # 读取所有工作表
    xls = pd.ExcelFile(file_path)
    sheet_names = xls.sheet_names
    
    result = {
        "file": file_path,
        "sheets": len(sheet_names),
        "sheet_names": sheet_names,
        "data": {}
    }
    
    for sheet in sheet_names:
        df = pd.read_excel(file_path, sheet_name=sheet)
        result["data"][sheet] = {
            "rows": len(df),
            "columns": len(df.columns),
            "column_names": df.columns.tolist(),
            "dtypes": {col: str(dtype) for col, dtype in df.dtypes.items()},
            "preview": df.head(10).to_dict(orient="records"),
        }
    
    return result
```

### 深入数据分析

```python
import pandas as pd
import numpy as np

def analyze_sheet(file_path: str, sheet_name: str = 0) -> dict:
    """对工作表进行深入分析"""
    df = pd.read_excel(file_path, sheet_name=sheet_name)
    
    analysis = {
        "shape": df.shape,
        "columns": list(df.columns),
        "dtypes": {col: str(dtype) for col, dtype in df.dtypes.items()},
        "missing_values": df.isnull().sum().to_dict(),
        "missing_pct": (df.isnull().sum() / len(df) * 100).round(2).to_dict(),
    }
    
    # 数值列统计
    numeric_cols = df.select_dtypes(include=[np.number]).columns
    if len(numeric_cols) > 0:
        analysis["numeric_summary"] = df[numeric_cols].describe().to_dict()
        
        # 相关性矩阵（仅当有多列）
        if len(numeric_cols) > 1:
            analysis["correlation"] = df[numeric_cols].corr().round(3).to_dict()
    
    # 类别列统计
    categorical_cols = df.select_dtypes(include=["object"]).columns
    analysis["categorical_summary"] = {}
    for col in categorical_cols[:5]:  # 限制前5列
        value_counts = df[col].value_counts()
        analysis["categorical_summary"][col] = {
            "unique_values": len(value_counts),
            "top_values": value_counts.head(10).to_dict(),
        }
    
    return analysis
```

### 公式提取与解析

```python
from openpyxl import load_workbook

def extract_formulas(file_path: str) -> dict:
    """提取所有工作表中的公式"""
    wb = load_workbook(file_path, data_only=False)  # 不计算公式值
    formulas = {}
    
    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        sheet_formulas = []
        
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    sheet_formulas.append({
                        "cell": cell.coordinate,
                        "formula": cell.value,
                        "sheet": sheet_name,
                    })
        
        if sheet_formulas:
            formulas[sheet_name] = sheet_formulas
    
    return formulas

def evaluate_formulas(file_path: str) -> dict:
    """获取公式的计算结果（同时读取计算值和公式）"""
    wb_data = load_workbook(file_path, data_only=True)   # 计算后的值
    wb_formulas = load_workbook(file_path, data_only=False)  # 公式原文
    results = {}
    
    for sheet_name in wb_formulas.sheetnames:
        ws_val = wb_data[sheet_name]
        ws_fml = wb_formulas[sheet_name]
        sheet_results = []
        
        for row_fml, row_val in zip(ws_fml.iter_rows(), ws_val.iter_rows()):
            for cell_fml, cell_val in zip(row_fml, row_val):
                if isinstance(cell_fml.value, str) and cell_fml.value.startswith("="):
                    sheet_results.append({
                        "cell": cell_fml.coordinate,
                        "formula": cell_fml.value,
                        "value": str(cell_val.value) if cell_val.value is not None else "ERROR",
                    })
        
        if sheet_results:
            results[sheet_name] = sheet_results
    
    return results
```

### 数据可视化

```python
import pandas as pd
import matplotlib.pyplot as plt
import io
import base64

def create_chart_from_excel(
    file_path: str,
    sheet_name: str,
    x_column: str,
    y_column: str,
    chart_type: str = "bar",
    title: str = None
) -> str:
    """从 Excel 数据生成图表，返回 base64 编码的图片"""
    df = pd.read_excel(file_path, sheet_name=sheet_name)
    
    plt.figure(figsize=(10, 6))
    
    if chart_type == "bar":
        df.plot.bar(x=x_column, y=y_column)
    elif chart_type == "line":
        df.plot.line(x=x_column, y=y_column)
    elif chart_type == "scatter":
        df.plot.scatter(x=x_column, y=y_column)
    elif chart_type == "pie":
        df.set_index(x_column)[y_column].plot.pie()
    elif chart_type == "hist":
        df[y_column].plot.hist()
    
    plt.title(title or f"{y_column} by {x_column}")
    plt.tight_layout()
    
    # 转换为 base64
    buf = io.BytesIO()
    plt.savefig(buf, format="png", dpi=150)
    buf.seek(0)
    img_base64 = base64.b64encode(buf.read()).decode("utf-8")
    plt.close()
    
    return img_base64
```

### 格式转换

```python
import pandas as pd

def excel_to_csv(file_path: str, sheet_name: str = 0, output_path: str = None):
    """Excel → CSV 转换"""
    df = pd.read_excel(file_path, sheet_name=sheet_name)
    output_path = output_path or file_path.rsplit(".", 1)[0] + ".csv"
    df.to_csv(output_path, index=False, encoding="utf-8-sig")
    return output_path

def excel_to_json(file_path: str, sheet_name: str = 0, orient: str = "records") -> list:
    """Excel → JSON 转换"""
    df = pd.read_excel(file_path, sheet_name=sheet_name)
    return df.to_dict(orient=orient)

def merge_excel_files(file_paths: list, output_path: str = None) -> str:
    """合并多个 Excel 文件"""
    all_dfs = []
    for path in file_paths:
        df = pd.read_excel(path)
        all_dfs.append(df)
    
    merged = pd.concat(all_dfs, ignore_index=True)
    output_path = output_path or "merged_output.xlsx"
    merged.to_excel(output_path, index=False)
    return output_path
```

## 示例场景

### 场景 1：销售数据分析

```python
# 分析月度销售数据
df = pd.read_excel("sales.xlsx", sheet_name="Monthly")
# 按产品分组汇总
summary = df.groupby("Product").agg({
    "Revenue": "sum",
    "Quantity": "sum",
    "Profit": "mean"
}).sort_values("Revenue", ascending=False)
# 找出增长趋势
df["Month"] = pd.to_datetime(df["Month"])
trend = df.groupby("Month")["Revenue"].sum()
```

### 场景 2：财务报表验证

```python
# 验证借贷平衡
df = pd.read_excel("journal.xlsx")
debits = df[df["Type"] == "Debit"]["Amount"].sum()
credits = df[df["Type"] == "Credit"]["Amount"].sum()
balanced = abs(debits - credits) < 0.01
```

### 场景 3：数据清洗流水线

```python
def clean_sales_data(file_path: str) -> pd.DataFrame:
    df = pd.read_excel(file_path)
    # 删除完全空的行
    df = df.dropna(how="all")
    # 填充关键字段
    df["Amount"] = pd.to_numeric(df["Amount"], errors="coerce").fillna(0)
    # 删除重复行
    df = df.drop_duplicates(subset=["Invoice", "Product"])
    # 标准化日期
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    # 过滤异常值
    df = df[df["Amount"].between(0, 1_000_000)]
    return df
```

## 常见问题

| 问题 | 解决方案 |
|------|---------|
| 大文件读取慢 | 使用 `pd.read_excel(..., nrows=1000)` 预览，或用 `usecols` 指定列 |
| 公式未计算 | `data_only=True` 读取计算结果，`data_only=False` 读取公式原文 |
| 内存不足 | 使用 `chunksize` 分块读取，或先转为 CSV 再处理 |
| 日期格式错误 | 指定 `parse_dates` 参数，或读取后 `pd.to_datetime()` |
| 合并单元格 | `pd.read_excel(..., header=None)` 跳过表头后自行处理 |