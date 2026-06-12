---
id: visualization-chart-generator
name: "Chart Generator"
en_name: "Chart Generator"
emoji: 📈
description: "前端图表配置生成：ECharts / Chart.js / ApexCharts JSON 配置模板、数据转换、交互配置"
category: visualization
tags: ["visualization", "chart", "echarts", "chart.js", "frontend"]
---

## 功能概述

为前端图表库生成配置 JSON，支持 ECharts、Chart.js、ApexCharts 等主流库的配置模板生成。

## 支持的图表库

| 库名 | 特点 | 适用场景 |
|------|------|---------|
| ECharts | 功能丰富、交互强大 | 复杂图表、大数据量、仪表盘 |
| Chart.js | 轻量、简洁 | 简单图表、快速原型 |
| ApexCharts | 现代、美观 | 商业报表、交互式图表 |
| AntV G2 | 可视化语法 | 统计图表、灵活配置 |

## 推荐工具

```html
<!-- ECharts CDN -->
<script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>

<!-- Chart.js CDN -->
<script src="https://cdn.jsdelivr.net/npm/chart.js@4/dist/chart.umd.min.js"></script>

<!-- ApexCharts CDN -->
<script src="https://cdn.jsdelivr.net/npm/apexcharts"></script>
```

## 使用方式

### ECharts 配置生成器

```python
import json
from typing import List, Dict, Optional, Any

class EChartsGenerator:
    """ECharts 图表配置生成器"""
    
    @staticmethod
    def line_chart(
        x_data: List[str],
        series: List[Dict],
        title: str = "折线图",
        smooth: bool = True,
    ) -> Dict:
        """折线图配置
        
        Args:
            x_data: X 轴标签列表
            series: [{"name": "系列名", "data": [10, 20, ...]}, ...]
        """
        return {
            "title": {"text": title, "left": "center"},
            "tooltip": {
                "trigger": "axis",
                "axisPointer": {"type": "cross"},
            },
            "legend": {"data": [s["name"] for s in series], "bottom": 0},
            "grid": {"left": "3%", "right": "4%", "bottom": "15%", "containLabel": True},
            "xAxis": {
                "type": "category",
                "data": x_data,
                "boundaryGap": False,
            },
            "yAxis": {"type": "value"},
            "series": [
                {
                    "name": s["name"],
                    "type": "line",
                    "data": s["data"],
                    "smooth": smooth,
                    "symbol": "circle",
                    "symbolSize": 6,
                    "lineStyle": {"width": 3},
                    "areaStyle": {"opacity": 0.1},
                }
                for s in series
            ],
        }
    
    @staticmethod
    def bar_chart(
        x_data: List[str],
        series: List[Dict],
        title: str = "柱状图",
        horizontal: bool = False,
    ) -> Dict:
        """柱状图配置"""
        return {
            "title": {"text": title, "left": "center"},
            "tooltip": {"trigger": "axis"},
            "legend": {"data": [s["name"] for s in series], "bottom": 0},
            "grid": {"left": "3%", "right": "4%", "bottom": "15%", "containLabel": True},
            "xAxis": {
                "type": "category" if not horizontal else "value",
                "data": x_data if not horizontal else None,
            },
            "yAxis": {
                "type": "value" if not horizontal else "category",
                "data": x_data if horizontal else None,
            },
            "series": [
                {
                    "name": s["name"],
                    "type": "bar" if not horizontal else "bar",
                    "data": s["data"],
                    "barWidth": "60%",
                    "label": {"show": True, "position": "top"},
                }
                for s in series
            ],
        }
    
    @staticmethod
    def pie_chart(
        data: List[Dict],
        title: str = "饼图",
        show_label: bool = True,
        radius: str = "60%",
    ) -> Dict:
        """饼图配置
        
        Args:
            data: [{"name": "Python", "value": 40}, ...]
        """
        return {
            "title": {"text": title, "left": "center"},
            "tooltip": {
                "trigger": "item",
                "formatter": "{b}: {c} ({d}%)",
            },
            "series": [
                {
                    "type": "pie",
                    "radius": ["0%", "60%"] if radius == "ring" else radius,
                    "center": ["50%", "55%"],
                    "data": data,
                    "label": {
                        "show": show_label,
                        "formatter": "{b}: {d}%",
                    },
                    "emphasis": {
                        "itemStyle": {
                            "shadowBlur": 10,
                            "shadowColor": "rgba(0,0,0,0.3)",
                        }
                    },
                }
            ],
        }
    
    @staticmethod
    def scatter_chart(
        data: List[List[float]],
        title: str = "散点图",
        x_name: str = "X",
        y_name: str = "Y",
    ) -> Dict:
        """散点图配置"""
        return {
            "title": {"text": title, "left": "center"},
            "tooltip": {
                "trigger": "item",
                "formatter": f"{x_name}: {{c0}}<br/>{y_name}: {{c1}}",
            },
            "xAxis": {"type": "value", "name": x_name},
            "yAxis": {"type": "value", "name": y_name},
            "series": [
                {
                    "type": "scatter",
                    "data": data,
                    "symbolSize": 10,
                    "itemStyle": {"opacity": 0.7},
                }
            ],
        }
    
    @staticmethod
    def gauge_chart(
        value: float,
        name: str = "指标",
        min_val: float = 0,
        max_val: float = 100,
        title: str = "仪表盘",
    ) -> Dict:
        """仪表盘配置"""
        return {
            "title": {"text": title, "left": "center"},
            "series": [
                {
                    "type": "gauge",
                    "center": ["50%", "60%"],
                    "radius": "80%",
                    "min": min_val,
                    "max": max_val,
                    "startAngle": 220,
                    "endAngle": -40,
                    "progress": {"show": True, "width": 15},
                    "axisLine": {
                        "lineStyle": {"width": 15},
                    },
                    "axisLabel": {
                        "distance": 25,
                        "fontSize": 12,
                    },
                    "detail": {
                        "valueAnimation": True,
                        "fontSize": 30,
                        "offsetCenter": [0, "40%"],
                    },
                    "data": [{"value": value, "name": name}],
                }
            ],
        }
    
    @staticmethod
    def save_config(config: Dict, file_path: str):
        """保存 ECharts 配置为 JSON 文件"""
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
    
    @staticmethod
    def to_html(config: Dict, title: str = "Chart") -> str:
        """生成 ECharts HTML 页面"""
        config_json = json.dumps(config, ensure_ascii=False)
        return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>{title}</title>
    <script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>
    <style>
        body {{ margin: 0; padding: 20px; }}
        #chart {{ width: 100%; height: 600px; }}
    </style>
</head>
<body>
    <div id="chart"></div>
    <script>
        var chart = echarts.init(document.getElementById('chart'));
        var option = {config_json};
        chart.setOption(option);
        window.addEventListener('resize', function() {{ chart.resize(); }});
    </script>
</body>
</html>"""
```

### Chart.js 配置生成器

```python
class ChartJSGenerator:
    """Chart.js 图表配置生成器"""
    
    @staticmethod
    def line_chart(
        labels: List[str],
        datasets: List[Dict],
        title: str = "折线图",
    ) -> Dict:
        """折线图配置"""
        chart_data = {
            "type": "line",
            "data": {
                "labels": labels,
                "datasets": [
                    {
                        "label": ds.get("name", ""),
                        "data": ds["data"],
                        "borderColor": ds.get("color", "#4BC0C0"),
                        "backgroundColor": ds.get("bgColor", "rgba(75,192,192,0.2)"),
                        "fill": ds.get("fill", True),
                        "tension": 0.3,
                        "pointRadius": 4,
                    }
                    for ds in datasets
                ],
            },
            "options": {
                "responsive": True,
                "plugins": {
                    "title": {"display": True, "text": title},
                    "legend": {"position": "bottom"},
                },
                "scales": {
                    "y": {"beginAtZero": True},
                },
            },
        }
        return chart_data
    
    @staticmethod
    def bar_chart(
        labels: List[str],
        datasets: List[Dict],
        title: str = "柱状图",
        horizontal: bool = False,
    ) -> Dict:
        return {
            "type": "bar" if not horizontal else "bar",
            "indexAxis": "y" if horizontal else "x",
            "data": {
                "labels": labels,
                "datasets": [
                    {
                        "label": ds.get("name", ""),
                        "data": ds["data"],
                        "backgroundColor": ds.get("color", "rgba(75,192,192,0.6)"),
                        "borderColor": ds.get("borderColor", "rgba(75,192,192,1)"),
                        "borderWidth": 1,
                    }
                    for ds in datasets
                ],
            },
            "options": {
                "responsive": True,
                "plugins": {
                    "title": {"display": True, "text": title},
                    "legend": {"position": "bottom"},
                },
                "scales": {
                    "y" if not horizontal else "x": {"beginAtZero": True},
                },
            },
        }
```

### Pandas 数据转 ECharts 配置

```python
import pandas as pd

def dataframe_to_echarts(
    df: pd.DataFrame,
    x_column: str,
    y_columns: Optional[List[str]] = None,
    chart_type: str = "line",
) -> Dict:
    """将 pandas DataFrame 转为 ECharts 配置
    
    Args:
        df: 数据框
        x_column: X 轴列名
        y_columns: Y 轴列名（默认所有数值列）
        chart_type: 图表类型 (line / bar / scatter)
    """
    if y_columns is None:
        y_columns = df.select_dtypes(include=["float64", "int64"]).columns.tolist()
        y_columns = [c for c in y_columns if c != x_column]
    
    x_data = df[x_column].tolist()
    series = []
    
    # 颜色方案
    colors = ["#5470C6", "#91CC75", "#FAC858", "#EE6666", "#73C0DE"]
    
    for i, col in enumerate(y_columns):
        series.append({
            "name": col,
            "type": chart_type,
            "data": df[col].tolist(),
            "itemStyle": {"color": colors[i % len(colors)]},
        })
    
    return EChartsGenerator.line_chart(x_data, series, title="数据可视化")


def group_by_to_chart(
    df: pd.DataFrame,
    group_column: str,
    value_column: str,
    agg_func: str = "sum",
    chart_type: str = "bar",
) -> Dict:
    """分组统计后生成图表"""
    grouped = df.groupby(group_column)[value_column].agg(agg_func).reset_index()
    grouped = grouped.sort_values(value_column, ascending=False)
    
    return dataframe_to_echarts(
        grouped, group_column, [value_column], chart_type
    )
```

### 多图表仪表板

```python
def create_dashboard(
    charts: List[Dict],
    grid_size: tuple = (2, 2),
    title: str = "数据仪表板",
) -> str:
    """创建多图表仪表板 HTML
    
    Args:
        charts: [
            {"title": "收入趋势", "config": {...}, "type": "line"},
            ...
        ]
        grid_size: (行数, 列数)
    """
    rows, cols = grid_size
    chart_html = ""
    
    for i, chart in enumerate(charts):
        config_json = json.dumps(chart["config"], ensure_ascii=False)
        chart_html += f"""
    <div class="chart-card">
        <h3>{chart['title']}</h3>
        <div id="chart_{i}" style="width:100%;height:300px;"></div>
    </div>
    <script>
        var chart_{i} = echarts.init(document.getElementById('chart_{i}'));
        chart_{i}.setOption({config_json});
    </script>
"""
    
    return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>{title}</title>
    <script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ background: #f5f5f5; padding: 20px; font-family: Arial, sans-serif; }}
        h1 {{ text-align: center; margin-bottom: 20px; }}
        .dashboard {{ display: grid; grid-template-columns: repeat({cols}, 1fr); gap: 20px; }}
        .chart-card {{ background: #fff; border-radius: 8px; padding: 15px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }}
        .chart-card h3 {{ margin-bottom: 10px; font-size: 16px; color: #333; }}
    </style>
</head>
<body>
    <h1>{title}</h1>
    <div class="dashboard">
{chart_html}
    </div>
</body>
</html>"""
```

## 示例场景

### 场景 1：销售数据图表

```python
# 从 CSV 读取数据生成 ECharts 配置
df = pd.read_csv("sales.csv")

# 月度趋势折线图
monthly = df.groupby("month")["revenue"].sum().reset_index()
config = dataframe_to_echarts(monthly, "month", ["revenue"], "line")
EChartsGenerator.save_config(config, "monthly_trend.json")

# 产品占比饼图
product_sum = df.groupby("product")["revenue"].sum().sort_values(ascending=False)
pie_data = [
    {"name": name, "value": round(val)}
    for name, val in product_sum.head(5).items()
]
pie_config = EChartsGenerator.pie_chart(pie_data, title="Top 5 产品收入占比")
EChartsGenerator.save_config(pie_config, "product_pie.json")
```

### 场景 2：生成 HTML 报告

```python
# 生成包含多个图表的 HTML 报告
charts = [
    {
        "title": "用户增长趋势",
        "config": EChartsGenerator.line_chart(
            ["1月","2月","3月","4月"],
            [{"name": "新增用户", "data": [120, 200, 150, 280]}]
        ),
    },
    {
        "title": "技术栈分布",
        "config": EChartsGenerator.pie_chart([
            {"name": "Python", "value": 40},
            {"name": "JavaScript", "value": 30},
            {"name": "Go", "value": 20},
        ]),
    },
]

html = create_dashboard(charts, grid_size=(1, 2), title="月度报告")
with open("report.html", "w", encoding="utf-8") as f:
    f.write(html)
print("报告已生成: report.html")
```

### 场景 3：实时监控图表

```python
# 生成实时监控仪表盘 HTML
def create_monitor_html(cpu_series: List[str], mem_series: List[str],
                        labels: List[str]) -> str:
    """创建实时监控图表"""
    cpu_config = EChartsGenerator.line_chart(
        labels,
        [{"name": "CPU", "data": cpu_series}],
        "CPU 使用率",
    )
    mem_config = EChartsGenerator.line_chart(
        labels,
        [{"name": "Memory", "data": mem_series}],
        "内存使用率",
    )
    
    return create_dashboard(
        [
            {"title": "CPU 监控", "config": cpu_config},
            {"title": "内存监控", "config": mem_config},
        ],
        grid_size=(2, 1),
        title="服务器监控面板",
    )
```

## 常用图表类型映射

| 数据类型 | 推荐图表 | ECharts type | Chart.js type |
|---------|---------|-------------|---------------|
| 时间序列趋势 | 折线图 | `line` | `line` |
| 分类对比 | 柱状图 | `bar` | `bar` |
| 占比分布 | 饼图 | `pie` | `doughnut`/`pie` |
| 数值分布 | 散点图 | `scatter` | `scatter` |
| 相关性 | 热力图 | `heatmap` | N/A |
| 多维指标 | 雷达图 | `radar` | `radar` |
| 进度/指标 | 仪表盘 | `gauge` | N/A |
| 层级数据 | 树图 | `treemap` | N/A |
| 流向 | 桑基图 | `sankey` | N/A |
| 地理 | 地图 | `map` | N/A |

## 常见问题

| 问题 | 解决方案 |
|------|---------|
| 中文显示问题 | ECharts 默认支持中文，Chart.js 需要加载中文字体 |
| 图表渲染空白 | 确保容器有明确高度：`div#chart { height: 500px; }` |
| 大数据量卡顿 | 使用 `sampling` 或 `large` 模式，或分页加载 |
| 自适应大小 | 监听 `window.resize` 调用 `chart.resize()` |
| 颜色搭配 | 使用官方主题或 `echarts.registerTheme()` |