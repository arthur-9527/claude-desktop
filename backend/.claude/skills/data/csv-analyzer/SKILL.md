---
id: data-csv-analyzer
name: "CSV Analyzer"
en_name: "CSV Analyzer"
emoji: 📋
description: "CSV 数据分析：编码检测、大文件流式读取、数据清洗、统计分析、格式转换"
category: data
tags: ["data", "csv", "analysis", "cleaning"]
---

## 功能概述

处理和分析 CSV 文件，支持编码检测、大文件流式处理、数据清洗、统计分析和多格式导出。

## 支持的操作

| 操作 | 说明 | 依赖库 |
|------|------|--------|
| 编码检测 | 自动检测 CSV 文件编码 | chardet / cchardet |
| 预览读取 | 快速预览前 N 行 | pandas / csv |
| 数据类型推断 | 自动检测每列数据类型 | pandas |
| 缺失值分析 | 统计空值/缺失值分布 | pandas |
| 统计摘要 | 描述性统计（均值、分位数等） | pandas / numpy |
| 大文件分块 | 分块读取大 CSV（>1GB） | pandas chunksize |
| 数据清洗 | 去重、空值填充、类型转换 | pandas |
| 列筛选 | 按条件选择/排除列 | pandas / csv |
| 模糊匹配 | 近似字符串匹配和合并 | rapidfuzz / fuzzywuzzy |
| 格式转换 | CSV → JSON / Excel / Parquet | pandas / pyarrow |
| 合并文件 | 合并多个 CSV 文件 | pandas / csv |
| 异常检测 | 识别离群值和异常数据 | pandas / numpy |

## 推荐 Python 库

```python
# 1. pandas - 数据处理核心
#    pip install pandas
import pandas as pd
import numpy as np

# 2. chardet - 编码检测
#    pip install chardet
import chardet

# 3. rapidfuzz - 模糊匹配
#    pip install rapidfuzz
from rapidfuzz import fuzz, process

# 4. pyarrow - Parquet 格式支持
#    pip install pyarrow
```

## 使用方式

### CSV 读取与分析器

```python
import pandas as pd
import chardet
from pathlib import Path
from typing import Optional, Dict, List, Any
import csv

class CSVAnalyzer:
    """CSV 文件分析器"""
    
    @staticmethod
    def detect_encoding(file_path: str, sample_size: int = 10000) -> str:
        """检测 CSV 文件的编码"""
        with open(file_path, "rb") as f:
            raw = f.read(sample_size)
        result = chardet.detect(raw)
        return result.get("encoding", "utf-8")
    
    @staticmethod
    def preview(file_path: str, nrows: int = 10) -> Dict:
        """预览 CSV 文件"""
        encoding = CSVAnalyzer.detect_encoding(file_path)
        df = pd.read_csv(file_path, nrows=nrows, encoding=encoding)
        
        return {
            "encoding": encoding,
            "columns": list(df.columns),
            "dtypes": {col: str(dtype) for col, dtype in df.dtypes.items()},
            "rows": nrows,
            "data": df.to_dict(orient="records"),
        }
    
    @staticmethod
    def analyze(file_path: str) -> Dict:
        """全面分析 CSV 文件"""
        encoding = CSVAnalyzer.detect_encoding(file_path)
        df = pd.read_csv(file_path, encoding=encoding)
        
        analysis = {
            "file_info": {
                "path": file_path,
                "encoding": encoding,
                "total_rows": len(df),
                "total_columns": len(df.columns),
                "file_size": Path(file_path).stat().st_size,
                "memory_usage_mb": df.memory_usage(deep=True).sum() / 1024 / 1024,
            },
            "columns": [],
            "missing_values": {},
            "duplicates": int(df.duplicated().sum()),
            "sample_data": df.head(5).to_dict(orient="records"),
        }
        
        for col in df.columns:
            col_info = {
                "name": col,
                "dtype": str(df[col].dtype),
                "non_null": int(df[col].count()),
                "null_count": int(df[col].isnull().sum()),
                "null_pct": round(df[col].isnull().sum() / len(df) * 100, 2),
                "unique_values": int(df[col].nunique()),
            }
            
            # 数值列统计
            if pd.api.types.is_numeric_dtype(df[col]):
                col_info.update({
                    "min": float(df[col].min()) if not df[col].isnull().all() else None,
                    "max": float(df[col].max()) if not df[col].isnull().all() else None,
                    "mean": float(df[col].mean()) if not df[col].isnull().all() else None,
                    "median": float(df[col].median()) if not df[col].isnull().all() else None,
                    "std": float(df[col].std()) if not df[col].isnull().all() else None,
                    "q1": float(df[col].quantile(0.25)) if not df[col].isnull().all() else None,
                    "q3": float(df[col].quantile(0.75)) if not df[col].isnull().all() else None,
                })
            
            # 文本列统计
            elif pd.api.types.is_string_dtype(df[col]):
                value_counts = df[col].value_counts()
                col_info.update({
                    "top_values": value_counts.head(10).to_dict(),
                    "max_length": int(df[col].str.len().max()) if not df[col].isnull().all() else 0,
                    "min_length": int(df[col].str.len().min()) if not df[col].isnull().all() else 0,
                })
            
            analysis["columns"].append(col_info)
        
        analysis["missing_values"] = {
            col: info["null_pct"]
            for col, info in zip(df.columns, analysis["columns"])
            if info["null_pct"] > 0
        }
        
        return analysis
```

### 大文件流式处理

```python
def process_large_csv(
    file_path: str,
    chunk_size: int = 10000,
    callback=None,
) -> Dict:
    """流式处理大 CSV 文件
    
    Args:
        file_path: CSV 文件路径
        chunk_size: 每块行数
        callback: 每块的回调函数
    
    Returns:
        处理统计
    """
    encoding = CSVAnalyzer.detect_encoding(file_path)
    total_rows = 0
    total_chunks = 0
    
    for chunk in pd.read_csv(
        file_path,
        chunksize=chunk_size,
        encoding=encoding,
        low_memory=False,
    ):
        total_chunks += 1
        total_rows += len(chunk)
        
        if callback:
            callback(chunk, total_chunks)
        
        # 及时释放内存
        del chunk
    
    return {
        "file": file_path,
        "total_rows": total_rows,
        "total_chunks": total_chunks,
        "chunk_size": chunk_size,
    }


def stream_filter_large_csv(
    input_path: str,
    output_path: str,
    condition_func,
    chunk_size: int = 10000,
) -> int:
    """流式过滤大 CSV（行数过滤，写入新文件）"""
    encoding = CSVAnalyzer.detect_encoding(input_path)
    
    # 读取表头
    header = pd.read_csv(input_path, nrows=0, encoding=encoding).columns.tolist()
    
    # 分块处理
    written = 0
    first_chunk = True
    
    for chunk in pd.read_csv(
        input_path, chunksize=chunk_size, encoding=encoding,
    ):
        filtered = chunk[condition_func(chunk)]
        
        if len(filtered) > 0:
            filtered.to_csv(
                output_path,
                mode="w" if first_chunk else "a",
                header=first_chunk,
                index=False,
            )
            first_chunk = False
            written += len(filtered)
        
        del chunk, filtered
    
    return written
```

### 数据清洗

```python
def clean_csv(file_path: str, output_path: Optional[str] = None) -> Dict:
    """自动数据清洗
    
    Returns:
        清洗报告
    """
    encoding = CSVAnalyzer.detect_encoding(file_path)
    df = pd.read_csv(file_path, encoding=encoding)
    
    report = {"before": len(df), "after": 0, "actions": []}
    
    # 1. 删除完全空的行
    before = len(df)
    df = df.dropna(how="all")
    if len(df) < before:
        report["actions"].append(f"删除完全空行: {before - len(df)} 行")
    
    # 2. 删除完全重复的行
    before = len(df)
    df = df.drop_duplicates()
    if len(df) < before:
        report["actions"].append(f"删除重复行: {before - len(df)} 行")
    
    # 3. 去除字符串列的前后空格
    for col in df.select_dtypes(include=["object"]).columns:
        df[col] = df[col].str.strip() if df[col].dtype == "object" else df[col]
    
    # 4. 空值填充（数值列用中位数，文本列用"未知"）
    for col in df.columns:
        if df[col].isnull().sum() > 0:
            if pd.api.types.is_numeric_dtype(df[col]):
                median_val = df[col].median()
                df[col] = df[col].fillna(median_val)
                report["actions"].append(f"填充 {col} 空值为中位数 {median_val:.2f}")
            else:
                df[col] = df[col].fillna("未知")
                report["actions"].append(f"填充 {col} 空值为 '未知'")
    
    # 5. 类型转换（尝试将文本数字转为数值）
    for col in df.select_dtypes(include=["object"]).columns:
        try:
            df[col] = pd.to_numeric(df[col], errors="ignore")
        except (ValueError, TypeError):
            pass
    
    report["after"] = len(df)
    
    if output_path:
        df.to_csv(output_path, index=False, encoding="utf-8-sig")
    
    return report
```

### 模糊匹配合并

```python
from rapidfuzz import fuzz, process

def fuzzy_merge_csv(
    left_path: str,
    right_path: str,
    left_column: str,
    right_column: str,
    threshold: int = 80,
    output_path: Optional[str] = None,
) -> pd.DataFrame:
    """基于模糊匹配合并两个 CSV 文件
    
    Args:
        left_path, right_path: CSV 文件路径
        left_column, right_column: 匹配列名
        threshold: 匹配阈值 (0-100)
    """
    encoding_l = CSVAnalyzer.detect_encoding(left_path)
    encoding_r = CSVAnalyzer.detect_encoding(right_path)
    
    left_df = pd.read_csv(left_path, encoding=encoding_l)
    right_df = pd.read_csv(right_path, encoding=encoding_r)
    
    # 为右表创建匹配索引
    right_choices = right_df[right_column].astype(str).tolist()
    
    matched_rows = []
    for idx, left_val in enumerate(left_df[left_column].astype(str)):
        # 查找最佳匹配
        best_match = process.extractOne(
            left_val, right_choices,
            scorer=fuzz.token_sort_ratio,
        )
        
        if best_match and best_match[1] >= threshold:
            right_idx = right_choices.index(best_match[0])
            merged = {
                **left_df.iloc[idx].to_dict(),
                **right_df.iloc[right_idx].to_dict(),
                "_match_score": best_match[1],
            }
            matched_rows.append(merged)
    
    result = pd.DataFrame(matched_rows)
    
    if output_path:
        result.to_csv(output_path, index=False, encoding="utf-8-sig")
    
    return result
```

### 格式转换

```python
def convert_csv(
    input_path: str,
    output_format: str,
    output_path: Optional[str] = None,
    **kwargs,
) -> str:
    """CSV 格式转换
    
    Args:
        input_path: 输入 CSV 路径
        output_format: 目标格式 (json / excel / parquet / html / markdown)
        output_path: 输出路径（可选）
    
    Returns:
        输出文件路径
    """
    encoding = CSVAnalyzer.detect_encoding(input_path)
    df = pd.read_csv(input_path, encoding=encoding)
    
    base = Path(input_path).with_suffix("")
    output_path = output_path or str(base)
    
    if output_format == "json":
        out = f"{output_path}.json"
        df.to_json(out, orient="records", force_ascii=False, indent=2)
    
    elif output_format == "excel":
        out = f"{output_path}.xlsx"
        df.to_excel(out, index=False, engine="openpyxl")
    
    elif output_format == "parquet":
        out = f"{output_path}.parquet"
        df.to_parquet(out, index=False)
    
    elif output_format == "html":
        out = f"{output_path}.html"
        df.to_html(out, index=False, classes="table table-striped")
    
    elif output_format == "markdown":
        out = f"{output_path}.md"
        from tabulate import tabulate
        with open(out, "w", encoding="utf-8") as f:
            f.write(tabulate(df, headers="keys", tablefmt="pipe", showindex=False))
    
    else:
        raise ValueError(f"不支持的目标格式: {output_format}")
    
    return out
```

## 示例场景

### 场景 1：销售数据清洗与报告

```python
# 清洗销售 CSV 并生成摘要报告
csv_path = "sales_2024.csv"

# 1. 快速预览
preview = CSVAnalyzer.preview(csv_path)
print(f"发现 {len(preview['columns'])} 列, {preview['data'][:3]}")

# 2. 全面分析
analysis = CSVAnalyzer.analyze(csv_path)
print(f"空值: {analysis['missing_values']}")
print(f"重复行: {analysis['duplicates']}")

# 3. 自动清洗
report = clean_csv(csv_path, output_path="sales_cleaned.csv")
print(f"清洗完成: {report['before']} → {report['after']} 行")
```

### 场景 2：大日志文件分析

```python
# 对大日志文件进行流式分析（避免内存溢出）
def analyze_logs_in_stream(log_path: str):
    stats = {"total": 0, "errors": 0, "warnings": 0}
    
    def analyze_chunk(chunk, chunk_num):
        nonlocal stats
        stats["total"] += len(chunk)
        if "level" in chunk.columns:
            stats["errors"] += len(chunk[chunk["level"] == "ERROR"])
            stats["warnings"] += len(chunk[chunk["level"] == "WARNING"])
    
    process_large_csv(log_path, chunk_size=50000, callback=analyze_chunk)
    return stats
```

### 场景 3：多文件合并与去重

```python
def merge_and_deduplicate(input_dir: str, output_path: str):
    """合并多个 CSV 并去重"""
    csv_files = list(Path(input_dir).glob("*.csv"))
    
    all_dfs = []
    for f in csv_files:
        encoding = CSVAnalyzer.detect_encoding(f)
        df = pd.read_csv(f, encoding=encoding)
        df["_source"] = f.name
        all_dfs.append(df)
    
    merged = pd.concat(all_dfs, ignore_index=True)
    before = len(merged)
    
    # 去重（保留第一个出现的）
    merged = merged.drop_duplicates(subset=merged.columns.difference(["_source"]))
    
    merged.to_csv(output_path, index=False, encoding="utf-8-sig")
    
    return {
        "files": len(csv_files),
        "total_before": before,
        "total_after": len(merged),
        "duplicates_removed": before - len(merged),
    }
```

## 常见问题

| 问题 | 解决方案 |
|------|---------|
| 编码错误 | 使用 chardet 检测编码，指定 `encoding` 参数 |
| 大文件内存不足 | 使用 `chunksize` 分块读取 |
| 日期格式解析 | 使用 `parse_dates` 参数或 `pd.to_datetime()` |
| 列名含特殊字符 | 使用 `pd.read_csv(..., header=0)` 后重命名 |
| 千位分隔符 | 指定 `thousands=','` 参数 |
| BOM 头问题 | 使用 `encoding='utf-8-sig'` 读取 |