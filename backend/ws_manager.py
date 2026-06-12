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
    create_image_show_message,
    create_image_upload_response,
    TaskResultData,
)
from .image_cache import get_image_cache
from . import vision_service
from . import tool_context as ctx
from .config import get_config, reload_config

# 导入 MessageType 用于消息路由
from .message_types import MessageType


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
    
    # ===== 图片相关 =====
    
    async def broadcast_image_show(
        self,
        image_id: str,
        thumbnail: str,
        width: int,
        height: int,
        source: str = "system",
        format: str = "webp",
    ) -> None:
        """广播图片展示消息
        
        Args:
            image_id: 图片 ID
            thumbnail: 缩略图 Base64
            width: 原图宽度
            height: 原图高度
            source: 来源 (user/system)
            format: 图片格式
        """
        msg = create_image_show_message(
            image_id=image_id,
            thumbnail=thumbnail,
            width=width,
            height=height,
            source=source,
            format=format,
        )
        await self.broadcast(msg)
        logger.debug(
            f"[AgentWSManager] 广播图片展示: id={image_id}, "
            f"source={source}, {width}x{height}"
        )
    
    async def handle_image_upload(self, data: dict) -> None:
        """处理图片上传
        
        将图片存入内存缓存，返回 image_id 给前端确认。
        
        Args:
            data: 上传数据，包含:
                - image_id: 图片唯一标识
                - base64_data: 720p 原图 Base64
                - width: 原图宽度
                - height: 原图高度
                - thumbnail: 缩略图 Base64
                - format: 图片格式
        """
        image_id = data.get("image_id", "")
        base64_data = data.get("base64_data", "")
        width = data.get("width", 0)
        height = data.get("height", 0)
        thumbnail = data.get("thumbnail", "")
        format = data.get("format", "webp")
        
        if not image_id or not base64_data:
            logger.warning("[AgentWSManager] 图片上传数据不完整")
            return
        
        cache = get_image_cache()
        cache.set(
            image_id=image_id,
            base64_data=base64_data,
            width=width,
            height=height,
            thumbnail=thumbnail,
            format=format,
        )
        
        # 向前端确认上传成功
        response = create_image_upload_response(image_id, success=True)
        for ws in self._connections:
            try:
                await ws.send(response)
            except Exception as e:
                logger.warning(f"[AgentWSManager] 上传确认发送失败: {e}")
        
        logger.info(
            f"[AgentWSManager] 图片已缓存: id={image_id}, "
            f"{width}x{height}, format={format}, "
            f"data={len(base64_data) // 1024}KB, "
            f"total={cache.count}张, {cache.total_mb:.1f}MB"
        )
    
    async def handle_image_request(self, data: dict) -> None:
        """处理请求原图
        
        前端点击缩略图时请求获取 720p 原图。
        
        Args:
            data: 请求数据，包含:
                - image_id: 图片 ID
        """
        image_id = data.get("image_id", "")
        if not image_id:
            return
        
        cache = get_image_cache()
        full_data = cache.get(image_id)
        
        if full_data:
            # 返回原图数据
            response = json.dumps({
                "type": MessageType.IMAGE_REQUEST,
                "data": {
                    "image_id": image_id,
                    "base64_data": full_data["base64_data"],
                    "width": full_data["width"],
                    "height": full_data["height"],
                    "format": full_data["format"],
                },
                "timestamp": __import__("time").time(),
            }, ensure_ascii=False)
            
            for ws in self._connections:
                try:
                    await ws.send(response)
                except Exception as e:
                    logger.warning(f"[AgentWSManager] 原图发送失败: {e}")
            
            logger.debug(f"[AgentWSManager] 返回原图: id={image_id}")
        else:
            logger.warning(f"[AgentWSManager] 图片不存在或已过期: id={image_id}")
    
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
            
            # 处理 Vision 服务消息（内置路由，无需注册）
            if msg_type == MessageType.VISION_STATUS:
                await self._handle_vision_status()
                return
            elif msg_type == MessageType.VISION_START:
                await self._handle_vision_start(msg_data)
                return
            elif msg_type == MessageType.VISION_STOP:
                await self._handle_vision_stop()
                return
            elif msg_type == MessageType.VISION_PORT:
                await self._handle_vision_port(msg_data)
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

    # ===== Vision 服务消息处理 =====

    async def _handle_vision_status(self) -> None:
        """处理 vision 状态查询"""
        status = vision_service.get_vision_status()
        # 更新 tool_context 中的状态
        ctx.set_vision_state(
            enabled=status["available"],
            running=status["running"],
            port=status["port"] if status["port"] > 0 else get_config().vision_port,
        )
        # 返回状态给前端
        response = json.dumps({
            "type": MessageType.VISION_STATUS,
            "data": {
                "available": status["available"],
                "running": status["running"],
                "port": status["port"] if status["port"] > 0 else get_config().vision_port,
                "pid": status["pid"],
            },
            "timestamp": __import__("time").time(),
        }, ensure_ascii=False)
        for ws in self._connections:
            try:
                await ws.send(response)
            except Exception as e:
                logger.warning(f"[AgentWSManager] vision 状态发送失败: {e}")
        logger.info(f"[WS] 📤 vision 状态: {status}")

    async def _handle_vision_start(self, data: dict) -> None:
        """处理启动 vision 服务请求（异步，不阻塞事件循环）"""
        port = data.get("port", get_config().vision_port)
        logger.info(f"[WS] 🚀 收到启动 vision 请求，端口: {port}")

        # 立刻回复 vision:start 表示"正在启动"，不阻塞
        pending_response = json.dumps({
            "type": MessageType.VISION_START,
            "data": {
                "success": None,
                "message": "正在启动...",
                "port": port,
                "pid": None,
            },
            "timestamp": __import__("time").time(),
        }, ensure_ascii=False)
        for ws in self._connections:
            try:
                await ws.send(pending_response)
            except Exception as e:
                logger.warning(f"[AgentWSManager] vision start pending 发送失败: {e}")

        # 后台异步启动（不阻塞事件循环）
        result = await vision_service.start_vision_service_async(port=port)
        
        if result["success"]:
            # 更新配置
            config = get_config()
            config.vision_enabled = True
            config.vision_port = port
            # 更新 tool_context
            ctx.set_vision_state(enabled=True, running=True, port=port)
            # 持久化到 settings.json
            self._save_vision_config(True, port)
        else:
            ctx.set_vision_state(enabled=True, running=False, port=port)

        # 返回最终结果
        response = json.dumps({
            "type": MessageType.VISION_START,
            "data": result,
            "timestamp": __import__("time").time(),
        }, ensure_ascii=False)
        for ws in self._connections:
            try:
                await ws.send(response)
            except Exception as e:
                logger.warning(f"[AgentWSManager] vision start 发送失败: {e}")

        # 广播状态变化
        await self._broadcast_vision_changed()

    async def _handle_vision_stop(self) -> None:
        """处理停止 vision 服务请求"""
        logger.info("[WS] 🛑 收到停止 vision 请求")

        result = vision_service.stop_vision_service()
        
        if result["success"]:
            # 更新配置
            config = get_config()
            config.vision_enabled = False
            # 更新 tool_context
            ctx.set_vision_state(enabled=False, running=False, port=config.vision_port)
            # 持久化到 settings.json
            self._save_vision_config(False, config.vision_port)

        # 返回结果
        response = json.dumps({
            "type": MessageType.VISION_STOP,
            "data": result,
            "timestamp": __import__("time").time(),
        }, ensure_ascii=False)
        for ws in self._connections:
            try:
                await ws.send(response)
            except Exception as e:
                logger.warning(f"[AgentWSManager] vision stop 发送失败: {e}")

        # 广播状态变化
        await self._broadcast_vision_changed()

    async def _handle_vision_port(self, data: dict) -> None:
        """处理更新端口配置请求"""
        port = data.get("port", 8080)
        logger.info(f"[WS] 🔌 更新 vision 端口: {port}")

        config = get_config()
        config.vision_port = port
        # 持久化
        self._save_vision_config(config.vision_enabled, port)

        response = json.dumps({
            "type": MessageType.VISION_PORT,
            "data": {"success": True, "port": port},
            "timestamp": __import__("time").time(),
        }, ensure_ascii=False)
        for ws in self._connections:
            try:
                await ws.send(response)
            except Exception as e:
                logger.warning(f"[AgentWSManager] vision port 发送失败: {e}")

    async def _broadcast_vision_changed(self) -> None:
        """广播 vision 状态变化到前端"""
        status = vision_service.get_vision_status()
        response = json.dumps({
            "type": MessageType.VISION_CHANGED,
            "data": {
                "available": status["available"],
                "running": status["running"],
                "port": status["port"] if status["port"] > 0 else get_config().vision_port,
                "pid": status["pid"],
            },
            "timestamp": __import__("time").time(),
        }, ensure_ascii=False)
        for ws in self._connections:
            try:
                await ws.send(response)
            except Exception as e:
                logger.warning(f"[AgentWSManager] vision changed 发送失败: {e}")

    def _save_vision_config(self, enabled: bool, port: int) -> None:
        """保存 vision 配置到 settings.json"""
        try:
            config = get_config()
            settings_path = config.settings_file_path
            if settings_path.exists():
                settings = json.loads(settings_path.read_text())
            else:
                settings = {}

            # 确保 taskAgent 段存在
            if "taskAgent" not in settings:
                settings["taskAgent"] = {}

            settings["taskAgent"]["visionEnabled"] = enabled
            settings["taskAgent"]["visionPort"] = port

            settings_path.write_text(
                json.dumps(settings, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            logger.info(f"[Config] Vision 配置已保存: enabled={enabled}, port={port}")
        except Exception as e:
            logger.warning(f"[Config] Vision 配置保存失败: {e}")


# ===== 全局实例 =====

_ws_manager: Optional[AgentWSManager] = None


def get_ws_manager() -> AgentWSManager:
    """获取 WebSocket 管理器实例"""
    global _ws_manager
    if _ws_manager is None:
        _ws_manager = AgentWSManager()
    return _ws_manager