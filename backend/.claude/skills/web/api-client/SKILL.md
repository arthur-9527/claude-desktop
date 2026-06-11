---
id: web-api-client
name: "API Client"
en_name: "API Client"
emoji: 🌐
description: "REST/GraphQL API 调用：HTTP 请求管理、认证、重试、速率限制、异步并发"
category: web
tags: ["web", "api", "rest", "graphql", "http"]
---

## 功能概述

封装 HTTP 客户端的最佳实践，支持 REST 和 GraphQL API 的调用、认证、错误处理和并发请求。

## 支持的操作

| 操作 | 说明 | 依赖库 |
|------|------|--------|
| REST 调用 | GET/POST/PUT/DELETE 请求 | requests / httpx |
| GraphQL 查询 | GraphQL 查询与变更 | requests / gql |
| 认证 | Basic Auth / Bearer Token / API Key | requests / httpx |
| 重试机制 | 自动重试（指数退避） | urllib3 / tenacity |
| 速率限制 | 请求频率控制 | ratelimit / pyrate-limiter |
| 异步请求 | asyncio 并发请求 | httpx / aiohttp |
| Session 管理 | 连接复用、Cookie 持久化 | requests.Session / httpx.Client |
| 超时控制 | 连接/读取超时设置 | 内置 timeout 参数 |
| 代理支持 | HTTP/HTTPS/SOCKS 代理 | requests / httpx |
| 响应缓存 | 基于内存或文件的响应缓存 | cachetools / diskcache |

## 推荐 Python 库

```python
# 1. requests - 最流行的 HTTP 库（同步）
#    pip install requests
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# 2. httpx - 现代 HTTP 库（同步+异步）
#    pip install httpx
import httpx

# 3. aiohttp - 异步 HTTP（如果 httpx 不可用）
#    pip install aiohttp
import aiohttp

# 4. gql - GraphQL 客户端
#    pip install gql
from gql import gql, Client
from gql.transport.requests import RequestsHTTPTransport
```

## 使用方式

### REST API 客户端（带重试）

```python
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from typing import Dict, Any, Optional

class APIClient:
    """通用 REST API 客户端"""
    
    def __init__(
        self,
        base_url: str,
        auth_token: Optional[str] = None,
        timeout: int = 30,
        max_retries: int = 3,
    ):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        
        # 配置重试
        retry_strategy = Retry(
            total=max_retries,
            backoff_factor=1,  # 1s, 2s, 4s
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET", "POST", "PUT", "DELETE"],
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
        
        # 默认头
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "APIClient/1.0",
        }
        if auth_token:
            headers["Authorization"] = f"Bearer {auth_token}"
        self.session.headers.update(headers)
        self.timeout = timeout
    
    def request(
        self,
        method: str,
        endpoint: str,
        **kwargs
    ) -> Dict[str, Any]:
        """发送 HTTP 请求"""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        kwargs.setdefault("timeout", self.timeout)
        
        response = self.session.request(method, url, **kwargs)
        response.raise_for_status()
        
        # 尝试解析 JSON
        try:
            return response.json()
        except ValueError:
            return {"status_code": response.status_code, "text": response.text}
    
    def get(self, endpoint: str, params: Optional[Dict] = None, **kwargs):
        return self.request("GET", endpoint, params=params, **kwargs)
    
    def post(self, endpoint: str, json: Optional[Dict] = None, **kwargs):
        return self.request("POST", endpoint, json=json, **kwargs)
    
    def put(self, endpoint: str, json: Optional[Dict] = None, **kwargs):
        return self.request("PUT", endpoint, json=json, **kwargs)
    
    def delete(self, endpoint: str, **kwargs):
        return self.request("DELETE", endpoint, **kwargs)

# 使用示例
client = APIClient("https://api.github.com", auth_token="ghp_xxx")
data = client.get("/repos/user/repo", params={"per_page": 100})
```

### GraphQL 客户端

```python
from gql import gql, Client
from gql.transport.requests import RequestsHTTPTransport

class GraphQLClient:
    """GraphQL 客户端"""
    
    def __init__(self, endpoint: str, auth_token: Optional[str] = None):
        headers = {"Authorization": f"Bearer {auth_token}"} if auth_token else {}
        transport = RequestsHTTPTransport(
            url=endpoint,
            headers=headers,
            timeout=30,
        )
        self.client = Client(transport=transport, fetch_schema_from_transport=False)
    
    def query(self, query_str: str, variables: Optional[Dict] = None) -> Dict:
        """执行 GraphQL 查询"""
        query = gql(query_str)
        return self.client.execute(query, variable_values=variables)
    
    def mutate(self, mutation_str: str, variables: Optional[Dict] = None) -> Dict:
        """执行 GraphQL 变更"""
        mutation = gql(mutation_str)
        return self.client.execute(mutation, variable_values=variables)

# 使用示例
client = GraphQLClient("https://api.github.com/graphql", auth_token="ghp_xxx")
result = client.query("""
    query($owner: String!, $repo: String!) {
        repository(owner: $owner, name: $repo) {
            name
            stargazerCount
        }
    }
""", variables={"owner": "user", "repo": "repo"})
```

### 异步并发请求

```python
import httpx
import asyncio
from typing import List, Dict, Any

async def async_api_client():
    """异步并发请求示例"""
    async with httpx.AsyncClient(timeout=30) as client:
        urls = [
            "https://api.example.com/users/1",
            "https://api.example.com/users/2",
            "https://api.example.com/users/3",
        ]
        
        tasks = [client.get(url) for url in urls]
        responses = await asyncio.gather(*tasks, return_exceptions=True)
        
        results = []
        for resp in responses:
            if isinstance(resp, Exception):
                results.append({"error": str(resp)})
            else:
                results.append(resp.json())
        
        return results
```

### 速率限制

```python
from ratelimit import limits, sleep_and_retry
import requests

class RateLimitedClient:
    """带速率限制的 API 客户端"""
    
    def __init__(self, base_url: str, calls: int = 60, period: int = 60):
        self.base_url = base_url
        self.calls = calls
        self.period = period
    
    @sleep_and_retry
    @limits(calls=60, period=60)  # 每分钟 60 次
    def call_api(self, endpoint: str) -> Dict:
        response = requests.get(f"{self.base_url}/{endpoint}", timeout=30)
        response.raise_for_status()
        return response.json()
```

### 文件上传/下载

```python
def upload_file(url: str, file_path: str, field_name: str = "file") -> Dict:
    """上传文件"""
    with open(file_path, "rb") as f:
        response = requests.post(url, files={field_name: f})
        response.raise_for_status()
        return response.json()

def download_file(url: str, output_path: str, chunk_size: int = 8192) -> str:
    """下载大文件（流式）"""
    with requests.get(url, stream=True) as r:
        r.raise_for_status()
        with open(output_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=chunk_size):
                f.write(chunk)
    return output_path
```

## 示例场景

### 场景 1：REST API 数据同步

```python
# 分页获取全部数据
def fetch_all_pages(client: APIClient, endpoint: str, page_size: int = 100) -> list:
    all_items = []
    page = 1
    while True:
        data = client.get(endpoint, params={"page": page, "per_page": page_size})
        if not data:
            break
        all_items.extend(data)
        if len(data) < page_size:
            break
        page += 1
    return all_items
```

### 场景 2：Webhook 通知

```python
def send_webhook(url: str, payload: Dict, secret: str = None) -> bool:
    """发送 Webhook 通知（带 HMAC 签名）"""
    import hmac
    import hashlib
    
    headers = {"Content-Type": "application/json"}
    
    if secret:
        import json
        body = json.dumps(payload)
        signature = hmac.new(
            secret.encode(), body.encode(), hashlib.sha256
        ).hexdigest()
        headers["X-Webhook-Signature"] = f"sha256={signature}"
    
    try:
        response = requests.post(url, json=payload, headers=headers, timeout=10)
        return response.status_code in (200, 201, 202, 204)
    except requests.RequestException:
        return False
```

### 场景 3：API 健康检查

```python
def health_check(endpoints: List[str]) -> Dict[str, str]:
    """批量检查 API 端点健康状态"""
    results = {}
    for url in endpoints:
        try:
            resp = requests.get(url, timeout=5)
            results[url] = "UP" if resp.ok else f"DOWN ({resp.status_code})"
        except requests.RequestException as e:
            results[url] = f"UNREACHABLE ({str(e)})"
    return results
```

## 常见问题

| 问题 | 解决方案 |
|------|---------|
| SSL 证书错误 | `verify=False`（仅开发环境），或指定 `verify=/path/to/cert.pem` |
| 连接超时 | 分别设置连接和读取超时：`timeout=(connect, read)` |
| 中文编码 | 确保 `Accept-Charset` 或使用 `response.encoding = 'utf-8'` |
| 大响应体 | 使用 `stream=True` 流式读取 |
| Token 过期 | 实现自动刷新逻辑，捕获 401 后刷新 token 重试 |