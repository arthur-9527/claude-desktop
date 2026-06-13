"""
消息类型定义

定义前后端 WebSocket 通信的消息格式。
"""

from dataclasses import dataclass, field, asdict
from typing import Optional, Any, Dict, List
from enum import Enum
import json
import time


# ===== 消息类型常量 =====

class MessageType:
    """消息类型常量"""
    
    # 任务相关
    TASK_SUBMIT = "task:submit"           # 提交任务
    TASK_CANCEL = "task:cancel"           # 取消任务
    TASK_STATUS = "task:status"           # 任务状态
    TASK_RESULT = "task:result"           # 任务结果
    
    # 日志相关
    LOG_ENTRY = "log:entry"               # 日志条目
    SCENE_LOG_SHOW = "scene_log:show"     # 显示日志窗口
    SCENE_LOG_HIDE = "scene_log:hide"     # 隐藏日志窗口
    
    # 审批相关
    APPROVAL_REQUEST = "approval:request"  # 审批请求
    APPROVAL_RESPONSE = "approval:response"  # 审批响应
    APPROVAL_CANCEL = "approval:cancel"    # 取消审批
    
    # HTML 展示
    HTML_SHOW = "html:show"               # 显示 HTML 面板
    HTML_HIDE = "html:hide"               # 隐藏 HTML 面板
    
    # 系统相关
    SYSTEM_STATUS = "system:status"        # 系统状态
    SYSTEM_ERROR = "system:error"          # 系统错误
    
    # 模型管理
    MODEL_LIST = "model:list"              # 获取模型列表
    
    # 图片相关
    IMAGE_UPLOAD = "image:upload"          # 上传图片到缓存
    IMAGE_SHOW = "image:show"              # 显示图片（用户/系统）
    IMAGE_REQUEST = "image:request"        # 请求获取原图
    
    # 会话管理
    SESSION_LIST = "session:list"          # 列出会话
    SESSION_INFO = "session:info"          # 会话信息
    SESSION_MESSAGES = "session:messages"  # 会话消息
    SESSION_DELETE = "session:delete"      # 删除会话
    SESSION_FORK = "session:fork"          # 分叉会话
    SESSION_RENAME = "session:rename"      # 重命名会话
    SESSION_TAG = "session:tag"            # 标记会话
    SESSION_NEW = "session:new"            # 创建新对话
    SESSION_CREATED = "session:created"    # 新对话已创建

    # 能力检测
    CAPABILITIES_READY = "capabilities:ready"  # 模型能力检测完成

    # Skills 管理（统一管理所有 skills 的配置和状态）
    SKILLS_LIST = "skills:list"                 # 获取 skills 列表（含配置和状态）
    SKILLS_TOGGLE = "skills:toggle"             # 启用/禁用 skill
    SKILLS_CONFIG = "skills:config"             # 更新 skill 配置
    SKILLS_START = "skills:start"               # 启动服务型 skill
    SKILLS_STOP = "skills:stop"                 # 停止服务型 skill
    SKILLS_CHANGED = "skills:changed"           # skill 状态变化通知

    # 技能级别配置管理
    SKILL_CONFIG_LIST = "skill:config:list"     # 获取所有有配置需求的 skills
    SKILL_CONFIG_GET = "skill:config:get"       # 获取单个 skill 配置
    SKILL_CONFIG_SET = "skill:config:set"       # 设置单个 skill 配置

    # 桌面控制
    DESKTOP_SCREENSHOT = "desktop:screenshot"       # 截图
    DESKTOP_SCREEN_INFO = "desktop:screen:info"     # 屏幕信息
    DESKTOP_MOUSE_MOVE = "desktop:mouse:move"       # 鼠标移动
    DESKTOP_MOUSE_DRAG = "desktop:mouse:drag"       # 鼠标拖拽
    DESKTOP_MOUSE_SCROLL = "desktop:mouse:scroll"   # 鼠标滚轮
    DESKTOP_MOUSE_LEFT_CLICK = "desktop:mouse:leftClick"     # 鼠标左键
    DESKTOP_MOUSE_RIGHT_CLICK = "desktop:mouse:rightClick"   # 鼠标右键
    DESKTOP_MOUSE_DOUBLE_CLICK = "desktop:mouse:doubleClick" # 鼠标双击
    DESKTOP_MOUSE_PRESS_LEFT = "desktop:mouse:pressLeft"     # 鼠标按下
    DESKTOP_MOUSE_RELEASE_LEFT = "desktop:mouse:releaseLeft" # 鼠标释放
    DESKTOP_MOUSE_POSITION = "desktop:mouse:position"        # 鼠标位置
    DESKTOP_KEYBOARD_TYPE = "desktop:keyboard:type"          # 键盘输入
    DESKTOP_KEYBOARD_HOTKEY = "desktop:keyboard:hotkey"      # 键盘快捷键
    DESKTOP_KEYBOARD_PRESS = "desktop:keyboard:press"        # 键盘按下
    DESKTOP_KEYBOARD_RELEASE = "desktop:keyboard:release"    # 键盘释放
    DESKTOP_RESPONSE = "desktop:response"                     # 桌面控制响应（前端→后端）


class LogLevel(str, Enum):
    """日志级别"""
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


# ===== 消息数据类 =====

@dataclass
class WSMessage:
    """WebSocket 消息基类"""
    type: str
    data: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)
    
    def to_json(self) -> str:
        """转换为 JSON 字符串"""
        return json.dumps(asdict(self), ensure_ascii=False)
    
    @classmethod
    def from_json(cls, json_str: str) -> "WSMessage":
        """从 JSON 字符串解析"""
        obj = json.loads(json_str)
        return cls(
            type=obj.get("type", ""),
            data=obj.get("data", {}),
            timestamp=obj.get("timestamp", time.time()),
        )


@dataclass
class TaskSubmitMessage:
    """任务提交消息"""
    prompt: str
    session_id: Optional[str] = None
    continue_session: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)
    images: List[Dict[str, Any]] = field(default_factory=list)  # 图片数据列表
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class LogEntryData:
    """日志条目数据"""
    level: str = "info"
    message: str = ""         # 前端直接渲染的展示文本（含 emoji）
    source: str = "agent"     # agent, system, user
    status: str = ""          # thinking, tool_use, tool_result, text, running, complete, error
    tool_name: str = ""       # 工具名称（仅 tool_use/tool_result 时有值）
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SceneLogShowData:
    """显示日志窗口数据"""
    position: str = "top-right"  # top-left, top-right, bottom-left, bottom-right
    opacity: float = 0.8
    title: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ApprovalRequestData:
    """审批请求数据"""
    id: str
    title: str
    content: str
    type: str = "confirm"  # confirm, select, input
    timeout: int = 60000  # 毫秒
    options: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ApprovalResponseData:
    """审批响应数据"""
    id: str
    approved: bool = False
    value: Optional[str] = None  # 用于 select/input 类型
    reason: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class HtmlShowData:
    """显示 HTML 面板数据"""
    html: str
    duration: int = 0  # 显示时长（毫秒），0 表示不自动关闭
    position: str = "center"
    width: Optional[int] = None
    height: Optional[int] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TaskResultData:
    """任务结果数据"""
    task_id: str
    success: bool
    content: str = ""
    panel_html: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    duration_ms: float = 0.0
    num_turns: int = 0
    session_id: Optional[str] = None
    cancelled: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ===== 消息构建工具函数 =====

def create_log_message(
    level: str,
    message: str,
    source: str = "agent",
    status: str = "",
    tool_name: str = "",
    extra: Optional[Dict[str, Any]] = None,
) -> str:
    """创建日志消息"""
    data = LogEntryData(
        level=level,
        message=message,
        source=source,
        status=status,
        tool_name=tool_name,
        extra=extra or {},
    )
    msg = WSMessage(type=MessageType.LOG_ENTRY, data=data.to_dict())
    return msg.to_json()


def create_scene_log_show_message(
    position: str = "top-right",
    opacity: float = 0.8,
    title: Optional[str] = None,
) -> str:
    """创建显示日志窗口消息"""
    data = SceneLogShowData(position=position, opacity=opacity, title=title)
    msg = WSMessage(type=MessageType.SCENE_LOG_SHOW, data=data.to_dict())
    return msg.to_json()


def create_scene_log_hide_message() -> str:
    """创建隐藏日志窗口消息"""
    msg = WSMessage(type=MessageType.SCENE_LOG_HIDE, data={})
    return msg.to_json()


def create_approval_request_message(
    id: str,
    title: str,
    content: str,
    timeout: int = 60000,
    metadata: Optional[Dict[str, Any]] = None,
) -> str:
    """创建审批请求消息"""
    data = ApprovalRequestData(
        id=id,
        title=title,
        content=content,
        timeout=timeout,
        metadata=metadata or {},
    )
    msg = WSMessage(type=MessageType.APPROVAL_REQUEST, data=data.to_dict())
    return msg.to_json()


def create_approval_cancel_message(id: str, reason: str = "") -> str:
    """创建取消审批消息"""
    msg = WSMessage(
        type=MessageType.APPROVAL_CANCEL,
        data={"id": id, "reason": reason},
    )
    return msg.to_json()


def create_html_show_message(
    html: str,
    duration: int = 0,
) -> str:
    """创建显示 HTML 面板消息"""
    data = HtmlShowData(html=html, duration=duration)
    msg = WSMessage(type=MessageType.HTML_SHOW, data=data.to_dict())
    return msg.to_json()


def create_task_result_message(result: "TaskResultData") -> str:
    """创建任务结果消息"""
    msg = WSMessage(type=MessageType.TASK_RESULT, data=result.to_dict())
    return msg.to_json()


def create_system_error_message(error: str, details: Optional[Dict] = None) -> str:
    """创建系统错误消息"""
    msg = WSMessage(
        type=MessageType.SYSTEM_ERROR,
        data={"error": error, "details": details or {}},
    )
    return msg.to_json()


# ===== 图片相关数据类 =====

@dataclass
class ImageUploadData:
    """图片上传数据"""
    image_id: str
    base64_data: str
    width: int
    height: int
    thumbnail: str
    format: str = "webp"
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ImageShowData:
    """图片展示数据"""
    image_id: str
    thumbnail: str
    width: int
    height: int
    source: str = "user"  # user / system
    format: str = "webp"
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def create_image_show_message(
    image_id: str,
    thumbnail: str,
    width: int,
    height: int,
    source: str = "user",
    format: str = "webp",
) -> str:
    """创建显示图片消息"""
    data = ImageShowData(
        image_id=image_id,
        thumbnail=thumbnail,
        width=width,
        height=height,
        source=source,
        format=format,
    )
    msg = WSMessage(type=MessageType.IMAGE_SHOW, data=data.to_dict())
    return msg.to_json()


def create_image_upload_response(image_id: str, success: bool = True) -> str:
    """创建图片上传响应消息"""
    msg = WSMessage(
        type=MessageType.IMAGE_UPLOAD,
        data={
            "image_id": image_id,
            "success": success,
            "event": "uploaded",
        },
    )
    return msg.to_json()