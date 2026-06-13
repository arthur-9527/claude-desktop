"""
WebSocket 消息推送钩子

将 TaskAgent 执行过程通过 AgentWSManager 推送到前端 WebSocket。

集成点：
- on_thinking() → log:entry (level=debug, source=agent)
- on_text()     → log:entry (level=info, source=agent) 
- on_tool_use() → approval:request → 等待 approval:response
- on_error()    → log:entry (level=error, source=agent)
- on_task_complete() + panel_html → html:show

使用方式：
    from task_agent.websocket_hook import WebSocketHook
    from app.realtime.agent_ws_manager import agent_ws_manager
    
    hook = WebSocketHook(agent_ws_manager)
    agent.add_hook(hook)
"""

import asyncio
import uuid
from typing import Dict, Any, Optional, TYPE_CHECKING
from loguru import logger

from typing import Callable, Awaitable, TYPE_CHECKING

from backend.core.hooks import AgentHook
from backend.core.models import TaskResult

if TYPE_CHECKING:
    from app.realtime.agent_ws_manager import AgentWSManager

# SDK can_use_tool 类型（仅在类型检查时导入）
try:
    from claude_agent_sdk.types import (
        ToolPermissionContext,
        PermissionResult,
        PermissionResultAllow,
        PermissionResultDeny,
    )
except ImportError:
    # 运行时兜底定义（SDK 不可用时）
    class ToolPermissionContext: pass
    class PermissionResult: pass
    PermissionResultAllow = PermissionResultDeny = object


class WebSocketHook(AgentHook):
    """WebSocket 消息推送钩子

    将 TaskAgent 执行事件实时推送到前端。
    审批机制：工具调用时发送 approval:request，等待前端 approval:response。
    """

    def __init__(
        self,
        ws_manager: "AgentWSManager",
        approval_timeout: int = 60000,
        export_panel_html: bool = True,
        auto_approve_tools: bool = False,
    ):
        """初始化

        Args:
            ws_manager: WebSocket 管理器实例
            approval_timeout: 审批超时时间（毫秒），默认 60000
            export_panel_html: 是否自动推送 panel_html 为 html:show
            auto_approve_tools: 是否自动批准工具调用（跳过审批流程）
        """
        self._ws_manager = ws_manager
        self._approval_timeout = approval_timeout
        self._export_panel_html = export_panel_html
        self._auto_approve_tools = auto_approve_tools

        # 审批等待机制
        self._pending_approvals: Dict[str, asyncio.Future] = {}
        self._current_task_id: Optional[str] = None

        # 注册审批响应回调到 AgentWSManager
        self._ws_manager.set_on_approval_response(self._on_approval_response)

        logger.info(
            f"[WebSocketHook] 初始化完成, "
            f"approval_timeout={approval_timeout}ms, "
            f"export_panel_html={export_panel_html}"
        )

    # ===== 工具名 → 展示文本映射 =====

    _TOOL_LABEL_MAP: Dict[str, str] = {
        # 文件操作
        "read_file": "📖 正在读取文件...",
        "write_to_file": "✏️ 正在写入文件...",
        "replace_in_file": "✏️ 正在编辑文件...",
        "search_files": "🔍 正在检索代码...",
        "list_files": "📁 正在浏览目录...",
        "list_code_definition_names": "🔬 正在分析代码结构...",
        # 命令执行
        "execute_command": "⚡ 正在执行命令...",
        # 网络/搜索
        "web_search": "🌐 正在检索网络内容...",
        "web_fetch": "🌐 正在获取网页内容...",
        # 交互
        "ask_followup_question": "❓ 正在等待用户输入...",
        "attempt_completion": "✅ 正在生成结果...",
        "plan_mode_respond": "📋 正在规划方案...",
        # 任务管理
        "new_task": "🆕 正在创建子任务...",
        # MCP
        "use_mcp_tool": "🔌 正在调用外部工具...",
        "access_mcp_resource": "🔌 正在访问外部资源...",
        # 其他
        "generate_explanation": "📝 正在生成解释...",
        "load_mcp_documentation": "📚 正在加载文档...",
    }

    @staticmethod
    def _format_tool_display(tool_name: str) -> str:
        """将工具名转为前端直接渲染的展示文本（含 emoji）

        处理 PascalCase（如 WebSearch → web_search）、MCP 前缀剥离等。
        """
        # 剥离 mcp__{server}__ 前缀
        stripped = tool_name
        mcp_match = tool_name.startswith("mcp__")
        if mcp_match:
            parts = tool_name.split("__", 2)
            if len(parts) >= 3:
                stripped = parts[2]

        # 精确匹配
        if stripped in WebSocketHook._TOOL_LABEL_MAP:
            return WebSocketHook._TOOL_LABEL_MAP[stripped]

        # CamelCase → snake_case（兼容 SDK PascalCase 工具名）
        normalized = ""
        for ch in stripped:
            if ch.isupper() and normalized:
                normalized += "_"
            normalized += ch.lower()
        if normalized in WebSocketHook._TOOL_LABEL_MAP:
            return WebSocketHook._TOOL_LABEL_MAP[normalized]

        # 按关键字回退
        lower = stripped.lower()
        if "screenshot" in lower:
            return "📷 正在截取屏幕..."
        if "screen" in lower:
            return "🖥️ 正在获取屏幕信息..."
        if "mouse" in lower:
            return "🖱️ 正在操作鼠标..."
        if "keyboard" in lower or "type" in lower:
            return "⌨️ 正在输入..."
        if "search" in lower or "web" in lower:
            return "🔍 正在检索..."
        if "file" in lower or "read" in lower or "write" in lower:
            return "📁 正在操作文件..."
        if "command" in lower or "execute" in lower:
            return "⚡ 正在执行命令..."
        if mcp_match:
            # MCP 工具友好回退
            server = parts[1] if len(parts) >= 3 else "external"
            friendly = stripped.replace("_", " ")
            return f"🔌 [{server}] {friendly}..."

        return f"🔧 正在执行工具..."

    # ===== SDK can_use_tool 回调工厂 =====

    async def create_permission_handler(self) -> Callable:
        """创建 SDK can_use_tool 兼容的权限处理回调

        返回一个 async function，签名匹配 CanUseTool 类型：
            (tool_name: str, tool_input: dict, context: ToolPermissionContext)
            -> Awaitable[PermissionResult]

        流程：
        1. auto_approve_tools=True → 直接 PermissionResultAllow
        2. 否则发送 approval:request 到前端
        3. 创建 Future 等待用户响应
        4. 超时自动拒绝（interrupt=False，不中断对话）
        """
        ws_manager = self._ws_manager
        approval_timeout = self._approval_timeout
        auto_approve = self._auto_approve_tools
        pending = self._pending_approvals

        async def handle_permission(
            tool_name: str,
            tool_input: dict,
            context: "ToolPermissionContext",
        ) -> "PermissionResult":
            logger.info(
                f"[🐍 Hook] 🔧 can_use_tool: {tool_name}, "
                f"auto_approve={auto_approve}"
            )

            # 自动批准模式
            if auto_approve:
                logger.info(f"[WebSocketHook] 自动批准: {tool_name}")
                await ws_manager.broadcast_log_entry(
                    level="info",
                    message=self._format_tool_display(tool_name),
                    source="agent",
                    status="tool_use",
                    tool_name=tool_name,
                )
                return PermissionResultAllow()

            # 利用 context 中的展示信息（SDK CLI 自动生成的）
            tool_use_id = getattr(context, "tool_use_id", None) or ""
            display_name = getattr(context, "display_name", None) or tool_name
            decision_reason = getattr(context, "decision_reason", None)
            title_text = getattr(context, "title", None) or f"工具调用确认"
            description = getattr(context, "description", None) or ""

            approval_id = f"approval-{tool_use_id or uuid.uuid4().hex[:12]}"
            future = asyncio.get_event_loop().create_future()
            pending[approval_id] = future

            logger.info(
                f"[🐍 Hook] 📤 发送审批请求到前端: {tool_name}"
            )

            metadata = {
                "tool_name": tool_name,
                "tool_input": tool_input,
                "tool_use_id": tool_use_id,
                "display_name": display_name,
                "decision_reason": decision_reason,
            }

            await ws_manager.broadcast_approval_request(
                id=approval_id,
                title=title_text,
                content=description or f"是否允许执行: {tool_name}？",
                type="confirm",
                timeout=approval_timeout,
                metadata=metadata,
            )

            logger.info(
                f"[WebSocketHook] 审批请求已发送: "
                f"approval_id={approval_id}, tool={tool_name}"
            )

            try:
                approved = await asyncio.wait_for(
                    future, timeout=approval_timeout / 1000.0
                )
                logger.info(
                    f"[🐍 Hook] ✅ 审批结果: {tool_name}, approved={approved}"
                )
                if approved:
                    # 用户批准后立即通知前端"正在执行"
                    await ws_manager.broadcast_log_entry(
                        level="info",
                        message=self._format_tool_display(tool_name),
                        source="agent",
                        status="tool_use",
                        tool_name=tool_name,
                    )
                    return PermissionResultAllow()
                return PermissionResultDeny(
                    message="用户拒绝",
                    interrupt=False,  # 不中断对话
                )
            except asyncio.TimeoutError:
                logger.warning(
                    f"[🐍 Hook] ⏰ 审批超时: {tool_name}，自动拒绝"
                )
                await ws_manager.broadcast_approval_cancel(
                    id=approval_id, reason="timeout"
                )
                pending.pop(approval_id, None)
                return PermissionResultDeny(
                    message="审批超时",
                    interrupt=False,  # 不中断对话
                )

        return handle_permission

    # ===== 生命周期 =====

    async def on_task_start(self, task_id: str, prompt: str) -> None:
        """任务开始 - 打开日志窗口并推送日志"""
        self._current_task_id = task_id

        logger.info(f"[🐍 Hook] 🚀 on_task_start: id={task_id[:8]}, prompt={prompt[:50]}...")

        # ⭐ 打开 3D 场景日志窗口
        await self._ws_manager.broadcast_scene_log_show(
            position="top-right",
            opacity=0.8,
        )
        logger.info(f"[WebSocketHook] 日志窗口已打开: task_id={task_id[:8]}...")

        # 推送任务开始日志
        await self._ws_manager.broadcast_log_entry(
            level="info",
            message="🚀 正在启动...",
            source="agent",
            status="running",
        )

    async def on_task_complete(self, task_id: str, result: TaskResult) -> None:
        """任务完成 - 推送日志、HTML 面板，然后关闭日志窗口"""
        logger.info(f"[🐍 Hook] 🏁 on_task_complete: id={task_id[:8]}, success={result.success}, turns={result.num_turns}, duration={result.duration_ms:.0f}ms")

        if result.success:
            await self._ws_manager.broadcast_log_entry(
                level="info",
                message=f"🎉 任务完成！({result.num_turns} turns, {result.duration_ms:.0f}ms)",
                source="agent",
                status="complete",
            )
        else:
            await self._ws_manager.broadcast_log_entry(
                level="error",
                message=f"❌ 任务失败: {result.error}",
                source="agent",
                status="error",
            )

        # 推送 panel_html 为 html:show
        if self._export_panel_html and result.panel_html:
            self._push_panel_html(result)

        # ⭐ 关闭 3D 场景日志窗口
        await self._ws_manager.broadcast_scene_log_hide()
        logger.info(f"[WebSocketHook] 日志窗口已关闭: task_id={task_id[:8]}...")

        self._current_task_id = None

    # ===== 消息钩子 =====

    async def on_thinking(self, thinking: str) -> None:
        """思考过程 - 推送日志"""
        logger.info(f"[🐍 Hook] 💭 on_thinking: {thinking[:80]}...")
        display = thinking[:60].strip()
        if len(thinking) > 60:
            display += "..."
        await self._ws_manager.broadcast_log_entry(
            level="debug",
            message=f"💭 {display}",
            source="agent",
            status="thinking",
        )

    async def on_text(self, text: str) -> None:
        """文本输出 - 推送日志"""
        logger.info(f"[🐍 Hook] 💬 on_text: {text[:80]}...")
        display = text[:60].strip()
        if len(text) > 60:
            display += "..."
        await self._ws_manager.broadcast_log_entry(
            level="info",
            message=f"💬 {display}",
            source="agent",
            status="text",
        )

    # ===== 工具调用审批 =====

    async def on_tool_use(
        self,
        tool_name: str,
        tool_input: Dict[str, Any],
        tool_id: str,
    ) -> bool:
        """工具调用 - 推送工具执行进度到前端"""
        logger.info(f"[🐍 Hook] 🔧 on_tool_use: {tool_name}, tool_id={tool_id[:8]}...")

        await self._ws_manager.broadcast_log_entry(
            level="info",
            message=self._format_tool_display(tool_name),
            source="agent",
            status="tool_use",
            tool_name=tool_name,
        )

        return True

    async def on_tool_result(
        self,
        tool_name: str,
        tool_result: Any,
        tool_id: str,
    ) -> None:
        """工具调用结果 - 推送日志"""
        result_str = str(tool_result)[:200]
        logger.info(f"[🐍 Hook] 📋 on_tool_result: {tool_name} -> {result_str[:80]}...")
        friendly = tool_name.replace("_", " ")
        await self._ws_manager.broadcast_log_entry(
            level="info",
            message=f"✅ {friendly} 执行完毕",
            source="agent",
            status="tool_result",
            tool_name=tool_name,
        )

    # ===== 错误 =====

    async def on_error(self, task_id: str, error: str) -> None:
        """任务错误 - 推送日志"""
        logger.error(f"[🐍 Hook] ❌ on_error: {task_id[:8]}... - {error[:100]}")
        await self._ws_manager.broadcast_log_entry(
            level="error",
            message=f"❌ {error[:100]}",
            source="agent",
            status="error",
        )

    # ===== 审批响应处理 =====

    def _on_approval_response(self, response_data: dict) -> None:
        """处理前端的审批响应

        由 AgentWSManager 回调，在消息循环中调用。

        Args:
            response_data: approval:response 的 data 字段
        """
        approval_id = response_data.get("id")
        if not approval_id:
            logger.warning("[WebSocketHook] 审批响应缺少 id")
            return

        future = self._pending_approvals.pop(approval_id, None)
        if not future:
            logger.warning(
                f"[WebSocketHook] 未知审批响应: approval_id={approval_id}"
            )
            return

        if future.done():
            return

        approved = response_data.get("approved", False)
        future.set_result(approved)

        logger.info(
            f"[WebSocketHook] 审批响应已处理: approval_id={approval_id}, "
            f"approved={approved}"
        )

    # ===== Panel HTML 推送 =====

    def _push_panel_html(self, result: TaskResult) -> None:
        """推送 panel_html 到前端 HTML 窗口

        使用 html:show 消息类型。
        """
        panel_html = result.panel_html
        if not panel_html:
            return

        # 构造 HTML 内容
        if isinstance(panel_html, dict):
            html_content = panel_html.get("html", "")
            duration = panel_html.get("duration", 0)
        else:
            # 字符串直接作为 HTML
            html_content = str(panel_html)
            duration = 0

        if not html_content:
            return

        logger.info(
            f"[WebSocketHook] 推送 HTML 面板: "
            f"task_id={result.task_id[:8]}..., len={len(html_content)}"
        )

        # 异步推送（需要事件循环）
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                asyncio.create_task(
                    self._ws_manager.broadcast_html_show(
                        html=html_content,
                        duration=duration,
                    )
                )
            else:
                logger.warning(
                    "[WebSocketHook] 事件循环未运行，无法推送 HTML 面板"
                )
        except RuntimeError:
            logger.warning(
                "[WebSocketHook] 无法获取事件循环，跳过 HTML 面板推送"
            )