---
id: web-oauth-handler
name: "OAuth Handler"
en_name: "OAuth Handler"
emoji: 🔐
description: "OAuth 2.0 认证流程：授权码模式、Token 管理、刷新、安全存储"
category: web
tags: ["web", "oauth", "authentication", "security", "token"]
---

## 功能概述

实现 OAuth 2.0 认证流程处理，支持多种授权模式、Token 生命周期管理和安全存储。

## 支持的操作

| 操作 | 说明 | 依赖库 |
|------|------|--------|
| 授权码流程 | Authorization Code + PKCE 完整流程 | Authlib / requests-oauthlib |
| Token 管理 | Access/Refresh Token 的获取、存储、刷新 | Authlib / cachetools |
| 客户端凭证 | Client Credentials 模式（服务端间认证） | Authlib / requests-oauthlib |
| 隐式模式 | Implicit Grant 简化流程 | Authlib |
| 密码模式 | Resource Owner Password Credentials | requests-oauthlib |
| PKCE 增强 | 授权码 + Proof Key for Code Exchange | Authlib |
| Token 安全存储 | 加密存储 Token 到文件/数据库 | cryptography / keyring |
| OAuth 发现 | 自动发现 OAuth 端点（/.well-known） | requests |
| 多 Provider | 支持 Google/GitHub/微信等第三方登录 | Authlib / social_core |

## 推荐 Python 库

```python
# 1. Authlib - 最完整的 OAuth 库（推荐）
#    pip install Authlib
from authlib.integrations.requests_client import OAuth2Session
from authlib.oauth2.rfc6749 import OAuth2Token

# 2. requests-oauthlib - 简单场景
#    pip install requests-oauthlib
from requests_oauthlib import OAuth2Session as RequestsOAuth2Session

# 3. google-auth - Google OAuth 专用
#    pip install google-auth google-auth-oauthlib
from google.oauth2.credentials import Credentials
```

## 使用方式

### 通用 OAuth2 客户端

```python
from authlib.integrations.requests_client import OAuth2Session
from typing import Optional, Dict
import json
from pathlib import Path

class OAuth2Client:
    """通用 OAuth 2.0 客户端"""
    
    def __init__(
        self,
        client_id: str,
        client_secret: str,
        authorization_url: str,
        token_url: str,
        redirect_uri: str,
        scope: str = "openid profile email",
        token_file: Optional[str] = None,
    ):
        self.client_id = client_id
        self.client_secret = client_secret
        self.authorization_url = authorization_url
        self.token_url = token_url
        self.redirect_uri = redirect_uri
        self.scope = scope
        self.token_file = Path(token_file) if token_file else None
        
        self.session = OAuth2Session(
            client_id=client_id,
            client_secret=client_secret,
            redirect_uri=redirect_uri,
            scope=scope,
        )
    
    def get_authorization_url(self, state: Optional[str] = None) -> str:
        """获取授权 URL（引导用户跳转）"""
        uri, _ = self.session.create_authorization_url(
            self.authorization_url,
            state=state,
        )
        return uri
    
    def fetch_token(self, authorization_response: str) -> Dict:
        """用授权码交换 Token"""
        token = self.session.fetch_token(
            self.token_url,
            authorization_response=authorization_response,
        )
        self._save_token(token)
        return dict(token)
    
    def refresh_token(self) -> Dict:
        """刷新 Token"""
        if not self.session.token.get("refresh_token"):
            raise ValueError("无 refresh_token，无法刷新")
        
        token = self.session.refresh_token(
            self.token_url,
            refresh_token=self.session.token["refresh_token"],
        )
        self._save_token(token)
        return dict(token)
    
    def request(self, method: str, url: str, **kwargs):
        """携带 Token 的 API 请求（自动刷新）"""
        return self.session.request(method, url, **kwargs)
    
    def get(self, url: str, **kwargs):
        return self.request("GET", url, **kwargs)
    
    def post(self, url: str, json: Optional[Dict] = None, **kwargs):
        return self.request("POST", url, json=json, **kwargs)
    
    def _save_token(self, token: Dict):
        """保存 Token 到文件"""
        if self.token_file:
            self.token_file.parent.mkdir(parents=True, exist_ok=True)
            self.token_file.write_text(json.dumps(token, ensure_ascii=False, indent=2))
    
    def load_token(self) -> Optional[Dict]:
        """从文件加载 Token"""
        if self.token_file and self.token_file.exists():
            return json.loads(self.token_file.read_text())
        return None
```

### PKCE 流程（移动端/SPA 推荐）

```python
from authlib.integrations.requests_client import OAuth2Session
import hashlib
import base64

class PKCEOAuth2Client:
    """OAuth2 + PKCE 客户端（适用于无后端的应用）"""
    
    def __init__(self, client_id: str, authorization_url: str, token_url: str, redirect_uri: str):
        self.client_id = client_id
        self.authorization_url = authorization_url
        self.token_url = token_url
        self.redirect_uri = redirect_uri
        
        # 生成 code_verifier
        import secrets
        self.code_verifier = secrets.token_urlsafe(64)
        
        # 生成 code_challenge (S256)
        self.code_challenge = self._create_code_challenge(self.code_verifier)
        
        self.session = OAuth2Session(
            client_id=client_id,
            redirect_uri=redirect_uri,
        )
    
    @staticmethod
    def _create_code_challenge(verifier: str) -> str:
        """S256 方式生成 code_challenge"""
        digest = hashlib.sha256(verifier.encode()).digest()
        return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    
    def get_authorization_url(self) -> str:
        """获取授权 URL（含 PKCE 参数）"""
        uri, _ = self.session.create_authorization_url(
            self.authorization_url,
            code_challenge=self.code_challenge,
            code_challenge_method="S256",
        )
        return uri
    
    def fetch_token(self, authorization_response: str) -> Dict:
        """用授权码 + code_verifier 交换 Token"""
        token = self.session.fetch_token(
            self.token_url,
            authorization_response=authorization_response,
            code_verifier=self.code_verifier,
        )
        return dict(token)
```

### 第三方 OAuth Provider 示例

```python
# GitHub OAuth
class GitHubOAuth:
    """GitHub OAuth 登录"""
    
    def __init__(self, client_id: str, client_secret: str):
        self.client = OAuth2Client(
            client_id=client_id,
            client_secret=client_secret,
            authorization_url="https://github.com/login/oauth/authorize",
            token_url="https://github.com/login/oauth/access_token",
            redirect_uri="http://localhost:8000/callback",
            scope="read:user repo",
        )
    
    def get_login_url(self) -> str:
        return self.client.get_authorization_url()
    
    def handle_callback(self, code: str) -> Dict:
        """处理 GitHub 回调"""
        token = self.client.fetch_token(f"http://localhost:8000/callback?code={code}")
        
        # 获取用户信息
        user_info = self.client.get("https://api.github.com/user")
        return {
            "token": token,
            "user": user_info.json(),
        }


# Google OAuth
class GoogleOAuth:
    """Google OAuth 2.0 登录"""
    
    def __init__(self, client_id: str, client_secret: str):
        self.client = OAuth2Client(
            client_id=client_id,
            client_secret=client_secret,
            authorization_url="https://accounts.google.com/o/oauth2/auth",
            token_url="https://oauth2.googleapis.com/token",
            redirect_uri="http://localhost:8000/callback",
            scope="openid email profile https://www.googleapis.com/auth/drive.readonly",
        )
    
    def get_login_url(self) -> str:
        return self.client.get_authorization_url()
    
    def handle_callback(self, code: str) -> Dict:
        token = self.client.fetch_token(f"http://localhost:8000/callback?code={code}")
        
        # 验证 ID Token
        from authlib.jose import jwt
        claims = jwt.decode(token.get("id_token", ""), None)
        
        return {
            "token": token,
            "user_info": claims,
        }
```

### Client Credentials（服务端认证）

```python
class ClientCredentialsOAuth:
    """客户端凭证模式（服务端到服务端认证）"""
    
    def __init__(self, client_id: str, client_secret: str, token_url: str, scope: str = ""):
        self.client_id = client_id
        self.client_secret = client_secret
        self.token_url = token_url
        self.scope = scope
        self._token: Optional[Dict] = None
    
    def get_token(self) -> Dict:
        """获取或刷新客户端凭证 Token"""
        if self._token and self._is_token_valid():
            return self._token
        
        from authlib.integrations.requests_client import OAuth2Session
        session = OAuth2Session(
            client_id=self.client_id,
            client_secret=self.client_secret,
            scope=self.scope,
            grant_type="client_credentials",
        )
        self._token = session.fetch_token(self.token_url)
        return dict(self._token)
    
    def _is_token_valid(self) -> bool:
        """检查 Token 是否有效（未过期）"""
        if not self._token:
            return False
        expires_at = self._token.get("expires_at", 0)
        import time
        return time.time() < expires_at - 60  # 提前 60 秒视为过期
```

### Token 安全存储

```python
from cryptography.fernet import Fernet
import json

class SecureTokenStore:
    """加密 Token 存储"""
    
    def __init__(self, key_file: str = ".token_key"):
        self.key_file = Path(key_file)
        self.key = self._load_or_create_key()
        self.cipher = Fernet(self.key)
    
    def _load_or_create_key(self) -> bytes:
        if self.key_file.exists():
            return self.key_file.read_bytes()
        key = Fernet.generate_key()
        self.key_file.write_bytes(key)
        return key
    
    def save(self, token: Dict, name: str = "default") -> str:
        """加密保存 Token"""
        encrypted = self.cipher.encrypt(json.dumps(token).encode())
        filepath = f".token_{name}.enc"
        Path(filepath).write_bytes(encrypted)
        return filepath
    
    def load(self, name: str = "default") -> Optional[Dict]:
        """解密加载 Token"""
        filepath = Path(f".token_{name}.enc")
        if not filepath.exists():
            return None
        try:
            decrypted = self.cipher.decrypt(filepath.read_bytes())
            return json.loads(decrypted)
        except Exception:
            return None
```

## 示例场景

### 场景 1：Web 应用登录

```python
# FastAPI OAuth 登录回调
from fastapi import FastAPI, Request, HTTPException

app = FastAPI()
oauth = GitHubOAuth(client_id="xxx", client_secret="yyy")

@app.get("/login")
def login():
    return {"authorization_url": oauth.get_login_url()}

@app.get("/callback")
def callback(code: str):
    try:
        result = oauth.handle_callback(code)
        return {"message": "登录成功", "user": result["user"]["login"]}
    except Exception as e:
        raise HTTPException(status_code=401, detail=str(e))
```

### 场景 2：Token 自动刷新

```python
# 带自动刷新的 API 调用
client = OAuth2Client(
    client_id="xxx", client_secret="yyy",
    authorization_url="...", token_url="...",
    redirect_uri="http://localhost:8000/callback",
    token_file="token.json",
)

# 首次认证后获取用户信息
user_info = client.get("https://api.example.com/me")
# Token 过期后自动刷新（authlib 自动处理）
user_info = client.get("https://api.example.com/me")  # 自动 refresh
```

### 场景 3：CLI 工具 OAuth

```python
def cli_oauth_login(client: OAuth2Client):
    """CLI 工具 OAuth 登录流程"""
    # 1. 生成授权 URL
    auth_url = client.get_authorization_url()
    print(f"请访问以下网址进行授权：\n{auth_url}")
    
    # 2. 启动本地服务器接收回调
    import http.server
    import urllib.parse
    
    auth_code = None
    
    class CallbackHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            nonlocal auth_code
            params = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            auth_code = params.get("code", [None])[0]
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"授权成功，请关闭此页面")
    
    server = http.server.HTTPServer(("localhost", 8000), CallbackHandler)
    server.handle_request()
    
    # 3. 交换 Token
    if auth_code:
        token = client.fetch_token(f"http://localhost:8000/callback?code={auth_code}")
        return token
    raise Exception("授权失败")
```

## 常见问题

| 问题 | 解决方案 |
|------|---------|
| Token 过期 | 使用 refresh_token 自动刷新，或重新走授权流程 |
| redirect_uri 不匹配 | 确保注册的回调 URL 与代码中完全一致（含 path） |
| CSRF 攻击 | 使用 state 参数验证，PKCE 流程天然防 CSRF |
| scope 权限不足 | 重新授权时请求更全的 scope |
| 本地开发问题 | 使用 localhost 或 127.0.0.1 作为 redirect_uri |
| 并发刷新冲突 | 使用锁避免多个请求同时刷新 Token |