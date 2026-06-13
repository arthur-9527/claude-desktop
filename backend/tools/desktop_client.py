"""
桌面控制客户端

通过 WebSocket 与 Electron 前端通信，实现桌面控制功能。
所有操作通过 WebSocket 发送到前端，前端通过 Electron IPC 调用 nut-js 执行。
"""

import asyncio
import json
from typing import Optional, Dict, Any, Tuple
from loguru import logger

from backend.server.ws_manager import get_ws_manager


class DesktopClient:
    """桌面控制客户端
    
    通过 WebSocket 向后端发送桌面控制请求，由前端 Electron 执行实际操作。
    使用归一化坐标系统 (0-1000) 适配不同分辨率。
    """

    def __init__(self):
        """初始化桌面客户端"""
        self._ws_manager = None
        self._response_futures: Dict[str, asyncio.Future] = {}
        self._request_counter = 0

    def _get_ws(self):
        """获取 WebSocket 管理器"""
        if self._ws_manager is None:
            self._ws_manager = get_ws_manager()
        return self._ws_manager

    def _next_request_id(self) -> str:
        """生成下一个请求 ID"""
        self._request_counter += 1
        return f"desktop_{self._request_counter}_{id(self)}"

    async def _send_and_wait(self, action_type: str, payload: dict, timeout: float = 10.0) -> dict:
        """发送桌面控制请求并等待响应
        
        Args:
            action_type: 消息类型（MessageType 中的桌面控制类型）
            payload: 请求参数
            timeout: 超时时间（秒）
        
        Returns:
            响应字典，包含 success 和 data/error 字段
        """
        ws = self._get_ws()
        conn_count = ws.get_connection_count()
        logger.info(f"[🖥️ DesktopClient] 📤 _send_and_wait 开始: action={action_type}, payload={json.dumps(payload, ensure_ascii=False)[:200]}, connections={conn_count}, timeout={timeout}s")
        
        if conn_count == 0:
            logger.error(f"[🖥️ DesktopClient] ❌ 无活跃 WebSocket 连接，无法发送桌面控制请求: {action_type}")
            return {"success": False, "error": "无活跃的 WebSocket 连接"}

        request_id = self._next_request_id()
        logger.info(f"[🖥️ DesktopClient] 📤 请求ID: {request_id}")

        # 创建等待响应的 Future
        future: asyncio.Future = asyncio.get_event_loop().create_future()
        self._response_futures[request_id] = future

        try:
            # 发送请求
            message = json.dumps({
                "type": action_type,
                "data": payload,
                "requestId": request_id,
                "timestamp": __import__("time").time(),
            }, ensure_ascii=False)

            logger.info(f"[🖥️ DesktopClient] 📤 → WS broadcast: type={action_type}, requestId={request_id}, payload_keys={list(payload.keys())}")
            await ws.broadcast(message)
            logger.info(f"[🖥️ DesktopClient] 📤 WS broadcast 完成, 等待响应...")

            # 等待响应
            try:
                result = await asyncio.wait_for(future, timeout=timeout)
                logger.info(f"[🖥️ DesktopClient] 📥 ← 收到响应: requestId={request_id}, success={result.get('success')}, data_keys={list(result.get('data', {}).keys()) if result.get('data') else 'N/A'}")
                return result
            except asyncio.TimeoutError:
                logger.error(f"[🖥️ DesktopClient] ⏰ 请求超时 ({timeout}s): action={action_type}, requestId={request_id}")
                return {"success": False, "error": f"操作超时 ({timeout}s)"}

        finally:
            self._response_futures.pop(request_id, None)
            logger.debug(f"[🖥️ DesktopClient] 🔚 _send_and_wait 结束: requestId={request_id}")

    def handle_response(self, request_id: str, result: dict) -> None:
        """处理来自前端的响应
        
        Args:
            request_id: 请求 ID
            result: 响应结果
        """
        future = self._response_futures.get(request_id)
        if future and not future.done():
            future.set_result(result)

    # ===== 截图 =====

    async def screenshot(
        self,
        quality: int = 60,
        max_width: int = 1366,
        max_height: int = 768,
    ) -> dict:
        """获取屏幕截图
        
        Args:
            quality: JPEG 压缩质量 (0-100)
            max_width: 最大宽度
            max_height: 最大高度
        
        Returns:
            {"success": True, "data": {"base64": "...", "width": 1366, "height": 768}}
            或 {"success": False, "error": "错误信息"}
        """
        return await self._send_and_wait("desktop:screenshot", {
            "quality": quality,
            "maxWidth": max_width,
            "maxHeight": max_height,
        })

    # ===== 屏幕信息 =====

    async def screen_info(self) -> dict:
        """获取屏幕信息
        
        Returns:
            {"success": True, "data": {"width": 1920, "height": 1080, "scaleFactor": 1.0, ...}}
        """
        return await self._send_and_wait("desktop:screen:info", {})

    # ===== 鼠标操作 =====

    async def mouse_move(self, x: int, y: int) -> dict:
        """移动鼠标到归一化坐标 (0-1000)
        
        Args:
            x: 归一化 X 坐标
            y: 归一化 Y 坐标
        
        Returns:
            {"success": True} 或 {"success": False, "error": "..."}
        """
        return await self._send_and_wait("desktop:mouse:move", {"x": x, "y": y})

    async def mouse_drag(self, x: int, y: int) -> dict:
        """鼠标拖拽到归一化坐标
        
        Args:
            x: 归一化 X 坐标
            y: 归一化 Y 坐标
        """
        return await self._send_and_wait("desktop:mouse:drag", {"x": x, "y": y})

    async def mouse_scroll(self, direction: str, amount: int = 1) -> dict:
        """鼠标滚轮滚动
        
        Args:
            direction: 方向 "up"/"down"/"left"/"right"
            amount: 滚动量
        """
        return await self._send_and_wait("desktop:mouse:scroll", {
            "direction": direction,
            "amount": amount,
        })

    async def mouse_left_click(self, x: Optional[int] = None, y: Optional[int] = None) -> dict:
        """鼠标左键点击
        
        Args:
            x, y: 可选归一化坐标
        """
        payload = {}
        if x is not None and y is not None:
            payload["x"] = x
            payload["y"] = y
        return await self._send_and_wait("desktop:mouse:leftClick", payload)

    async def mouse_right_click(self, x: Optional[int] = None, y: Optional[int] = None) -> dict:
        """鼠标右键点击
        
        Args:
            x, y: 可选归一化坐标
        """
        payload = {}
        if x is not None and y is not None:
            payload["x"] = x
            payload["y"] = y
        return await self._send_and_wait("desktop:mouse:rightClick", payload)

    async def mouse_double_click(self, x: Optional[int] = None, y: Optional[int] = None) -> dict:
        """鼠标双击
        
        Args:
            x, y: 可选归一化坐标
        """
        payload = {}
        if x is not None and y is not None:
            payload["x"] = x
            payload["y"] = y
        return await self._send_and_wait("desktop:mouse:doubleClick", payload)

    async def mouse_press_left(self) -> dict:
        """按下鼠标左键（拖拽开始）"""
        return await self._send_and_wait("desktop:mouse:pressLeft", {})

    async def mouse_release_left(self) -> dict:
        """释放鼠标左键（拖拽结束）"""
        return await self._send_and_wait("desktop:mouse:releaseLeft", {})

    async def mouse_position(self) -> dict:
        """获取鼠标位置（归一化坐标 0-1000）
        
        Returns:
            {"success": True, "data": {"x": 500, "y": 300}}
        """
        return await self._send_and_wait("desktop:mouse:position", {})

    # ===== 键盘操作 =====

    async def keyboard_type(self, text: str) -> dict:
        """输入文本
        
        Args:
            text: 要输入的文本
        """
        return await self._send_and_wait("desktop:keyboard:type", {"text": text})

    async def keyboard_hotkey(self, *keys: str) -> dict:
        """发送快捷键
        
        Args:
            *keys: 按键名称列表，如 "ControlLeft", "C"
        """
        return await self._send_and_wait("desktop:keyboard:hotkey", {"keys": list(keys)})

    async def keyboard_press(self, key: str) -> dict:
        """按下按键
        
        Args:
            key: 按键名称
        """
        return await self._send_and_wait("desktop:keyboard:press", {"key": key})

    async def keyboard_release(self, key: str) -> dict:
        """释放按键
        
        Args:
            key: 按键名称
        """
        return await self._send_and_wait("desktop:keyboard:release", {"key": key})


# 全局实例
_desktop_client: Optional[DesktopClient] = None


def get_desktop_client() -> DesktopClient:
    """获取桌面客户端全局实例"""
    global _desktop_client
    if _desktop_client is None:
        _desktop_client = DesktopClient()
    return _desktop_client