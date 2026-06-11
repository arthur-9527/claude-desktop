---
id: data-json-transform
name: "JSON Transformer"
en_name: "JSON Transformer"
emoji: 🔄
description: "JSON 数据转换：查询/过滤、Schema 验证、格式转换、路径提取、合并拆分"
category: data
tags: ["data", "json", "transform", "schema", "validation"]
---

## 功能概述

处理 JSON 数据的查询、转换、验证和格式化，支持 JSONPath 查询、Schema 校验和多格式互转。

## 支持的操作

| 操作 | 说明 | 依赖库 |
|------|------|--------|
| JSONPath 查询 | 用路径表达式提取 JSON 数据 | jsonpath-ng / jsonpath |
| Schema 验证 | 校验 JSON 数据结构符合 Schema | jsonschema |
| 格式美化 | JSON 格式化/压缩/排序 | json (内置) |
| 扁平化 | 嵌套 JSON 转为扁平键值对 | pandas.json_normalize / flatten |
| 逆向嵌套 | 扁平数据恢复为嵌套结构 | 自定义工具函数 |
| 过滤/映射 | 条件过滤和字段映射转换 | jmespath / json |
| 合并 | 合并多个 JSON 对象/数组 | json (内置) |
| 差异比较 | 比较两个 JSON 的差异 | deepdiff |
| 流式读取 | 逐行读取 JSON Lines (.jsonl) | json (内置) |
| 格式转换 | JSON ↔ YAML / TOML / CSV | PyYAML / toml / pandas |

## 推荐 Python 库

```python
# 1. json - 内置 JSON 处理
import json

# 2. jsonpath-ng - JSONPath 查询
#    pip install jsonpath-ng
from jsonpath_ng import parse as jsonpath_parse

# 3. jmespath - JMESPath 查询（AWS 风格）
#    pip install jmespath
import jmespath

# 4. jsonschema - Schema 验证
#    pip install jsonschema
from jsonschema import validate, ValidationError

# 5. deepdiff - 深度比较
#    pip install deepdiff
from deepdiff import DeepDiff

# 6. PyYAML - YAML 支持
#    pip install pyyaml
import yaml
```

## 使用方式

### JSON 转换工具集

```python
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
from jsonpath_ng import parse as jsonpath_parse

class JSONTransformer:
    """JSON 数据转换工具集"""
    
    @staticmethod
    def read(file_path: str, encoding: str = "utf-8") -> Any:
        """读取 JSON 文件"""
        return json.loads(Path(file_path).read_text(encoding=encoding))
    
    @staticmethod
    def write(data: Any, file_path: str, pretty: bool = True, encoding: str = "utf-8"):
        """写入 JSON 文件"""
        kwargs = {"ensure_ascii": False, "indent": 2} if pretty else {}
        Path(file_path).write_text(
            json.dumps(data, **kwargs), encoding=encoding
        )
    
    @staticmethod
    def query(data: Any, jsonpath_expr: str) -> List[Any]:
        """JSONPath 查询
        
        Args:
            data: JSON 数据
            jsonpath_expr: JSONPath 表达式，如 "$.store.book[*].author"
        
        Returns:
            匹配结果列表
        """
        expr = jsonpath_parse(jsonpath_expr)
        return [match.value for match in expr.find(data)]
    
    @staticmethod
    def flatten(data: Dict, parent_key: str = "", sep: str = ".") -> Dict:
        """扁平化嵌套 JSON
        
        Args:
            data: 嵌套 JSON 对象
            parent_key: 父键前缀
            sep: 分隔符
        
        Returns:
            扁平化后的键值对
        """
        items = []
        for k, v in data.items():
            new_key = f"{parent_key}{sep}{k}" if parent_key else k
            if isinstance(v, dict):
                items.extend(JSONTransformer.flatten(v, new_key, sep=sep).items())
            elif isinstance(v, list):
                for i, item in enumerate(v):
                    if isinstance(item, (dict, list)):
                        items.extend(
                            JSONTransformer.flatten(
                                item, f"{new_key}{sep}{i}", sep=sep
                            ).items()
                        )
                    else:
                        items.append((f"{new_key}{sep}{i}", item))
            else:
                items.append((new_key, v))
        return dict(items)
    
    @staticmethod
    def unflatten(data: Dict, sep: str = ".") -> Dict:
        """逆向扁平化（将扁平键值对恢复为嵌套结构）"""
        result = {}
        for key, value in data.items():
            parts = key.split(sep)
            current = result
            for part in parts[:-1]:
                if part.isdigit():
                    part = int(part)
                    if not isinstance(current, list):
                        current = []
                    while len(current) <= part:
                        current.append({})
                    current = current[part]
                else:
                    if part not in current:
                        current[part] = {}
                    current = current[part]
            
            last_part = parts[-1]
            if last_part.isdigit():
                if not isinstance(current, list):
                    current = []
                while len(current) <= int(last_part):
                    current.append(None)
                current[int(last_part)] = value
            else:
                current[last_part] = value
        
        return result
    
    @staticmethod
    def filter_by_path(data: Any, paths: List[str]) -> Dict:
        """按 JSONPath 列表过滤，仅保留指定路径的值"""
        result = {}
        for path in paths:
            values = JSONTransformer.query(data, path)
            if values:
                result[path] = values[0] if len(values) == 1 else values
        return result
    
    @staticmethod
    def transform_keys(data: Any, key_map: Dict[str, str], inplace: bool = False) -> Any:
        """批量重命名键
        
        Args:
            data: JSON 数据
            key_map: 旧键 → 新键映射，如 {"old_name": "new_name"}
            inplace: 是否原地修改
        
        Returns:
            转换后的数据
        """
        if isinstance(data, dict):
            result = data if inplace else {}
            for k, v in data.items():
                new_key = key_map.get(k, k)
                result[new_key] = JSONTransformer.transform_keys(v, key_map, inplace)
            return result
        elif isinstance(data, list):
            return [
                JSONTransformer.transform_keys(item, key_map, inplace)
                for item in data
            ]
        return data
```

### Schema 验证

```python
from jsonschema import validate, ValidationError, Draft7Validator

def validate_json_schema(
    data: Any,
    schema: Dict,
) -> Dict:
    """验证 JSON 数据是否符合 Schema
    
    Args:
        data: JSON 数据
        schema: JSON Schema 定义
    
    Returns:
        验证结果
    """
    validator = Draft7Validator(schema)
    errors = list(validator.iter_errors(data))
    
    if not errors:
        return {"valid": True, "errors": []}
    
    return {
        "valid": False,
        "errors": [
            {
                "path": list(e.absolute_path),
                "message": e.message,
                "schema_path": list(e.absolute_schema_path),
            }
            for e in errors
        ],
    }


# 使用例
SCHEMA_EXAMPLE = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "type": "object",
    "required": ["name", "email", "age"],
    "properties": {
        "name": {"type": "string", "minLength": 1},
        "email": {"type": "string", "format": "email"},
        "age": {"type": "integer", "minimum": 0, "maximum": 150},
        "tags": {
            "type": "array",
            "items": {"type": "string"},
            "uniqueItems": True,
        },
    },
}
```

### JSON Lines 处理

```python
def read_jsonl(file_path: str) -> List[Dict]:
    """读取 JSON Lines 文件（每行一个 JSON 对象）"""
    data = []
    with open(file_path, "r", encoding="utf-8") as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if line:
                try:
                    data.append(json.loads(line))
                except json.JSONDecodeError as e:
                    print(f"第 {line_num} 行解析错误: {e}")
    return data

def write_jsonl(data: List[Dict], file_path: str):
    """写入 JSON Lines 文件"""
    with open(file_path, "w", encoding="utf-8") as f:
        for item in data:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

def stream_jsonl(file_path: str, chunk_size: int = 1000):
    """流式读取 JSONL（适合大文件）"""
    chunk = []
    with open(file_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                chunk.append(json.loads(line))
                if len(chunk) >= chunk_size:
                    yield chunk
                    chunk = []
        if chunk:
            yield chunk
```

### 深度比较与补丁

```python
from deepdiff import DeepDiff

def json_diff(source: Dict, target: Dict) -> Dict:
    """比较两个 JSON 的差异"""
    diff = DeepDiff(source, target, verbose_level=2)
    
    result = {}
    for change_type, changes in diff.items():
        result[change_type] = []
        for path, detail in changes.items():
            result[change_type].append({
                "path": path,
                "detail": str(detail),
            })
    
    return result


def merge_json(base: Dict, override: Dict, deep: bool = True) -> Dict:
    """合并两个 JSON 对象
    
    Args:
        base: 基准对象
        override: 覆盖对象
        deep: 是否深度合并
    
    Returns:
        合并后的对象
    """
    result = base.copy()
    
    for key, value in override.items():
        if deep and key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = merge_json(result[key], value, deep=True)
        else:
            result[key] = value
    
    return result
```

### 格式互转

```python
import yaml

def json_to_yaml(json_data: Any, output_path: Optional[str] = None) -> str:
    """JSON → YAML"""
    yaml_str = yaml.dump(
        json_data, allow_unicode=True,
        default_flow_style=False, sort_keys=False,
    )
    if output_path:
        Path(output_path).write_text(yaml_str, encoding="utf-8")
    return yaml_str


def yaml_to_json(yaml_path: str) -> Dict:
    """YAML → JSON"""
    with open(yaml_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def json_to_csv(json_data: List[Dict], output_path: str, flatten: bool = True):
    """JSON → CSV（仅支持 JSON 对象列表）"""
    import pandas as pd
    
    if flatten:
        flat_data = [JSONTransformer.flatten(item) for item in json_data]
    else:
        flat_data = json_data
    
    df = pd.DataFrame(flat_data)
    df.to_csv(output_path, index=False, encoding="utf-8-sig")
```

### JMESPath 查询（AWS 风格）

```python
import jmespath

def jmespath_query(data: Dict, expression: str) -> Any:
    """使用 JMESPath 表达式查询
    
    常用表达式示例:
        "items[*].name"          - 提取所有 items 的 name
        "people[?age > `18`]"   - 过滤年龄大于 18
        "max_by(items, &price)"  - 价格最高的 item
        "*.name"                 - 任意层级的 name
    """
    return jmespath.search(expression, data)


# 使用例
data = {
    "people": [
        {"name": "张三", "age": 25, "city": "北京"},
        {"name": "李四", "age": 30, "city": "上海"},
        {"name": "王五", "age": 18, "city": "广州"},
    ]
}

adults = jmespath_query(data, "people[?age > `18`]")
names = jmespath_query(data, "people[*].name")
oldest = jmespath_query(data, "max_by(people, &age)")
```

## 示例场景

### 场景 1：API 响应规范化

```python
# 将不同 API 的响应格式统一
def normalize_api_response(raw_response: Dict, api_source: str) -> Dict:
    """将不同 API 的 JSON 响应转为统一格式"""
    
    if api_source == "github":
        return {
            "id": raw_response["id"],
            "name": raw_response["login"],
            "email": raw_response.get("email"),
            "url": raw_response["html_url"],
            "created_at": raw_response["created_at"],
        }
    elif api_source == "gitlab":
        return {
            "id": raw_response["id"],
            "name": raw_response["username"],
            "email": raw_response.get("email"),
            "url": raw_response["web_url"],
            "created_at": raw_response["created_at"],
        }
    else:
        return raw_response
```

### 场景 2：配置合并

```python
# 将多个层的配置合并
default_config = {
    "app": {
        "name": "myapp",
        "version": "1.0.0",
        "debug": False,
    },
    "database": {
        "host": "localhost",
        "port": 5432,
    }
}

env_config = {"app": {"debug": True}, "database": {"host": "prod-db.example.com"}}
local_config = json.loads(Path("config.local.json").read_text()) if Path("config.local.json").exists() else {}

final_config = merge_json(merge_json(default_config, env_config), local_config)
```

### 场景 3：日志分析

```python
# 分析 JSON Lines 格式的日志
def analyze_jsonl_logs(log_path: str) -> Dict:
    """分析 JSONL 格式的日志文件"""
    stats = {"total": 0, "levels": {}, "errors_by_endpoint": {}}
    
    for chunk in stream_jsonl(log_path, chunk_size=1000):
        for entry in chunk:
            stats["total"] += 1
            
            level = entry.get("level", "INFO")
            stats["levels"][level] = stats["levels"].get(level, 0) + 1
            
            if level == "ERROR" and "endpoint" in entry:
                endpoint = entry["endpoint"]
                stats["errors_by_endpoint"][endpoint] = (
                    stats["errors_by_endpoint"].get(endpoint, 0) + 1
                )
    
    return stats
```

## 常见问题

| 问题 | 解决方案 |
|------|---------|
| 超大 JSON 内存不足 | 使用 ijson 流式解析，或转为 JSONL 格式 |
| 循环引用 | 使用 `json.dumps(..., check_circular=True)` 检测 |
| 非 ASCII 字符 | `json.dumps(..., ensure_ascii=False)` |
| 日期序列化 | 自定义 `default` 参数处理 datetime 对象 |
| 深层嵌套性能 | 避免递归深度超过 1000，使用迭代算法 |
| Schema 版本兼容 | 明确指定 Draft 版本 (`Draft7Validator`) |