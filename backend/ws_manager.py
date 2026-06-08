"""
WebSocket 管理器

管理 WebSocket 连接，提供消息广播功能。
实现 WebSocketHook 所需的 AgentWSManager 接口。
"""

import asyncio
import json
from typing import Set, Optional, Callable, Dict, Any
from loguru import logger

from .message_types import (
    MessageType,
    create_log_message,
    create_scene_log_show_message,
    create_scene_log_hide_message,
    create_approval_request_message,
    create_approval_cancel_message,
    create_html_show_message,
    create_task_result_message,
    create_system_error_message,
    TaskResultData,
)


class AgentWSManager:
    """Agent WebSocket 管理器
    
    管理所有 WebSocket 连接，提供消息广播功能。
    
    使用方式：
        ws_manager = AgentWSManager()
        
        # 添加连接
        ws_manager.add_connection(websocket)
        
        # 广播消息
        await ws_manager.broadcast_log_entry("info", "Hello")
        
        # 移除连接
        ws_manager.remove_connection(websocket)
    """
    
    def __init__(self):
        """初始化 WebSocket 管理器"""
        # 所有活跃的 WebSocket 连接
        self._connections: Set = set()
        
        # 审批响应回调
        self._on_approval_response: Optional[Callable[[dict], None]] = None
        
        # 消息处理回调（用于处理前端发来的消息）
        self._message_handlers: Dict[str, Callable] = {}
        
        logger.info("[AgentWSManager] 初始化完成")
    
    # ===== 连接管理 =====
    
    def add_connection(self, websocket) -> None:
        """添加 WebSocket 连接"""
        self._connections.add(websocket)
        logger.info(f"[AgentWSManager] 新连接，当前连接数: {len(self._connections)}")
    
    def remove_connection(self, websocket) -> None:
        """移除 WebSocket 连接"""
        self._connections.discard(websocket)
        logger.info(f"[AgentWSManager] 连接断开，当前连接数: {len(self._connections)}")
    
    def get_connection_count(self) -> int:
        """获取当前连接数"""
        return len(self._connections)
    
    # ===== 回调注册 =====
    
    def set_on_approval_response(self, callback: Callable[[dict], None]) -> None:
        """设置审批响应回调
        
        Args:
            callback: 回调函数，接收 response_data 字典
        """
        self._on_approval_response = callback
        logger.debug("[AgentWSManager] 已设置审批响应回调")
    
    def register_message_handler(self, msg_type: str, handler: Callable) -> None:
        """注册消息处理器
        
        Args:
            msg_type: 消息类型
            handler: 处理函数
        """
        self._message_handlers[msg_type] = handler
    
    # ===== 消息广播 =====
    
    async def broadcast(self, message: str) -> None:
        """广播消息到所有连接
        
        Args:
            message: JSON 格式的消息字符串
        """
        if not self._connections:
            logger.debug("[AgentWSManager] 无连接，跳过广播")
            return
        
        # 向所有连接发送消息
        disconnected = set()
        for ws in self._connections:
            try:
                await ws.send(message)
            except Exception as e:
                logger.warning(f"[AgentWSManager] 发送失败: {e}")
                disconnected.add(ws)
        
        # 清理断开的连接
        for ws in disconnected:
            self._connections.discard(ws)
    
    async def broadcast_log_entry(
        self,
        level: str,
        message: str,
        source: str = "agent",
        extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        """广播日志条目
        
        Args:
            level: 日志级别 (debug, info, warning, error)
            message: 日志消息
            source: 来源 (agent, system, user)
            extra: 额外信息
        """
        msg = create_log_message(
            level=level,
            message=message,
            source=source,
            extra=extra,
        )
        await self.broadcast(msg)
        logger.debug(f"[AgentWSManager] 广播日志: [{level}] {message[:50]}...")
    
    async def broadcast_scene_log_show(
        self,
        position: str = "top-right",
        opacity: float = 0.8,
        title: Optional[str] = None,
    ) -> None:
        """广播显示日志窗口消息
        
        Args:
            position: 窗口位置
            opacity: 透明度
            title: 窗口标题
        """
        msg = create_scene_log_show_message(
            position=position,
            opacity=opacity,
            title=title,
        )
        await self.broadcast(msg)
        logger.debug(f"[AgentWSManager] 广播显示日志窗口: position={position}")
    
    async def broadcast_scene_log_hide(self) -> None:
        """广播隐藏日志窗口消息"""
        msg = create_scene_log_hide_message()
        await self.broadcast(msg)
        logger.debug("[AgentWSManager] 广播隐藏日志窗口")
    
    async def broadcast_approval_request(
        self,
        id: str,
        title: str,
        content: str,
        type: str = "confirm",
        timeout: int = 60000,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """广播审批请求
        
        Args:
            id: 审批 ID
            title: 标题
            content: 内容
            type: 类型 (confirm, select, input)
            timeout: 超时时间（毫秒）
            metadata: 元数据
        """
        msg = create_approval_request_message(
            id=id,
            title=title,
            content=content,
            timeout=timeout,
            metadata=metadata,
        )
        await self.broadcast(msg)
        logger.info(f"[AgentWSManager] 广播审批请求: id={id}, title={title}")
    
    async def broadcast_approval_cancel(
        self,
        id: str,
        reason: str = "",
    ) -> None:
        """广播取消审批消息
        
        Args:
            id: 审批 ID
            reason: 取消原因
        """
        msg = create_approval_cancel_message(id=id, reason=reason)
        await self.broadcast(msg)
        logger.info(f"[AgentWSManager] 广播取消审批: id={id}, reason={reason}")
    
    async def broadcast_html_show(
        self,
        html: str,
        duration: int = 0,
    ) -> None:
        """广播显示 HTML 面板消息
        
        Args:
            html: HTML 内容
            duration: 显示时长（毫秒），0 表示不自动关闭
        """
        msg = create_html_show_message(html=html, duration=duration)
        await self.broadcast(msg)
        logger.debug(f"[AgentWSManager] 广播 HTML 面板: len={len(html)}, duration={duration}")
    
    async def broadcast_task_result(self, result: TaskResultData) -> None:
        """广播任务结果
        
        Args:
            result: 任务结果数据
        """
        msg = create_task_result_message(result)
        await self.broadcast(msg)
        logger.debug(f"[AgentWSManager] 广播任务结果: task_id={result.task_id[:8]}...")
    
    async def broadcast_system_error(
        self,
        error: str,
        details: Optional[Dict] = None,
    ) -> None:
        """广播系统错误消息
        
        Args:
            error: 错误消息
            details: 错误详情
        """
        msg = create_system_error_message(error=error, details=details)
        await self.broadcast(msg)
        logger.error(f"[AgentWSManager] 广播系统错误: {error}")
    
    # ===== 消息处理 =====
    
    async def handle_message(self, message: str) -> None:
        """处理前端发来的消息
        
        Args:
            message: JSON 格式的消息字符串
        """
        try:
            data = json.loads(message)
            msg_type = data.get("type", "")
            msg_data = data.get("data", {})
            
            logger.info(f"[WS] 📨 路由消息: type={msg_type}, data={json.dumps(msg_data, ensure_ascii=False)[:200]}")
            
            # 处理审批响应
            if msg_type == MessageType.APPROVAL_RESPONSE:
                if self._on_approval_response:
                    logger.info(f"[WS] 🔄 审批响应 → 回调 WebSocketHook")
                    self._on_approval_response(msg_data)
                return
            
            # 调用注册的处理器
            handler = self._message_handlers.get(msg_type)
            if handler:
                logger.info(f"[WS] ➡️ 调用处理器: {msg_type}")
                await handler(msg_data)
            else:
                logger.warning(f"[AgentWSManager] 未知消息类型: {msg_type}")
                
        except json.JSONDecodeError as e:
            logger.error(f"[AgentWSManager] 消息解析失败: {e}")
        except Exception as e:
            logger.exception(f"[AgentWSManager] 消息处理异常: {e}")


# ===== 全局实例 =====

_ws_manager: Optional[AgentWSManager] = None


def get_ws_manager() -> AgentWSManager:
    """获取 WebSocket 管理器实例"""
    global _ws_manager
    if _ws_manager is None:
        _ws_manager = AgentWSManager()
    return _ws_manager