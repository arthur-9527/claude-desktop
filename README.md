# AI Sidebar Assistant

> 磁吸式悬浮 AI 助手 — Windows 桌面 AI 交互工具

基于 **Electron + Python** 的 Windows 桌面 AI 助手，支持悬浮磁吸窗口、桌面自动化控制和动态 HTML 交互面板。兼容所有 claude 格式的 API。


## ✨ 功能特性

| 功能 | 说明 |
|------|------|
| 🔗 **磁吸悬浮** | 贴边自动吸附，拖拽锁定/解锁，不遮挡工作区 |
| 🖱️ **桌面控制** | AI 可操控键盘鼠标执行自动化任务（基于 nut-js） |
| 📊 **HTML 面板** | AI 输出动态交互弹窗，可视化数据、图表、表单 |
| 💬 **流式对话** | WebSocket 双向通信，实时流式展示 AI 响应 |
| 🔄 **多会话管理** | 可切换/新建会话，对话历史本地持久化 |

## 🖥️ 截图

<!-- TODO: 替换为项目实际截图 -->
| 悬浮窗口 | HTML 面板 |
|----------|----------|
| ![main](assets/screenshot.png) | ![panel](assets/screenshot.png) |

## 🛠️ 技术栈

| 层 | 技术 |
|------|------|
| **前端** | React 19 + TypeScript + Vite 5 |
| **桌面框架** | Electron 28 |
| **后端** | Python 3.10+ (asyncio + WebSocket) |
| **通信** | WebSocket (websockets 12.x) |
| **打包** | electron-builder + PyInstaller |

## 📁 项目结构

```
├── electron/          # Electron 主进程 — 窗口/托盘/IPC
├── src/               # React 前端 — UI 组件 + WS 客户端
├── backend/           # Python 后端 — Agent + 服务
│   ├── server/        #    WebSocket 服务器
│   ├── core/          #    Agent 核心 + 配置
│   ├── tools/         #    桌面控制等工具
│   └── database/      #    SQLite 持久化
└── assets/            # 图标/截图等资源
```

## 🚀 快速开始

### 环境要求

- **Windows 10/11**（当前仅支持 Windows）
- **Node.js** ≥ 18
- **Python** ≥ 3.10
- **npm**（或 pnpm）

### 1. 克隆仓库

```bash
git clone https://github.com/your-username/ai-sidebar-assistant.git
cd ai-sidebar-assistant
```

### 2. 安装前端依赖

```bash
npm install
```

### 3. 配置 API

复制默认模板并编辑：

```bash
copy backend\.claude\settings_default.json backend\.claude\settings.json
notepad backend\.claude\settings.json
```

填入你的 API 信息：

```json
{
  "env": {
    "ANTHROPIC_AUTH_TOKEN": "sk-your-token",
    "ANTHROPIC_BASE_URL": "https://api.deepseek.com",
    "ANTHROPIC_MODEL": "deepseek-chat"
  }
}
```

> ⚠️ `settings.json` 已加入 `.gitignore`，不会被提交。

### 4. 安装 Python 依赖

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1   # PowerShell；CMD 用 venv\Scripts\activate
pip install -r requirements.txt
cd ..
```

### 5. 启动

```bash
npm run dev
```

Electron 窗口自动打开，后端在 `ws://127.0.0.1:8765` 等待连接。

## 📦 打包为 .exe

```bash
npm run build:win
```

产物在 `release/` 目录下，可直接分发给 Windows 用户运行（无需安装 Node/Python）。

## ⚙️ 配置参考

编辑 `backend\.claude\settings.json`：

| 字段 | 说明 |
|------|------|
| `env.ANTHROPIC_AUTH_TOKEN` | API Key / Token |
| `env.ANTHROPIC_BASE_URL` | API 基础地址 |
| `env.ANTHROPIC_MODEL` | 默认模型 ID |
| `taskAgent.maxTurns` | 单个任务最大对话轮数（默认 `20`） |
| `taskAgent.permissionMode` | 权限模式：`acceptEdits` / `plan` / `bypassPermissions` |

也可以使用环境变量覆盖：

```powershell
$env:BACKEND_PORT=8765
$env:BACKEND_HOST=127.0.0.1
```

## ❓ FAQ

<details>
<summary><b>Q: 启动后窗口不显示？</b></summary>

检查后端是否正常启动 — 后端崩溃会导致窗口无内容。查看终端日志定位问题。
</details>

<details>
<summary><b>Q: 报错 "Connection refused"？</b></summary>

确认端口 `8765` 未被占用，且 Python 依赖已正确安装：

```powershell
cd backend && .\venv\Scripts\python.exe -c "from backend.server.server import create_server; print('OK')"
```
</details>

<details>
<summary><b>Q: 支持哪些 API？</b></summary>

兼容所有 OpenAI 格式的 API，包括但不限于：
- DeepSeek
- OpenAI / Azure OpenAI
- Anthropic（通过兼容代理）
- 本地模型（Ollama、vLLM 等，需 `/v1` 端点）
</details>

## 📄 许可证

本项目基于 [MIT License](LICENSE) 开源。

---

**注意**：所有数据均在本地处理，不会上传至任何第三方服务器。请保管好你的 API Token。
