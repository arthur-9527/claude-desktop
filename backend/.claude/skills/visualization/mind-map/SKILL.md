---
id: visualization-mind-map
name: "Mind Map"
en_name: "Mind Map"
emoji: 🧠
description: "思维导图生成：Markdown/JSON 转思维导图，支持 Markmap、Kroki、XMind 等格式"
category: visualization
tags: ["visualization", "mindmap", "mind-map", "markmap", "thinking"]
---

## 功能概述

将结构化数据（Markdown 标题、JSON 树）转换为思维导图，支持 markmap 渲染、多种格式导出。

## 支持的生成方式

| 方式 | 说明 | 输出 |
|------|------|------|
| Markdown → Mind Map | Markdown 标题层级自动转思维导图 | HTML (markmap) |
| JSON → Mind Map | JSON 嵌套结构转思维导图 | HTML / SVG |
| Python 生成 | 使用 Python 生成思维导图数据 | HTML / XMind |
| Kroki API | 远程 API 生成思维导图图片 | PNG / SVG |
| XMind 格式 | 生成 .xmind 文件 | XMind 文件 |

## 推荐工具

```bash
# 1. markmap (Node.js) - Markdown 转思维导图
#    npm install -g markmap-cli
#    markmap input.md -o output.html

# 2. markmap-lib (Python) - Python 生成 markmap HTML
#    pip install markmap-lib

# 3. kroki - 远程生成图表图片
#    https://kroki.io
```

## 使用方式

### Markdown 转思维导图 (markmap)

markmap 是目前最推荐的方案。它使用 Markdown 的标题层级自动生成思维导图。

```markdown
# 项目概览
## 技术栈
### 后端
- Python
- FastAPI
- PostgreSQL
### 前端
- React
- TypeScript
- Tailwind
## 时间线
### Q1 开发
### Q2 测试
### Q3 上线
## 团队
- 3 名后端
- 2 名前端
- 1 名 PM
```

```bash
# 将以上 Markdown 转为思维导图 HTML
markmap input.md -o mindmap.html

# 查看输出
# 浏览器打开 mindmap.html 即可看到交互式思维导图
```

### Python 生成思维导图

```python
from typing import Dict, Any, List, Optional
import json

class MindMapGenerator:
    """思维导图生成器"""
    
    @staticmethod
    def from_markdown(markdown_text: str, title: str = "思维导图") -> str:
        """Markdown 文本转思维导图 HTML（使用 markmap）"""
        import html as html_mod
        escaped_md = html_mod.escape(markdown_text)
        
        return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>{title}</title>
    <style>
        body {{ margin: 0; overflow: hidden; }}
        #mindmap {{ width: 100vw; height: 100vh; }}
    </style>
</head>
<body>
    <svg id="mindmap" style="width:100%;height:100vh;"></svg>
    <script src="https://cdn.jsdelivr.net/npm/markmap-autoloader"></script>
    <script type="text/template" id="mm-content">
{escaped_md}
    </script>
    <script>
        document.addEventListener('DOMContentLoaded', function() {{
            const content = document.getElementById('mm-content').innerHTML;
            document.getElementById('mindmap').innerHTML = '<div class="markmap">' + content + '</div>';
        }});
    </script>
</body>
</html>"""
    
    @staticmethod
    def from_json(data: Dict, title: str = "思维导图") -> str:
        """JSON 嵌套结构转思维导图
        
        输入格式:
        {
            "name": "根节点",
            "children": [
                {"name": "子节点1", "children": [...]},
                {"name": "子节点2"}
            ]
        }
        """
        # 先转为 Markdown 标题格式
        md_lines = []
        
        def build_md(node: Dict, level: int = 0):
            prefix = "#" * (level + 1)
            md_lines.append(f"{prefix} {node['name']}")
            children = node.get("children", [])
            if not children and level > 0:
                # 叶子节点，添加注释
                pass
            for child in children:
                build_md(child, level + 1)
        
        build_md(data)
        markdown = "\n".join(md_lines)
        return MindMapGenerator.from_markdown(markdown, title)
    
    @staticmethod
    def from_pandas(df, name_column: str, parent_column: Optional[str] = None,
                    value_column: Optional[str] = None) -> str:
        """DataFrame 转思维导图
        
        两种模式:
        1. 父子模式: 指定 name_column + parent_column
        2. 层级模式: 多层嵌套列 (如 ["品类", "品牌", "型号"])
        """
        import pandas as pd
        
        if parent_column:
            # 父子模式 - 构建树
            return MindMapGenerator._from_parent_child(
                df, name_column, parent_column, value_column
            )
        else:
            # 层级模式 - 按顺序嵌套
            group_cols = [c for c in df.columns if c != value_column]
            if len(group_cols) < 2:
                raise ValueError("需要至少 2 列构建层级")
            
            return MindMapGenerator._from_hierarchy(
                df, group_cols, value_column
            )
    
    @staticmethod
    def _from_parent_child(df, name_col: str, parent_col: str,
                           value_col: Optional[str] = None) -> str:
        """父子模式转思维导图"""
        # 找到根节点
        all_names = set(df[name_col])
        referenced = set(df[parent_col].dropna())
        roots = all_names - referenced
        
        # 构建树
        def build_node(name: str) -> Dict:
            children_df = df[df[parent_col] == name]
            node = {"name": name}
            if value_col:
                val = df[df[name_col] == name][value_col].values
                if len(val) > 0:
                    node["name"] = f"{name} ({val[0]})"
            
            children = [build_node(row[name_col]) for _, row in children_df.iterrows()]
            if children:
                node["children"] = children
            return node
        
        tree = {
            "name": "根节点",
            "children": [build_node(root) for root in sorted(roots)]
        }
        
        return MindMapGenerator.from_json(tree)
    
    @staticmethod
    def _from_hierarchy(df: 'pd.DataFrame', group_cols: List[str],
                        value_col: Optional[str] = None) -> str:
        """层级模式转思维导图"""
        def build_level(data, depth: int = 0) -> List[Dict]:
            if depth >= len(group_cols):
                return []
            
            col = group_cols[depth]
            nodes = []
            
            for name, group in data.groupby(col):
                node = {"name": str(name)}
                
                if depth == len(group_cols) - 1 and value_col:
                    total = group[value_col].sum()
                    node["name"] = f"{name} ({total})"
                
                children = build_level(group, depth + 1)
                if children:
                    node["children"] = children
                
                nodes.append(node)
            
            return nodes
        
        tree = {
            "name": "数据概览",
            "children": build_level(df),
        }
        
        return MindMapGenerator.from_json(tree)
    
    @staticmethod
    def save_html(html_content: str, file_path: str):
        """保存思维导图 HTML"""
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(html_content)
        print(f"思维导图已保存: {file_path}")
```

### Kroki API 生成

Kroki 是一个将文本描述转为图表的在线 API 服务。

```python
import requests
import urllib.parse
import base64
import zlib

def generate_via_kroki(diagram_text: str, diagram_type: str = "mindmap",
                       output_format: str = "svg") -> bytes:
    """通过 Kroki API 生成思维导图图片
    
    Args:
        diagram_text: 思维导图文本
        diagram_type: 图表类型 (mindmap / markmap / plantuml)
        output_format: 输出格式 (svg / png / pdf)
    
    Returns:
        图片二进制数据
    """
    # Kroki 接受压缩后的文本
    compressed = zlib.compress(diagram_text.encode())
    encoded = base64.urlsafe_b64encode(compressed).decode()
    
    url = f"https://kroki.io/{diagram_type}/{output_format}/{encoded}"
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    return response.content


# Kroki Mindmap 语法示例
kroki_mindmap_text = """
+ 项目概览
++ 技术栈
+++ 后端
++++ Python
++++ FastAPI
++++ PostgreSQL
+++ 前端
++++ React
++++ TypeScript
+++ DevOps
++++ Docker
++++ CI/CD
++ 时间线
+++ Q1 开发阶段
+++ Q2 测试阶段
+++ Q3 上线阶段
++ 团队规模
+++ 6 名工程师
+++ 1 名 PM
"""
```

### 思维导图数据转换

```python
def dict_to_mindmap(data: Dict, max_depth: int = 10) -> str:
    """Python 字典/列表转思维导图文本
    
    Args:
        data: 嵌套字典/列表
        max_depth: 最大深度
    """
    lines = []
    
    def process(value, depth=0):
        if depth > max_depth:
            return
        
        indent = "+ " if depth == 0 else "+" + "+" * depth + " "
        
        if isinstance(value, dict):
            for key, val in value.items():
                lines.append(f"{indent}{key}")
                process(val, depth + 1)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, (dict, list)):
                    process(item, depth)
                else:
                    lines.append(f"{indent}{item}")
        else:
            lines.append(f"{indent}{value}")
    
    process(data)
    return "\n".join(lines)


def markmap_to_markdown(tree: Dict) -> str:
    """树形 JSON 转 markmap 兼容的 Markdown"""
    lines = []
    
    def build(node: Dict, level: int = 1):
        prefix = "#" * level
        lines.append(f"{prefix} {node.get('name', '')}")
        
        # 添加叶子节点的备注
        notes = node.get("note", "")
        if notes:
            lines.append(f"   > {notes}")
        
        for child in node.get("children", []):
            build(child, level + 1)
    
    build(tree)
    return "\n".join(lines)
```

### 导出为 XMind 格式

```python
def export_to_xmind(data: Dict, output_path: str):
    """导出为 XMind 格式（需要 xmind-sdk）
    
    pip install xmind
    """
    import xmind
    
    workbook = xmind.Workbook()
    sheet = workbook.getPrimarySheet()
    root = sheet.getRootTopic()
    root.setTitle(data.get("name", "思维导图"))
    
    def add_children(parent_topic, children: List[Dict]):
        for child in children:
            topic = parent_topic.addSubTopic()
            topic.setTitle(child.get("name", ""))
            if "children" in child:
                add_children(topic, child["children"])
    
    add_children(root, data.get("children", []))
    xmind.save(workbook, output_path)
    print(f"XMind 文件已保存: {output_path}")
```

## 示例场景

### 场景 1：项目架构思维导图

```python
# 从字典生成项目架构思维导图
project_tree = {
    "name": "电商平台架构",
    "children": [
        {
            "name": "前端 (React)",
            "children": [
                {"name": "用户端 - C端"},
                {"name": "管理后台"},
                {"name": "移动端 H5"},
            ],
        },
        {
            "name": "后端 (FastAPI)",
            "children": [
                {"name": "用户服务"},
                {"name": "订单服务"},
                {"name": "支付服务"},
                {"name": "商品服务"},
            ],
        },
        {
            "name": "数据层",
            "children": [
                {"name": "PostgreSQL"},
                {"name": "Redis"},
                {"name": "Elasticsearch"},
            ],
        },
    ],
}

# 生成思维导图 HTML
html = MindMapGenerator.from_json(project_tree, "电商平台架构")
MindMapGenerator.save_html(html, "architecture.html")
```

### 场景 2：CSV 数据转思维导图

```python
import pandas as pd

# 读取组织结构 CSV
df = pd.read_csv("org_chart.csv")
# CSV 格式: department, team, member, role
# 例: 技术部, 后端组, 张三, 高级工程师

# 转为层级思维导图
html = MindMapGenerator.from_pandas(
    df,
    group_cols=["department", "team", "member"],
    value_column=None,
)
MindMapGenerator.save_html(html, "organization.html")
```

### 场景 3：批量导出为图片

```python
# 将思维导图输出为 PNG 图片（需要安装 puppeteer）
def mindmap_to_png(markdown_path: str, output_path: str = "output.png"):
    """Markdown 转思维导图 PNG"""
    import subprocess
    result = subprocess.run([
        "npx", "markmap", markdown_path,
        "-o", "temp.html",
    ], capture_output=True, text=True)
    
    if result.returncode == 0:
        # 使用 Puppeteer 截图
        subprocess.run([
            "npx", "puppeteer", "screenshot",
            "--url", "temp.html",
            "--output", output_path,
            "--fullPage",
        ])
        print(f"PNG 已生成: {output_path}")
```

## 推荐工具对比

| 工具 | 输入格式 | 输出格式 | 适用场景 |
|------|---------|---------|---------|
| **markmap** | Markdown | HTML/SVG | 最推荐，交互式，开源 |
| **Kroki** | 文本 DSL | PNG/SVG/PDF | 远程生成，无需安装 |
| **XMind** | 自有格式 | .xmind | 专业思维导图工具 |
| **MindMap** | 文本 | 图片 | 简单快速 |
| **Mermaid** | 文本 | SVG/PNG | 与 Mermaid 生态集成 |

## 常见问题

| 问题 | 解决方案 |
|------|---------|
| markmap 不显示 | 检查网络（需加载 CDN），或离线使用 `markmap-cli` |
| 中文乱码 | 确保 Markdown 文件为 UTF-8 编码 |
| 节点过多 | 限制显示深度，或折叠子节点 |
| 导出 PNG 模糊 | 使用高分辨率参数，或导出 SVG |
| 浏览器兼容 | 使用最新 Chrome/Firefox/Edge |