"""
桌面控制 MCP 工具

通过 Claude Agent SDK 的 @tool 装饰器注册桌面控制工具，使 LLM 可以操控本机。
参考 deskagent 的 DesktopClient 设计，使用归一化坐标 (0-1000)。
"""

import json
from typing import Any
from loguru import logger

from .desktop_client import get_desktop_client


def create_desktop_mcp_server():
    """创建桌面控制 MCP Server
    
    注册工具使 LLM 可以：
    - 截图查看屏幕
    - 获取屏幕信息
    - 操控鼠标键盘
    - 获取鼠标位置
    """
    try:
        from claude_agent_sdk import tool, create_sdk_mcp_server

        @tool(
            "desktop_screenshot",
            "Capture current screen screenshot. Max 1366x768, quality 10-80. Returns JPEG image.",            {
                "quality": int,
                "max_width": int,
                "max_height": int,
            },
        )
        async def desktop_screenshot(args):
            logger.info(f"[🖥️ MCP] 📸 desktop_screenshot 被调用: args={json.dumps(args, ensure_ascii=False)}")
            result = await handle_screenshot(args)
            logger.info(f"[🖥️ MCP] 📸 desktop_screenshot 返回: text={result.get('content', [{}])[0].get('text', '')[:200] if result.get('content') else 'N/A'}")
            return result

        @tool(
            "desktop_screen_info",
            "Get screen information including resolution, scale factor, and work area dimensions.",
            {},
        )
        async def desktop_screen_info(args):
            logger.info(f"[🖥️ MCP] 📺 desktop_screen_info 被调用")
            result = await handle_screen_info(args)
            logger.info(f"[🖥️ MCP] 📺 desktop_screen_info 返回: success={result.get('content', [{}])[0].get('text', '')[:100] if result.get('content') else 'N/A'}")
            return result

        @tool(
            "desktop_mouse_move",
            "Move mouse cursor to specified position using normalized coordinates (0-1000). "
            "x=0 is left edge, x=1000 is right edge; y=0 is top edge, y=1000 is bottom edge.",
            {
                "x": int,
                "y": int,
            },
        )
        async def desktop_mouse_move(args):
            logger.info(f"[🖥️ MCP] 🖱️ desktop_mouse_move 被调用: x={args.get('x')}, y={args.get('y')}")
            result = await handle_mouse_move(args)
            logger.info(f"[🖥️ MCP] 🖱️ desktop_mouse_move 返回: {result.get('content', [{}])[0].get('text', '') if result.get('content') else 'N/A'}")
            return result

        @tool(
            "desktop_mouse_click",
            "Click mouse at current position or specified coordinates. "
            "Button can be 'left', 'right', or 'double'. Coordinates use 0-1000 normalized system.",
            {
                "button": str,
                "x": int,
                "y": int,
            },
        )
        async def desktop_mouse_click(args):
            logger.info(f"[🖥️ MCP] 🖱️ desktop_mouse_click 被调用: button={args.get('button')}, x={args.get('x')}, y={args.get('y')}")
            result = await handle_mouse_click(args)
            logger.info(f"[🖥️ MCP] 🖱️ desktop_mouse_click 返回: {result.get('content', [{}])[0].get('text', '') if result.get('content') else 'N/A'}")
            return result

        @tool(
            "desktop_mouse_scroll",
            "Scroll mouse wheel. direction: 'up', 'down', 'left', 'right'. amount: scroll steps.",
            {
                "direction": str,
                "amount": int,
            },
        )
        async def desktop_mouse_scroll(args):
            logger.info(f"[🖥️ MCP] 🖱️ desktop_mouse_scroll 被调用: direction={args.get('direction')}, amount={args.get('amount')}")
            result = await handle_mouse_scroll(args)
            logger.info(f"[🖥️ MCP] 🖱️ desktop_mouse_scroll 返回: {result.get('content', [{}])[0].get('text', '') if result.get('content') else 'N/A'}")
            return result

        @tool(
            "desktop_mouse_drag",
            "Drag from current position to target using normalized coordinates (0-1000). "
            "Call desktop_mouse_press first to start the drag.",
            {
                "x": int,
                "y": int,
            },
        )
        async def desktop_mouse_drag(args):
            logger.info(f"[🖥️ MCP] 🖱️ desktop_mouse_drag 被调用: x={args.get('x')}, y={args.get('y')}")
            result = await handle_mouse_drag(args)
            logger.info(f"[🖥️ MCP] 🖱️ desktop_mouse_drag 返回: {result.get('content', [{}])[0].get('text', '') if result.get('content') else 'N/A'}")
            return result

        @tool(
            "desktop_mouse_press",
            "Press and hold left mouse button (start drag operation).",
            {},
        )
        async def desktop_mouse_press(args):
            logger.info(f"[🖥️ MCP] 🖱️ desktop_mouse_press 被调用")
            result = await handle_mouse_press(args)
            logger.info(f"[🖥️ MCP] 🖱️ desktop_mouse_press 返回: {result.get('content', [{}])[0].get('text', '') if result.get('content') else 'N/A'}")
            return result

        @tool(
            "desktop_mouse_release",
            "Release left mouse button (end drag operation).",
            {},
        )
        async def desktop_mouse_release(args):
            logger.info(f"[🖥️ MCP] 🖱️ desktop_mouse_release 被调用")
            result = await handle_mouse_release(args)
            logger.info(f"[🖥️ MCP] 🖱️ desktop_mouse_release 返回: {result.get('content', [{}])[0].get('text', '') if result.get('content') else 'N/A'}")
            return result

        @tool(
            "desktop_mouse_position",
            "Get current mouse position in normalized coordinates (0-1000).",
            {},
        )
        async def desktop_mouse_position(args):
            logger.info(f"[🖥️ MCP] 🖱️ desktop_mouse_position 被调用")
            result = await handle_mouse_position(args)
            logger.info(f"[🖥️ MCP] 🖱️ desktop_mouse_position 返回: {result.get('content', [{}])[0].get('text', '') if result.get('content') else 'N/A'}")
            return result

        @tool(
            "desktop_keyboard_type",
            "Type text using keyboard. Supports basic text input.",
            {
                "text": str,
            },
        )
        async def desktop_keyboard_type(args):
            logger.info(f"[🖥️ MCP] ⌨️ desktop_keyboard_type 被调用: text={args.get('text', '')[:100]}")
            result = await handle_keyboard_type(args)
            logger.info(f"[🖥️ MCP] ⌨️ desktop_keyboard_type 返回: {result.get('content', [{}])[0].get('text', '') if result.get('content') else 'N/A'}")
            return result

        @tool(
            "desktop_keyboard_hotkey",
            "Send keyboard shortcut (hotkey). Provide key names as array. "
            "Examples: ['ControlLeft', 'C'] for Copy, ['Alt', 'Tab'] for switch window. "
            "Common key names: ControlLeft, Alt, ShiftLeft, MetaLeft, Tab, Escape, Enter, "
            "Backspace, Delete, ArrowUp, ArrowDown, ArrowLeft, ArrowRight, F1-F12, A-Z, 0-9.",
            {
                "keys": list,
            },
        )
        async def desktop_keyboard_hotkey(args):
            logger.info(f"[🖥️ MCP] ⌨️ desktop_keyboard_hotkey 被调用: keys={args.get('keys')}")
            result = await handle_keyboard_hotkey(args)
            logger.info(f"[🖥️ MCP] ⌨️ desktop_keyboard_hotkey 返回: {result.get('content', [{}])[0].get('text', '') if result.get('content') else 'N/A'}")
            return result

        @tool(
            "desktop_keyboard_press",
            "Press and hold a keyboard key. Use desktop_keyboard_release to release.",
            {
                "key": str,
            },
        )
        async def desktop_keyboard_press(args):
            logger.info(f"[🖥️ MCP] ⌨️ desktop_keyboard_press 被调用: key={args.get('key')}")
            result = await handle_keyboard_press(args)
            logger.info(f"[🖥️ MCP] ⌨️ desktop_keyboard_press 返回: {result.get('content', [{}])[0].get('text', '') if result.get('content') else 'N/A'}")
            return result

        @tool(
            "desktop_keyboard_release",
            "Release a pressed keyboard key.",
            {
                "key": str,
            },
        )
        async def desktop_keyboard_release(args):
            logger.info(f"[🖥️ MCP] ⌨️ desktop_keyboard_release 被调用: key={args.get('key')}")
            result = await handle_keyboard_release(args)
            logger.info(f"[🖥️ MCP] ⌨️ desktop_keyboard_release 返回: {result.get('content', [{}])[0].get('text', '') if result.get('content') else 'N/A'}")
            return result

        server = create_sdk_mcp_server(
            name="desktop-control",
            version="1.0.0",
            tools=[
                desktop_screenshot,
                desktop_screen_info,
                desktop_mouse_move,
                desktop_mouse_click,
                desktop_mouse_scroll,
                desktop_mouse_drag,
                desktop_mouse_press,
                desktop_mouse_release,
                desktop_mouse_position,
                desktop_keyboard_type,
                desktop_keyboard_hotkey,
                desktop_keyboard_press,
                desktop_keyboard_release,
            ],
        )

        logger.info("[🖥️ DesktopTools] MCP Server 已创建 (13 个工具)")
        return server

    except ImportError as e:
        logger.warning(f"[DesktopTools] SDK 不可用，桌面控制工具未注册: {e}")
        return None


async def handle_screenshot(args: dict) -> dict:
    """截图处理函数
    
    流程:
    1. 通过 WS → Electron 获取屏幕截图 base64 + 尺寸
    2. 存入 ImageCache 内存缓存（后续引用）
    3. 推送到前端展示（image:show）
    4. 返回 image content block 给 Claude（AI 直接"看到"图片）
    
    硬限制（防止 SDK 1MB 缓冲区溢出）: quality 10-80, max 1366x768, 文件>400KB 不回传图片
    """
    logger.info(f"[🖥️ handle_screenshot] 📸 开始截图: quality={args.get('quality')}, max_width={args.get('max_width')}, max_height={args.get('max_height')}")
    client = get_desktop_client()
    # 硬限制（防止 Claude 传过大参数导致 SDK 1MB 缓冲区溢出）
    quality = min(max(args.get("quality", 80), 10), 80)
    max_width = min(args.get("max_width", 1366), 1366)
    max_height = min(args.get("max_height", 768), 768)
    logger.info(f"[🖥️ handle_screenshot] 📸 clamp 后: quality={quality}, max_width={max_width}, max_height={max_height}")

    result = await client.screenshot(
        quality=quality,
        max_width=max_width,
        max_height=max_height,
    )
    logger.info(f"[🖥️ handle_screenshot] 📸 DesktopClient 返回: success={result.get('success')}, data_keys={list(result.get('data', {}).keys()) if result.get('data') else 'N/A'}")

    if not result.get("success") or not result.get("data"):
        err_msg = f"截图失败: {result.get('error', '未知错误')}"
        logger.error(f"[🖥️ handle_screenshot] ❌ {err_msg}")
        return {"content": [{"type": "text", "text": err_msg}]}

    data = result["data"]
    base64_data = data.get("base64", "")
    width = data.get("width", 0)
    height = data.get("height", 0)
    size_kb = len(base64_data.encode('utf-8')) / 1024 if base64_data else 0

    logger.info(
        f"[🖥️ handle_screenshot] 📸 截图成功: {width}x{height}, "
        f"compressed={size_kb:.1f}KB, quality={quality}"
    )

    # 存入 ImageCache 内存缓存
    from .image_cache import get_image_cache
    cache = get_image_cache()
    image_id = cache.generate_id()
    cache.set(
        image_id=image_id,
        base64_data=base64_data,
        width=width,
        height=height,
        thumbnail=base64_data,
        format="jpeg",
    )
    logger.info(f"[🖥️ handle_screenshot] 📸 已存入 ImageCache: {image_id}")

    # 推送到前端展示缩略图（image:show → 气泡中显示）
    try:
        from .ws_manager import get_ws_manager
        ws = get_ws_manager()
        if ws.get_connection_count() > 0:
            await ws.broadcast_image_show(
                image_id=image_id,
                thumbnail=base64_data,
                width=width,
                height=height,
                source="system",
                format="jpeg",
            )
            logger.info(f"[🖥️ handle_screenshot] 📸 已推送 image:show: {image_id}")
        else:
            logger.debug(f"[🖥️ handle_screenshot] 📸 无活跃 WS，跳过前端推送")
    except Exception as e:
        logger.warning(f"[🖥️ handle_screenshot] 📸 推送 image:show 失败: {e}")

    # ⚠️ 大小保护: >400KB 不返回 image content（防止 SDK 1MB 缓冲区溢出）
    if size_kb > 400:
        logger.warning(f"[🖥️ handle_screenshot] 📸 截图过大 ({size_kb:.0f}KB > 400KB)，仅返回文字信息")
        return {
            "content": [{
                "type": "text",
                "text": f"截图成功但文件过大: {width}x{height}, {size_kb:.0f}KB (超 400KB 限制)。"
                        f"请重试: quality=50, max_width=1024, max_height=768。"
                        f"image_id={image_id}, filename={image_id}.jpeg",
            }],
        }

    # 检查当前模型是否支持视觉
    try:
        from .tool_context import get_current_model
        from .model_capabilities import ModelCapabilities
        model_name = get_current_model()
        supports_vision = ModelCapabilities.supports_vision(model_name) if model_name else None
    except Exception:
        supports_vision = None

    if supports_vision is False:
        # 模型不支持视觉 → 只返回文字信息，不返回图片数据
        logger.info(
            f"[🖥️ handle_screenshot] 📸 模型不支持视觉, 仅返回文字: "
            f"model={model_name}, image_id={image_id}"
        )
        return {
            "content": [{
                "type": "text",
                "text": (
                    f"截图成功: {width}x{height}, JPEG quality={quality}, "
                    f"size={size_kb:.1f}KB, image_id={image_id}\n"
                    f"当前模型不支持视觉输入。图片已缓存，可调用视觉理解工具来分析。"
                ),
            }],
        }

    # 返回 image content 给 Claude SDK → Claude 能直接"看到"截图
    return {
        "content": [
            {"type": "text", "text": f"截图成功: {width}x{height}, JPEG quality={quality}, size={size_kb:.1f}KB, image_id={image_id}, filename={image_id}.jpeg"},
            {"type": "image", "data": base64_data, "mimeType": "image/jpeg"},
        ],
    }


async def handle_screen_info(args: dict) -> dict:
    """屏幕信息处理函数"""
    logger.info(f"[🖥️ handle_screen_info] 📺 开始获取屏幕信息")
    client = get_desktop_client()
    result = await client.screen_info()
    logger.info(f"[🖥️ handle_screen_info] 📺 DesktopClient 返回: success={result.get('success')}")
    return _format_result(result)


async def handle_mouse_move(args: dict) -> dict:
    """鼠标移动处理函数"""
    client = get_desktop_client()
    x = args.get("x", 500)
    y = args.get("y", 500)
    logger.info(f"[🖥️ handle_mouse_move] 🖱️ 移动鼠标到 ({x}, {y})")
    result = await client.mouse_move(x, y)
    logger.info(f"[🖥️ handle_mouse_move] 🖱️ DesktopClient 返回: success={result.get('success')}")
    return _format_result(result, f"鼠标已移动到 ({x}, {y})")


async def handle_mouse_click(args: dict) -> dict:
    """鼠标点击处理函数"""
    client = get_desktop_client()
    button = args.get("button", "left")
    x = args.get("x")
    y = args.get("y")

    logger.info(f"[🖥️ handle_mouse_click] 🖱️ 点击: button={button}, x={x}, y={y}")

    if button == "left":
        result = await client.mouse_left_click(x, y)
    elif button == "right":
        result = await client.mouse_right_click(x, y)
    elif button == "double":
        result = await client.mouse_double_click(x, y)
    else:
        logger.error(f"[🖥️ handle_mouse_click] 🖱️ 不支持的按钮类型: {button}")
        return _error_result(f"不支持的按钮类型: {button}")

    logger.info(f"[🖥️ handle_mouse_click] 🖱️ DesktopClient 返回: success={result.get('success')}")
    return _format_result(result, f"{button} 点击" + (f" 位置 ({x}, {y})" if x is not None else ""))


async def handle_mouse_scroll(args: dict) -> dict:
    """鼠标滚轮处理函数"""
    client = get_desktop_client()
    direction = args.get("direction", "down")
    amount = args.get("amount", 1)
    logger.info(f"[🖥️ handle_mouse_scroll] 🖱️ 滚轮: direction={direction}, amount={amount}")
    result = await client.mouse_scroll(direction, amount)
    logger.info(f"[🖥️ handle_mouse_scroll] 🖱️ DesktopClient 返回: success={result.get('success')}")
    return _format_result(result, f"滚轮 {direction} x{amount}")


async def handle_mouse_drag(args: dict) -> dict:
    """鼠标拖拽处理函数"""
    client = get_desktop_client()
    x = args.get("x", 500)
    y = args.get("y", 500)
    logger.info(f"[🖥️ handle_mouse_drag] 🖱️ 拖拽到 ({x}, {y})")
    result = await client.mouse_drag(x, y)
    logger.info(f"[🖥️ handle_mouse_drag] 🖱️ DesktopClient 返回: success={result.get('success')}")
    return _format_result(result, f"拖拽到 ({x}, {y})")


async def handle_mouse_press(args: dict) -> dict:
    """鼠标按下处理函数"""
    client = get_desktop_client()
    logger.info(f"[🖥️ handle_mouse_press] 🖱️ 按下左键（拖拽开始）")
    result = await client.mouse_press_left()
    logger.info(f"[🖥️ handle_mouse_press] 🖱️ DesktopClient 返回: success={result.get('success')}")
    return _format_result(result, "鼠标左键按下（拖拽开始）")


async def handle_mouse_release(args: dict) -> dict:
    """鼠标释放处理函数"""
    client = get_desktop_client()
    logger.info(f"[🖥️ handle_mouse_release] 🖱️ 释放左键（拖拽结束）")
    result = await client.mouse_release_left()
    logger.info(f"[🖥️ handle_mouse_release] 🖱️ DesktopClient 返回: success={result.get('success')}")
    return _format_result(result, "鼠标左键释放（拖拽结束）")


async def handle_mouse_position(args: dict) -> dict:
    """鼠标位置查询"""
    client = get_desktop_client()
    logger.info(f"[🖥️ handle_mouse_position] 🖱️ 查询鼠标位置")
    result = await client.mouse_position()
    logger.info(f"[🖥️ handle_mouse_position] 🖱️ DesktopClient 返回: success={result.get('success')}, data={result.get('data')}")
    return _format_result(result)


async def handle_keyboard_type(args: dict) -> dict:
    """键盘输入文本处理函数"""
    client = get_desktop_client()
    text = args.get("text", "")
    logger.info(f"[🖥️ handle_keyboard_type] ⌨️ 输入文本: len={len(text)}, preview={text[:50]}")
    result = await client.keyboard_type(text)
    logger.info(f"[🖥️ handle_keyboard_type] ⌨️ DesktopClient 返回: success={result.get('success')}")
    return _format_result(result, f"输入文本: {text[:50]}")


async def handle_keyboard_hotkey(args: dict) -> dict:
    """键盘快捷键处理函数"""
    client = get_desktop_client()
    keys = args.get("keys", [])
    if not keys:
        logger.error(f"[🖥️ handle_keyboard_hotkey] ⌨️ keys 参数为空")
        return _error_result("keys 参数不能为空")

    logger.info(f"[🖥️ handle_keyboard_hotkey] ⌨️ 快捷键: {'+'.join(keys)}")
    result = await client.keyboard_hotkey(*keys)
    logger.info(f"[🖥️ handle_keyboard_hotkey] ⌨️ DesktopClient 返回: success={result.get('success')}")
    return _format_result(result, f"快捷键: {'+'.join(keys)}")


async def handle_keyboard_press(args: dict) -> dict:
    """键盘按下处理函数"""
    client = get_desktop_client()
    key = args.get("key", "")
    logger.info(f"[🖥️ handle_keyboard_press] ⌨️ 按下: {key}")
    result = await client.keyboard_press(key)
    logger.info(f"[🖥️ handle_keyboard_press] ⌨️ DesktopClient 返回: success={result.get('success')}")
    return _format_result(result, f"按下: {key}")


async def handle_keyboard_release(args: dict) -> dict:
    """键盘释放处理函数"""
    client = get_desktop_client()
    key = args.get("key", "")
    logger.info(f"[🖥️ handle_keyboard_release] ⌨️ 释放: {key}")
    result = await client.keyboard_release(key)
    logger.info(f"[🖥️ handle_keyboard_release] ⌨️ DesktopClient 返回: success={result.get('success')}")
    return _format_result(result, f"释放: {key}")


def _format_result(result: dict, message: str = "") -> dict:
    """格式化结果为 MCP 响应"""
    if result.get("success"):
        text = message or "操作成功"
        if "data" in result:
            text += "\n" + json.dumps(result["data"], ensure_ascii=False, indent=2)
        logger.info(f"[🖥️ _format_result] ✅ 成功: {message or text[:80]}")
        return {
            "content": [{"type": "text", "text": text}],
        }
    else:
        err_msg = f"操作失败: {result.get('error', '未知错误')}"
        logger.error(f"[🖥️ _format_result] ❌ 失败: {err_msg}")
        return {
            "content": [{
                "type": "text",
                "text": err_msg,
            }],
        }


def _error_result(message: str) -> dict:
    """创建错误响应"""
    logger.error(f"[🖥️ _error_result] ❌ {message}")
    return {
        "content": [{"type": "text", "text": f"错误: {message}"}],
    }