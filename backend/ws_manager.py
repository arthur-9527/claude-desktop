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
from .config import get_config
from .skill_manager import init_skill_manager, get_skill_manager, get_skill_manager_safe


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
        """广播消息到所有连接（并发发送）
        
        Args:
            message: JSON 格式的消息字符串
        """
        if not self._connections:
            logger.debug("[AgentWSManager] 无连接，跳过广播")
            return
        
        # 并发发送到所有连接
        async def _send_one(ws) -> bool:
            try:
                await ws.send(message)
                return True
            except Exception:
                return False
        
        results = await asyncio.gather(*[_send_one(ws) for ws in self._connections], return_exceptions=True)
        
        # 清理断开的连接
        for ws, ok in zip(list(self._connections)[:len(results)], results):
            if not ok:
                self._connections.discard(ws)
    
    async def broadcast_log_entry(
        self,
        level: str,
        message: str,
        source: str = "agent",
        status: str = "",
        tool_name: str = "",
        extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        """广播日志条目

        Args:
            level: 日志级别 (debug, info, warning, error)
            message: 前端直接渲染的展示文本（含 emoji）
            source: 来源 (agent, system, user)
            status: 状态类型 (thinking, tool_use, tool_result, text, running, complete, error)
            tool_name: 工具名称
            extra: 额外信息
        """
        msg = create_log_message(
            level=level,
            message=message,
            source=source,
            status=status,
            tool_name=tool_name,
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
            
            # 处理 Skills 管理消息（通用路由，统一管理所有 skills）
            if msg_type == MessageType.SKILLS_LIST:
                await self._handle_skills_list()
                return
            elif msg_type == MessageType.SKILLS_TOGGLE:
                await self._handle_skills_toggle(msg_data)
                return
            elif msg_type == MessageType.SKILLS_CONFIG:
                await self._handle_skills_config(msg_data)
                return
            elif msg_type == MessageType.SKILLS_START:
                await self._handle_skills_start(msg_data)
                return
            elif msg_type == MessageType.SKILLS_STOP:
                await self._handle_skills_stop(msg_data)
                return

            # 处理技能级别配置管理
            elif msg_type == MessageType.SKILL_CONFIG_LIST:
                await self._handle_skill_config_list()
                return
            elif msg_type == MessageType.SKILL_CONFIG_GET:
                await self._handle_skill_config_get(msg_data)
                return
            elif msg_type == MessageType.SKILL_CONFIG_SET:
                await self._handle_skill_config_set(msg_data)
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

    # ===== Skills 通用消息处理 =====

    async def _handle_skills_list(self) -> None:
        """处理 skills 列表请求
        
        返回所有 categories 的元数据、配置状态和运行时状态。
        前端根据此信息动态渲染设置面板。
        """
        try:
            manager = get_skill_manager_safe()
            if not manager:
                config = get_config()
                init_skill_manager(
                    skills_dir=config.skills_dir_path,
                    config_dir=config.claude_dir_path,
                )
                manager = get_skill_manager()

            categories = manager.get_categories_with_status()

            response = json.dumps({
                "type": MessageType.SKILLS_LIST,
                "data": {"skills": categories},
                "timestamp": __import__("time").time(),
            }, ensure_ascii=False)
            for ws in self._connections:
                try:
                    await ws.send(response)
                except Exception as e:
                    logger.warning(f"[AgentWSManager] skills list 发送失败: {e}")

            logger.info(f"[WS] 📤 categories 列表: {len(categories)} 个")
        except Exception as e:
            logger.exception(f"[WS] categories 列表获取失败: {e}")

    async def _handle_skills_toggle(self, data: dict) -> None:
        """处理 category 启用/禁用
        
        Args:
            data: {"name": str, "enabled": bool}
        """
        try:
            cat_name = data.get("name", "")
            enabled = data.get("enabled", False)

            if not cat_name:
                logger.warning("[WS] skills:toggle 缺少 name 参数")
                return

            manager = get_skill_manager_safe()
            if not manager:
                logger.warning("[WS] SkillManager 未初始化")
                return

            logger.info(f"[WS] 🔄 skills:toggle: {cat_name} → {'启用' if enabled else '禁用'}")

            # 更新配置
            manager.set_category_enabled(cat_name, enabled)

            # 构建响应数据
            response_data = {
                "name": cat_name,
                "enabled": enabled,
                "success": True,
            }

            # 如果是服务型 category，同步启动/停止服务
            if manager.is_service_category(cat_name):
                if enabled:
                    result = manager.start_service(cat_name)
                else:
                    result = manager.stop_service(cat_name)
                response_data["service_result"] = result

            # 发送响应到前端
            response = json.dumps({
                "type": MessageType.SKILLS_TOGGLE,
                "data": response_data,
                "timestamp": __import__("time").time(),
            }, ensure_ascii=False)
            for ws in self._connections:
                try:
                    await ws.send(response)
                except Exception as e:
                    logger.warning(f"[AgentWSManager] skills toggle 发送失败: {e}")

            # 广播状态变化
            await self._broadcast_skills_changed()

        except Exception as e:
            logger.exception(f"[WS] skills:toggle 处理失败: {e}")

    async def _handle_skills_config(self, data: dict) -> None:
        """处理 category 配置更新
        
        Args:
            data: {"name": str, "config": {"key": value, ...}}
        """
        try:
            cat_name = data.get("name", "")
            config = data.get("config", {})

            if not cat_name:
                logger.warning("[WS] skills:config 缺少 name 参数")
                return

            manager = get_skill_manager_safe()
            if not manager:
                logger.warning("[WS] SkillManager 未初始化")
                return

            logger.info(f"[WS] 🔧 skills:config: {cat_name}, config={config}")

            manager.set_category_config(cat_name, config)

            response = json.dumps({
                "type": MessageType.SKILLS_CONFIG,
                "data": {"success": True, "name": cat_name},
                "timestamp": __import__("time").time(),
            }, ensure_ascii=False)
            for ws in self._connections:
                try:
                    await ws.send(response)
                except Exception as e:
                    logger.warning(f"[AgentWSManager] skills config 发送失败: {e}")

        except Exception as e:
            logger.exception(f"[WS] skills:config 处理失败: {e}")

    async def _handle_skills_start(self, data: dict) -> None:
        """处理启动服务型 category 请求
        
        Args:
            data: {"name": str, "config": {"port": 8889, ...}}
        """
        try:
            cat_name = data.get("name", "")
            cat_config = data.get("config", {})

            if not cat_name:
                logger.warning("[WS] skills:start 缺少 name 参数")
                return

            manager = get_skill_manager_safe()
            if not manager:
                logger.warning("[WS] SkillManager 未初始化")
                return

            if not manager.is_service_category(cat_name):
                logger.warning(f"[WS] {cat_name} 不是服务型 category")
                return

            logger.info(f"[WS] 🚀 skills:start: {cat_name}, config={cat_config}")

            # 更新配置中的端口等参数
            for key, value in cat_config.items():
                manager.set_category_config_value(cat_name, key, value)

            # 发送"正在启动"状态
            pending = json.dumps({
                "type": MessageType.SKILLS_START,
                "data": {
                    "name": cat_name,
                    "success": None,
                    "message": "正在启动...",
                },
                "timestamp": __import__("time").time(),
            }, ensure_ascii=False)
            for ws in self._connections:
                try:
                    await ws.send(pending)
                except Exception as e:
                    logger.warning(f"[AgentWSManager] skills start pending 发送失败: {e}")

            result = manager.start_service(cat_name)

            if result.get("success"):
                manager.set_category_enabled(cat_name, True)

            response = json.dumps({
                "type": MessageType.SKILLS_START,
                "data": {
                    "name": cat_name,
                    **result,
                },
                "timestamp": __import__("time").time(),
            }, ensure_ascii=False)
            for ws in self._connections:
                try:
                    await ws.send(response)
                except Exception as e:
                    logger.warning(f"[AgentWSManager] skills start 发送失败: {e}")

            await self._broadcast_skills_changed()

        except Exception as e:
            logger.exception(f"[WS] skills:start 处理失败: {e}")

    async def _handle_skills_stop(self, data: dict) -> None:
        """处理停止服务型 category 请求
        
        Args:
            data: {"name": str}
        """
        try:
            cat_name = data.get("name", "")

            if not cat_name:
                logger.warning("[WS] skills:stop 缺少 name 参数")
                return

            manager = get_skill_manager_safe()
            if not manager:
                logger.warning("[WS] SkillManager 未初始化")
                return

            if not manager.is_service_category(cat_name):
                logger.warning(f"[WS] {cat_name} 不是服务型 category")
                return

            logger.info(f"[WS] 🛑 skills:stop: {cat_name}")

            result = manager.stop_service(cat_name)

            if result.get("success"):
                manager.set_category_enabled(cat_name, False)

            response = json.dumps({
                "type": MessageType.SKILLS_STOP,
                "data": {
                    "name": cat_name,
                    **result,
                },
                "timestamp": __import__("time").time(),
            }, ensure_ascii=False)
            for ws in self._connections:
                try:
                    await ws.send(response)
                except Exception as e:
                    logger.warning(f"[AgentWSManager] skills stop 发送失败: {e}")

            await self._broadcast_skills_changed()

        except Exception as e:
            logger.exception(f"[WS] skills:stop 处理失败: {e}")

    async def _broadcast_skills_changed(self) -> None:
        """广播 skills 状态变化到前端"""
        try:
            manager = get_skill_manager_safe()
            if not manager:
                return

            categories = manager.get_categories_with_status()

            response = json.dumps({
                "type": MessageType.SKILLS_CHANGED,
                "data": {"skills": categories},
                "timestamp": __import__("time").time(),
            }, ensure_ascii=False)
            for ws in self._connections:
                try:
                    await ws.send(response)
                except Exception as e:
                    logger.warning(f"[AgentWSManager] skills changed 发送失败: {e}")

            logger.info(f"[WS] 📤 skills 状态已广播")
        except Exception as e:
            logger.warning(f"[AgentWSManager] skills changed 广播失败: {e}")

    # ===== Skill 级别配置管理 =====

    async def _handle_skill_config_list(self) -> None:
        """处理获取所有需要配置的 skills 列表"""
        try:
            manager = get_skill_manager_safe()
            if not manager:
                config = get_config()
                init_skill_manager(
                    skills_dir=config.skills_dir_path,
                    config_dir=config.claude_dir_path,
                )
                manager = get_skill_manager()

            skills = manager.get_skills_with_config()

            response = json.dumps({
                "type": MessageType.SKILL_CONFIG_LIST,
                "data": {"skills": skills},
                "timestamp": __import__("time").time(),
            }, ensure_ascii=False)
            for ws in self._connections:
                try:
                    await ws.send(response)
                except Exception as e:
                    logger.warning(f"[AgentWSManager] skill config list 发送失败: {e}")

            logger.info(f"[WS] 📤 技能配置列表: {len(skills)} 个")
        except Exception as e:
            logger.exception(f"[WS] skill config list 获取失败: {e}")

    async def _handle_skill_config_get(self, data: dict) -> None:
        """处理获取单个 skill 配置

        Args:
            data: {"name": str}
        """
        try:
            skill_name = data.get("name", "")
            if not skill_name:
                logger.warning("[WS] skill:config:get 缺少 name 参数")
                return

            manager = get_skill_manager_safe()
            if not manager:
                logger.warning("[WS] SkillManager 未初始化")
                return

            config = manager.get_skill_config(skill_name)

            response = json.dumps({
                "type": MessageType.SKILL_CONFIG_GET,
                "data": {
                    "name": skill_name,
                    "config": config,
                },
                "timestamp": __import__("time").time(),
            }, ensure_ascii=False)
            for ws in self._connections:
                try:
                    await ws.send(response)
                except Exception as e:
                    logger.warning(f"[AgentWSManager] skill config get 发送失败: {e}")

            logger.info(f"[WS] 📤 技能配置: {skill_name}, config={config}")
        except Exception as e:
            logger.exception(f"[WS] skill:config:get 处理失败: {e}")

    async def _handle_skill_config_set(self, data: dict) -> None:
        """处理设置单个 skill 配置

        Args:
            data: {"name": str, "config": {"key": value, ...}}
        """
        try:
            skill_name = data.get("name", "")
            config = data.get("config", {})

            if not skill_name:
                logger.warning("[WS] skill:config:set 缺少 name 参数")
                return

            manager = get_skill_manager_safe()
            if not manager:
                logger.warning("[WS] SkillManager 未初始化")
                return

            logger.info(f"[WS] 💾 skill:config:set: {skill_name}, config={config}")

            manager.set_skill_config(skill_name, config)

            response = json.dumps({
                "type": MessageType.SKILL_CONFIG_SET,
                "data": {
                    "success": True,
                    "name": skill_name,
                },
                "timestamp": __import__("time").time(),
            }, ensure_ascii=False)
            for ws in self._connections:
                try:
                    await ws.send(response)
                except Exception as e:
                    logger.warning(f"[AgentWSManager] skill config set 发送失败: {e}")

            logger.info(f"[WS] ✅ 技能配置已保存: {skill_name}")
        except Exception as e:
            logger.exception(f"[WS] skill:config:set 处理失败: {e}")


# ===== 全局实例 =====

_ws_manager: Optional[AgentWSManager] = None


def get_ws_manager() -> AgentWSManager:
    """获取 WebSocket 管理器实例"""
    global _ws_manager
    if _ws_manager is None:
        _ws_manager = AgentWSManager()
    return _ws_manager