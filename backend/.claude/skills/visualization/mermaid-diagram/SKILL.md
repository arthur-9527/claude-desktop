---
id: visualization-mermaid-diagram
name: "Mermaid Diagram"
en_name: "Mermaid Diagram"
emoji: 📊
description: "Mermaid 图表生成：流程图、时序图、甘特图、类图、ER 图、状态图等 DSL 语法与模板"
category: visualization
tags: ["visualization", "mermaid", "diagram", "flowchart", "uml"]
---

## 功能概述

使用 Mermaid DSL 语法生成各种图表，提供常见图表类型的模板和 Python 生成脚本。

## 支持的图表类型

| 图表类型 | 说明 | 适用场景 |
|---------|------|---------|
| 流程图 (Flowchart) | 有向/无向流程图 | 业务流程、算法逻辑 |
| 时序图 (Sequence) | 交互时序 | API 调用流程、消息传递 |
| 甘特图 (Gantt) | 时间线/进度 | 项目管理、排期规划 |
| 类图 (Class) | 类关系 | 架构设计、ORM 模型 |
| ER 图 (ER) | 实体关系 | 数据库设计 |
| 状态图 (State) | 状态机 | 工作流、状态转换 |
| 饼图 (Pie) | 占比分布 | 数据占比展示 |
| 象限图 (Quadrant) | 四象限 | SWOT 分析、优先级矩阵 |
| 用户旅程 (Journey) | 用户体验流程 | 用户故事、体验设计 |
| Git 图 (Git) | Git 分支 | 版本控制可视化 |

## 推荐工具

```bash
# 1. mermaid-cli (Node.js) - 将 mermaid 转为 png/svg/pdf
#    npm install -g @mermaid-js/mermaid-cli
#    mmdc -i diagram.mmd -o diagram.png

# 2. mermaid-py (Python) - 用 Python 生成 mermaid
#    pip install mermaid-py

# 3. online editor - https://mermaid.live
```

## 使用方式

### 流程图

```mermaid
graph TD
    A[开始] --> B{是否有权限?}
    B -->|是| C[执行操作]
    B -->|否| D[拒绝访问]
    C --> E[记录日志]
    D --> E
    E --> F[结束]
```

```
# 语法模板
graph TD
    A[开始] --> B{判断条件}
    B -->|条件1| C[分支1]
    B -->|条件2| D[分支2]
    
# 节点形状
    A[方框]          # 普通节点
    B(圆角方框)      # 圆角
    C{菱形}          # 判断
    D((圆形))        # 开始/结束
    E>不对称]        # 输入/输出
    F[/平行四边形/]  # 输入
    G[\平行四边形\]  # 输出
```

### 时序图

```mermaid
sequenceDiagram
    participant U as 用户
    participant F as 前端
    participant B as 后端
    participant DB as 数据库
    
    U->>F: 点击登录
    F->>B: POST /api/login
    B->>DB: 查询用户信息
    DB-->>B: 返回用户数据
    B-->>F: 返回 Token
    F-->>U: 登录成功
    
    Note over F,B: 自动刷新 Token
    B->>B: 验证 Token 有效期
```

```
# 语法模板
sequenceDiagram
    participant A as 参与者A
    participant B as 参与者B
    
    A->>B: 同步消息（实线箭头）
    A-->>B: 异步消息（虚线箭头）
    A->>+B: 激活参与者
    B-->>-A: 释放参与者
    Note over A,B: 备注信息
    loop 循环条件
        A->>B: 重复操作
    end
    alt 条件1
        A->>B: 分支1
    else 条件2
        A->>B: 分支2
    end
```

### 甘特图

```mermaid
gantt
    title 项目开发计划
    dateFormat  YYYY-MM-DD
    axisFormat  %m/%d
    
    section 需求阶段
    需求分析           :a1, 2024-01-01, 7d
    原型设计           :a2, after a1, 5d
    
    section 开发阶段
    后端开发           :b1, after a2, 14d
    前端开发           :b2, after a2, 14d
    联调测试           :b3, after b1, 7d
    
    section 上线阶段
    压力测试           :c1, after b3, 3d
    正式上线           :milestone, after c1, 0d
```

```
# 语法模板
gantt
    title 项目标题
    dateFormat  YYYY-MM-DD
    axisFormat  %m/%d
    
    section 分类名
    任务1           :id1, 2024-01-01, 10d
    任务2           :id2, after id1, 5d
    里程碑          :milestone, after id2, 0d
    
# 常用参数
    :任务ID, 开始日期, 持续时间
    :任务ID, 开始日期, 结束日期
    :crit, 关键路径（高亮）
    :active, 进行中
    :done, 已完成
```

### 类图

```mermaid
classDiagram
    class User {
        +int id
        +String name
        +String email
        +login() bool
        +getProfile() Profile
        -hashPassword() void
    }
    
    class Order {
        +int id
        +float amount
        +String status
        +calculateTotal() float
        +confirm() bool
    }
    
    User "1" --> "*" Order : has
    User ..> PaymentGateway : depends
```

```
# 语法模板
classDiagram
    class 类名 {
        +公有属性
        -私有属性
        #保护属性
        +公有方法() returnType
        -私有方法() returnType
    }
    
    类1 --|> 类2   # 继承
    类1 --> 类2    # 关联
    类1 -->* 类2   # 聚合
    类1 -->* 类2   # 组合
    类1 ..> 类2    # 依赖
    类1 ..|> 类2   # 实现接口
```

### ER 图

```mermaid
erDiagram
    CUSTOMER ||--o{ ORDER : "下单"
    ORDER ||--|{ ORDER_ITEM : "包含"
    PRODUCT ||--o{ ORDER_ITEM : "关联"
    CUSTOMER {
        int id PK
        string name
        string email
        datetime created_at
    }
    ORDER {
        int id PK
        int customer_id FK
        float total_amount
        string status
        datetime created_at
    }
    ORDER_ITEM {
        int id PK
        int order_id FK
        int product_id FK
        int quantity
        float price
    }
```

### 状态图

```mermaid
stateDiagram-v2
    [*] --> 待审核
    待审核 --> 审核中 : 提交
    审核中 --> 已通过 : 批准
    审核中 --> 已驳回 : 拒绝
    已驳回 --> 待审核 : 重新提交
    已通过 --> [*]
    
    state 审核中 {
        [*] --> 初审
        初审 --> 终审
        终审 --> [*]
    }
```

### 饼图

```mermaid
pie title 技术栈占比
    "Python" : 40
    "JavaScript" : 30
    "Go" : 15
    "Rust" : 10
    "其他" : 5
```

## Python 生成 Mermaid

```python
from typing import List, Dict, Optional

class MermaidGenerator:
    """Mermaid 图表生成器"""
    
    @staticmethod
    def flowchart(nodes: List[str], edges: List[str], direction: str = "TD") -> str:
        """生成流程图
        
        Args:
            nodes: ["A[开始]", "B{判断}", "C[结束]"]
            edges: ["A --> B", "B -->|是| C"]
            direction: TD(上下) / LR(左右)
        """
        lines = [f"graph {direction}"]
        for node in nodes:
            lines.append(f"    {node}")
        for edge in edges:
            lines.append(f"    {edge}")
        return "\n".join(lines)
    
    @staticmethod
    def sequence(participants: List[str], interactions: List[str]) -> str:
        """生成时序图"""
        lines = ["sequenceDiagram"]
        for p in participants:
            lines.append(f"    participant {p}")
        for i in interactions:
            lines.append(f"    {i}")
        return "\n".join(lines)
    
    @staticmethod
    def gantt(title: str, sections: Dict[str, List[Dict]]) -> str:
        """生成甘特图
        
        Args:
            sections: {
                "需求阶段": [
                    {"id": "a1", "name": "需求分析", "start": "2024-01-01", "duration": "7d"},
                ]
            }
        """
        lines = [
            "gantt",
            f"    title {title}",
            '    dateFormat  YYYY-MM-DD',
            '    axisFormat  %m/%d',
            "",
        ]
        for section_name, tasks in sections.items():
            lines.append(f"    section {section_name}")
            for task in tasks:
                line = f"    {task['name']}           :{task['id']}, {task['start']}, {task['duration']}"
                if task.get("crit"):
                    line += ", crit"
                lines.append(line)
            lines.append("")
        return "\n".join(lines)
    
    @staticmethod
    def class_diagram(classes: List[Dict]) -> str:
        """生成类图
        
        Args:
            classes: [
                {"name": "User", "attrs": [("+id", "int"), ...], "methods": [("+login()", "bool")]},
            ]
        """
        lines = ["classDiagram"]
        for cls in classes:
            lines.append(f"    class {cls['name']} {{")
            for attr_type, attr_name in cls.get("attrs", []):
                lines.append(f"        {attr_type} {attr_name}")
            for method_name, return_type in cls.get("methods", []):
                lines.append(f"        {method_name} {return_type}")
            lines.append("    }")
            lines.append("")
        return "\n".join(lines)
    
    @staticmethod
    def save_to_file(mermaid_code: str, file_path: str):
        """保存 mermaid 代码到文件 (.mmd)"""
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(mermaid_code)
    
    @staticmethod
    def to_html(mermaid_code: str, title: str = "Mermaid Diagram") -> str:
        """生成可渲染的 HTML 页面"""
        import html
        escaped = html.escape(mermaid_code)
        
        return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>{title}</title>
    <script src="https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js"></script>
    <script>
        mermaid.initialize({{startOnLoad:true, theme:'default'}});
    </script>
</head>
<body>
    <div class="mermaid">
{escaped}
    </div>
</body>
</html>"""
```

## 示例场景

### 场景 1：API 文档时序图

```python
# 生成 API 调用流程时序图
gen = MermaidGenerator()

participants = ["U as 用户", "F as 前端", "B as 后端", "DB as 数据库"]
interactions = [
    "U->>F: 搜索商品",
    "F->>B: GET /api/products?q=xxx",
    "B->>DB: SELECT * FROM products",
    "DB-->>B: 返回结果",
    "B-->>F: JSON 响应",
    "F-->>U: 展示商品列表",
]

mermaid_code = gen.sequence(participants, interactions)
gen.save_to_file(mermaid_code, "api_flow.mmd")
```

### 场景 2：项目计划甘特图

```python
# 从 Excel/CSV 读取项目计划生成甘特图
import pandas as pd

df = pd.read_csv("project_plan.csv")
sections = {}

for _, row in df.iterrows():
    sec = row["section"]
    if sec not in sections:
        sections[sec] = []
    sections[sec].append({
        "id": row["id"],
        "name": row["task"],
        "start": row["start_date"],
        "duration": row["duration"],
        "crit": row.get("is_critical", False),
    })

gen = MermaidGenerator()
mermaid_code = gen.gantt("项目开发计划", sections)
gen.save_to_file(mermaid_code, "project_plan.mmd")
```

### 场景 3：渲染为 HTML 报告

```python
# 生成包含多个图表的 HTML 报告
flowchart_code = """
graph LR
    A[输入] --> B[处理]
    B --> C[输出]
"""

sequence_code = """
sequenceDiagram
    A->>B: Hello
    B-->>A: World
"""

html_parts = []
for title, code in [("流程图", flowchart_code), ("时序图", sequence_code)]:
    html_parts.append(f"<h2>{title}</h2>")
    html_parts.append(MermaidGenerator.to_html(code, title))

report_html = "\n".join(html_parts)
with open("report.html", "w", encoding="utf-8") as f:
    f.write(report_html)
```

## Mermaid 渲染方式

| 方式 | 命令/工具 | 输出格式 |
|------|-----------|---------|
| CLI | `mmdc -i input.mmd -o output.png` | PNG/SVG/PDF |
| VS Code | Markdown Preview Mermaid Support 插件 | 实时预览 |
| Python | `mermaid-py` 或自定义 HTML | HTML/PNG |
| CDN | `<script src="https://cdn.jsdelivr.net/npm/mermaid/dist/mermaid.min.js">` | 浏览器渲染 |
| GitHub | Markdown 中直接使用 ```mermaid 代码块 | 自动渲染 |
| Live Editor | https://mermaid.live | 在线编辑 |

## 常见问题

| 问题 | 解决方案 |
|------|---------|
| 中文显示乱码 | 确保文件使用 UTF-8 编码，指定字体 `gantt axisFormat %m/%d` |
| 图表太大 | 在 Markdown 中使用 `%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '12px'}}}%%` 调整 |
| 箭头交叉 | 使用 `graph LR` 方向，或调整节点顺序 |
| CLI 渲染失败 | 安装 Puppeteer: `PUPPETEER_SKIP_DOWNLOAD=false mmdc -i input.mmd` |
| 不支持中文标签 | 某些 CLI 版本需要安装中文字体 |