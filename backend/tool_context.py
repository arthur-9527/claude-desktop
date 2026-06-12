"""
工具执行上下文

存储当前会话的模型名称和 vision 服务状态，供 MCP 工具在返回结果时判断模型能力。
由于 MCP 工具由 SDK 内部调度，无法直接透传模型参数，
因此使用模块级全局变量传递上下文。
"""

_current_model: str = ""
_vision_enabled: bool = False
_vision_running: bool = False
_vision_port: int = 8889


def set_current_model(model: str) -> None:
    """设置当前正在执行的模型名称"""
    global _current_model
    _current_model = model


def get_current_model() -> str:
    """获取当前正在执行的模型名称"""
    return _current_model


def set_vision_state(enabled: bool, running: bool, port: int = 8080) -> None:
    """设置 vision 服务状态"""
    global _vision_enabled, _vision_running, _vision_port
    _vision_enabled = enabled
    _vision_running = running
    _vision_port = port


def get_vision_state() -> dict:
    """获取 vision 服务状态
    
    Returns:
        {
            "enabled": bool,
            "running": bool,
            "port": int,
        }
    """
    return {
        "enabled": _vision_enabled,
        "running": _vision_running,
        "port": _vision_port,
    }


def build_vision_prompt() -> str:
    """构建 vision 状态提示词
    
    如果 vision 服务开启，返回一段提示告知大模型视觉能力可用。
    如果关闭，返回空字符串。
    
    Returns:
        提示词字符串或空字符串
    """
    if not _vision_enabled or not _vision_running:
        return ""
    
    return (
        "\n## 视觉能力\n\n"
        "视觉模型服务已开启，你可以通过调用以下 API 来使用视觉理解能力：\n"
        f"- 端点: http://localhost:{_vision_port}/v1/chat/completions\n"
        "- 能力: 图片理解、UI 坐标提取、OCR 识别、界面分析\n"
        "- 调用方式: POST 请求，使用 OpenAI 兼容的 chat/completions 格式\n"
        "- 图片传入: 使用 data:image/jpeg;base64,<base64_data> 格式\n\n"
        "当你需要分析用户提供的图片、截图，或执行 OCR 识别时，可以使用此服务。\n"
        "建议 temperature=0.1 用于图片理解，temperature=0.01 用于坐标提取。\n"
        "\n### 截图规范（强制）\n\n"
        "截图时**必须**使用以下参数，否则图片过大会导致分析失败或超时：\n"
        "- 分辨率: `max_width=1366, max_height=768`\n"
        "- 压缩质量: `quality=80`（最高 80）\n"
        "- 截图工具 `desktop_screenshot` 会自动限制这些值，不需要额外传参\n"
    )
