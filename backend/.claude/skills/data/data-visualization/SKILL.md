---
id: data-data-visualization
name: "Data Visualization"
en_name: "Data Visualization"
emoji: 📊
description: "数据可视化生成：图表类型选择、matplotlib/plotly 集成、交互式图表、主题定制"
category: data
tags: ["data", "visualization", "chart", "plotting"]
---

## 功能概述

从数据生成专业的可视化和图表，支持静态图表（matplotlib/seaborn）和交互式图表（plotly）。

## 支持的操作

| 操作 | 说明 | 依赖库 |
|------|------|--------|
| 折线图 | 时间序列趋势展示 | matplotlib / plotly |
| 柱状图 | 分类数据对比 | matplotlib / seaborn |
| 饼图/环形图 | 占比分布展示 | matplotlib / plotly |
| 散点图 | 相关性分析 | matplotlib / seaborn |
| 箱线图 | 数据分布和异常值 | matplotlib / seaborn |
| 热力图 | 相关矩阵 / 网格数据 | seaborn / plotly |
| 面积图 | 累积量趋势 | matplotlib / plotly |
| 直方图 | 数据频率分布 | matplotlib / seaborn |
| 雷达图 | 多维指标对比 | plotly / matplotlib |
| 3D 图表 | 三维数据可视化 | matplotlib / plotly |
| 地图 | 地理数据可视化 | folium / plotly |
| 交互式 | 缩放/悬停/筛选 | plotly / bokeh |

## 推荐 Python 库

```python
# 1. matplotlib - 基础绘图（静态、出版物质量）
#    pip install matplotlib
import matplotlib.pyplot as plt
import matplotlib

# 2. seaborn - 统计图表（基于 matplotlib）
#    pip install seaborn
import seaborn as sns

# 3. plotly - 交互式图表
#    pip install plotly
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# 4. folium - 地图可视化
#    pip install folium
import folium
```

## 使用方式

### 通用图表生成器

```python
import matplotlib.pyplot as plt
import pandas as pd
import io
import base64
from typing import Optional, List, Dict

class ChartGenerator:
    """通用图表生成器（matplotlib 基础）"""
    
    @staticmethod
    def set_chinese_font():
        """设置中文字体"""
        plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "PingFang SC"]
        plt.rcParams["axes.unicode_minus"] = False  # 解决负号显示
    
    @staticmethod
    def line_chart(
        df: pd.DataFrame,
        x: str,
        y: str,
        title: str = "折线图",
        figsize: tuple = (10, 6),
        save_path: Optional[str] = None,
    ) -> str:
        """折线图"""
        ChartGenerator.set_chinese_font()
        fig, ax = plt.subplots(figsize=figsize)
        ax.plot(df[x], df[y], marker="o", linewidth=2, markersize=4)
        ax.set_xlabel(x)
        ax.set_ylabel(y)
        ax.set_title(title)
        ax.grid(True, alpha=0.3)
        plt.tight_layout()
        
        if save_path:
            plt.savefig(save_path, dpi=150, bbox_inches="tight")
            plt.close()
            return save_path
        return ChartGenerator._fig_to_base64(fig)
    
    @staticmethod
    def bar_chart(
        df: pd.DataFrame,
        x: str,
        y: str,
        title: str = "柱状图",
        horizontal: bool = False,
        figsize: tuple = (10, 6),
    ) -> str:
        """柱状图"""
        ChartGenerator.set_chinese_font()
        fig, ax = plt.subplots(figsize=figsize)
        
        if horizontal:
            ax.barh(df[x], df[y])
        else:
            ax.bar(df[x], df[y])
        
        ax.set_title(title)
        ax.grid(True, alpha=0.3, axis="y" if not horizontal else "x")
        plt.xticks(rotation=45, ha="right")
        plt.tight_layout()
        
        return ChartGenerator._fig_to_base64(fig)
    
    @staticmethod
    def pie_chart(
        values: List[float],
        labels: List[str],
        title: str = "饼图",
        figsize: tuple = (8, 8),
    ) -> str:
        """饼图"""
        ChartGenerator.set_chinese_font()
        fig, ax = plt.subplots(figsize=figsize)
        wedges, texts, autotexts = ax.pie(
            values, labels=labels, autopct="%1.1f%%",
            startangle=90, pctdistance=0.85,
        )
        ax.set_title(title)
        plt.tight_layout()
        return ChartGenerator._fig_to_base64(fig)
    
    @staticmethod
    def scatter_chart(
        df: pd.DataFrame,
        x: str,
        y: str,
        color: Optional[str] = None,
        size: Optional[str] = None,
        title: str = "散点图",
        figsize: tuple = (10, 8),
    ) -> str:
        """散点图"""
        ChartGenerator.set_chinese_font()
        fig, ax = plt.subplots(figsize=figsize)
        
        scatter = ax.scatter(
            df[x], df[y],
            c=df[color] if color else "steelblue",
            s=df[size] * 10 if size else 50,
            alpha=0.6,
            cmap="viridis",
        )
        
        if color:
            plt.colorbar(scatter, label=color)
        
        ax.set_xlabel(x)
        ax.set_ylabel(y)
        ax.set_title(title)
        ax.grid(True, alpha=0.3)
        plt.tight_layout()
        return ChartGenerator._fig_to_base64(fig)
    
    @staticmethod
    def _fig_to_base64(fig) -> str:
        """matplotlib 图形转 base64"""
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode("utf-8")
        plt.close(fig)
        return img_base64
```

### 统计图表（seaborn）

```python
import seaborn as sns
import matplotlib.pyplot as plt

def statistical_charts(df: pd.DataFrame):
    """统计可视化集合"""
    sns.set_theme(style="whitegrid")
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    
    # 箱线图
    numeric_cols = df.select_dtypes(include=["float64", "int64"]).columns
    if len(numeric_cols) > 0:
        sns.boxplot(data=df[numeric_cols], ax=axes[0, 0])
        axes[0, 0].set_title("箱线图 - 数据分布")
        axes[0, 0].tick_params(axis="x", rotation=45)
    
    # 热力图（相关性）
    if len(numeric_cols) > 1:
        corr = df[numeric_cols].corr()
        sns.heatmap(corr, annot=True, cmap="coolwarm", center=0,
                    ax=axes[0, 1], fmt=".2f")
        axes[0, 1].set_title("热力图 - 相关性矩阵")
    
    # 直方图
    if len(numeric_cols) > 0:
        sns.histplot(df[numeric_cols[0]], kde=True, ax=axes[1, 0])
        axes[1, 0].set_title(f"直方图 - {numeric_cols[0]}")
    
    # 小提琴图
    cat_cols = df.select_dtypes(include=["object"]).columns
    if len(cat_cols) > 0 and len(numeric_cols) > 0:
        sns.violinplot(data=df, x=cat_cols[0], y=numeric_cols[0], ax=axes[1, 1])
        axes[1, 1].set_title(f"小提琴图 - {cat_cols[0]} × {numeric_cols[0]}")
        axes[1, 1].tick_params(axis="x", rotation=45)
    
    plt.tight_layout()
    return fig
```

### 交互式图表（Plotly）

```python
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import json

def interactive_charts(df: pd.DataFrame) -> Dict:
    """生成交互式图表（返回 JSON 格式的图表配置）"""
    
    # 1. 交互式折线图
    numeric_cols = df.select_dtypes(include=["float64", "int64"]).columns
    if len(numeric_cols) >= 2:
        fig_line = px.line(
            df, x=numeric_cols[0], y=numeric_cols[1:],
            title="交互式折线图",
            markers=True,
        )
        fig_line.update_layout(hovermode="x unified")
    
    # 2. 交互式柱状图
    cat_cols = df.select_dtypes(include=["object"]).columns
    if len(cat_cols) > 0 and len(numeric_cols) > 0:
        fig_bar = px.bar(
            df, x=cat_cols[0], y=numeric_cols[0],
            title="交互式柱状图",
            color=cat_cols[0] if len(cat_cols) > 0 else None,
            text_auto=True,
        )
    
    # 3. 交互式散点矩阵
    if len(numeric_cols) >= 2:
        fig_scatter = px.scatter_matrix(
            df, dimensions=numeric_cols[:4],  # 最多 4 维
            color=cat_cols[0] if len(cat_cols) > 0 else None,
            title="散点矩阵",
        )
    
    # 4. 3D 散点图
    if len(numeric_cols) >= 3:
        fig_3d = px.scatter_3d(
            df, x=numeric_cols[0], y=numeric_cols[1], z=numeric_cols[2],
            color=cat_cols[0] if len(cat_cols) > 0 else None,
            title="3D 散点图",
        )
    
    charts = {}
    for name, fig in [
        ("line", fig_line if len(numeric_cols) >= 2 else None),
        ("bar", fig_bar if len(cat_cols) > 0 else None),
        ("scatter_matrix", fig_scatter if len(numeric_cols) >= 2 else None),
        ("3d", fig_3d if len(numeric_cols) >= 3 else None),
    ]:
        if fig is not None:
            charts[name] = json.loads(fig.to_json())
    
    return charts
```

### 多子图组合

```python
def create_dashboard_chart(
    df: pd.DataFrame,
    charts_config: List[Dict],
    title: str = "Dashboard",
) -> go.Figure:
    """创建仪表板风格的多子图组合
    
    Args:
        charts_config: [
            {"type": "bar", "x": "category", "y": "value", "row": 1, "col": 1},
            {"type": "pie", "values": "amount", "names": "category", "row": 1, "col": 2},
        ]
    """
    # 计算网格尺寸
    max_row = max(c.get("row", 1) for c in charts_config)
    max_col = max(c.get("col", 1) for c in charts_config)
    
    fig = make_subplots(rows=max_row, cols=max_col, subplot_titles=title)
    
    for config in charts_config:
        row, col = config.get("row", 1), config.get("col", 1)
        
        if config["type"] == "bar":
            fig.add_trace(
                go.Bar(x=df[config["x"]], y=df[config["y"]]),
                row=row, col=col,
            )
        elif config["type"] == "line":
            fig.add_trace(
                go.Scatter(x=df[config["x"]], y=df[config["y"]], mode="lines+markers"),
                row=row, col=col,
            )
        elif config["type"] == "pie":
            fig.add_trace(
                go.Pie(labels=df[config["names"]], values=df[config["values"]]),
                row=row, col=col,
            )
    
    fig.update_layout(height=400 * max_row, showlegend=False)
    return fig
```

### 图表导出

```python
def export_chart(fig, output_path: str, format: str = "png", dpi: int = 300):
    """导出图表为多种格式
    
    Args:
        fig: matplotlib Figure 或 plotly Figure
        output_path: 输出路径
        format: png / pdf / svg / html（仅 plotly）
        dpi: 分辨率（仅 matplotlib）
    """
    if isinstance(fig, plt.Figure):
        fig.savefig(output_path, dpi=dpi, bbox_inches="tight", format=format)
    elif hasattr(fig, "write_html") and format == "html":
        fig.write_html(output_path)
    elif hasattr(fig, "write_image"):
        fig.write_image(output_path, format=format, width=1200, height=800)
```

## 示例场景

### 场景 1：销售数据分析看板

```python
# 创建销售分析仪表板
df = pd.read_excel("sales.xlsx")

# 月度趋势
monthly = df.groupby("month")["revenue"].sum().reset_index()
chart_gen = ChartGenerator()
trend_img = chart_gen.line_chart(monthly, x="month", y="revenue", title="月度收入趋势")

# 产品占比
product_sum = df.groupby("product")["revenue"].sum().sort_values(ascending=False)
pie_img = chart_gen.pie_chart(
    values=product_sum.values[:5],
    labels=product_sum.index[:5],
    title="Top 5 产品收入占比",
)
```

### 场景 2：数据报告自动生成

```python
def generate_report_charts(df: pd.DataFrame, output_dir: str = "charts"):
    """批量生成报告图表"""
    import os
    os.makedirs(output_dir, exist_ok=True)
    
    chart_gen = ChartGenerator()
    generated = []
    
    # 数值列自动生成分布图
    numeric_cols = df.select_dtypes(include=["float64", "int64"]).columns
    for col in numeric_cols[:5]:
        fig, ax = plt.subplots(figsize=(8, 4))
        ax.hist(df[col].dropna(), bins=30, alpha=0.7)
        ax.set_title(f"{col} 分布")
        path = f"{output_dir}/{col}_hist.png"
        plt.savefig(path, dpi=150)
        plt.close()
        generated.append(path)
    
    return generated
```

### 场景 3：实时数据监控

```python
def create_monitor_chart(data_stream: List[Dict], metrics: List[str]):
    """创建实时监控图表（Plotly）"""
    df = pd.DataFrame(data_stream)
    fig = make_subplots(
        rows=len(metrics), cols=1,
        subplot_titles=metrics,
        shared_xaxes=True,
    )
    
    for i, metric in enumerate(metrics):
        fig.add_trace(
            go.Scatter(
                x=df["timestamp"],
                y=df[metric],
                mode="lines",
                name=metric,
            ),
            row=i + 1, col=1,
        )
    
    fig.update_layout(height=200 * len(metrics), hovermode="x unified")
    return fig
```

## 常见问题

| 问题 | 解决方案 |
|------|---------|
| 中文乱码 | 设置 `plt.rcParams['font.sans-serif']` 为中文字体 |
| 负号显示为方块 | `plt.rcParams['axes.unicode_minus'] = False` |
| Plotly 不显示 | 确保在 notebook 或 HTML 中渲染，或在浏览器中打开 |
| 图表太大 | 使用 `figsize` 控制尺寸，或 `dpi` 降低分辨率 |
| 颜色搭配 | 使用 seaborn 预设配色或 `plt.cm` 色图 |
| 内存泄漏 | 使用 `plt.close(fig)` 及时释放图形对象 |