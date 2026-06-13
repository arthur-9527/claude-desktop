"""
工具执行上下文

存储当前会话的模型名称，供 MCP 工具在返回结果时判断模型能力。
由于 MCP 工具由 SDK 内部调度，无法直接透传模型参数，
因此使用模块级全局变量传递上下文。

注意：Vision 服务状态已迁移到 skill_manager.py 管理。
"""

_current_model: str = ""


def set_current_model(model: str) -> None:
    """设置当前正在执行的模型名称"""
    global _current_model
    _current_model = model


def get_current_model() -> str:
    """获取当前正在执行的模型名称"""
    return _current_model