---
id: desktop-control
name: "桌面控制"
en_name: "Desktop Control"
emoji: 🖥️
description: "截图 → 分析 → 鼠标/键盘操作，实现桌面自动化"
category: desktop
tags: ["desktop", "automation", "mouse", "keyboard", "screenshot", "click"]
---

# 🖥️ 桌面控制 Skill

通过 MCP 工具操控本地桌面，包括截图、屏幕信息、鼠标操作、键盘输入。

---

## 坐标系统

所有鼠标操作使用**归一化坐标 (0-1000)**，非像素坐标。

| 原点 | X 轴向右 | Y 轴向下 |
|------|----------|----------|
| 左上角 (0, 0) | → 右边缘 (1000, any) | ↓ 底边缘 (any, 1000) |

**坐标映射规则：**
- 屏幕左上角 = (0, 0)
- 屏幕右下角 = (1000, 1000)
- 屏幕中心 = (500, 500)

**与像素坐标的转换（重要）：**
```
normalized_x = round(pixel_x / image_width × 1000)
normalized_y = round(pixel_y / image_height × 1000)
```

其中 `image_width` 和 `image_height` 是**截图返回的图片实际尺寸**，不是屏幕物理分辨率。

---

## 工具清单（共 13 个）

### 1. 截图与信息 (2 个)

| 工具 | 用途 | 关键参数 |
|------|------|----------|
| `desktop_screenshot` | 截取当前屏幕 | quality(10-80), max_width(≤1366), max_height(≤768) |
| `desktop_screen_info` | 获取屏幕分辨率/缩放等 | 无参数 |

**！！！非常重要，截图参数规范：**
- `quality`：压缩质量 10-80。默认 60，高精度需求用 80，快速预览用 30-50
- `max_width`：最大宽度 ≤1366（硬限制，防 SDK 缓冲区溢出）
- `max_height`：最大高度 ≤768（硬限制，防 SDK 缓冲区溢出）
- 截图过大（>400KB）时不会返回图片，需降低 quality/max_width/max_height 重试

### 2. 鼠标操作 (7 个)

| 工具 | 用途 | 关键参数 |
|------|------|----------|
| `desktop_mouse_move` | 移动鼠标到指定位置 | x(0-1000), y(0-1000) |
| `desktop_mouse_click` | 点击鼠标 | button("left"/"right"/"double"), x/y(可选) |
| `desktop_mouse_scroll` | 滚轮滚动 | direction("up"/"down"/"left"/"right"), amount |
| `desktop_mouse_drag` | 拖拽到目标位置 | x(0-1000), y(0-1000) |
| `desktop_mouse_press` | 按住左键（拖拽开始） | 无参数 |
| `desktop_mouse_release` | 释放左键（拖拽结束） | 无参数 |
| `desktop_mouse_position` | 查询鼠标当前位置 | 无参数 |

### 3. 键盘操作 (4 个)

| 工具 | 用途 | 关键参数 |
|------|------|----------|
| `desktop_keyboard_type` | 输入文本 | text(要输入的字符串) |
| `desktop_keyboard_hotkey` | 发送快捷键 | keys(键名数组) |
| `desktop_keyboard_press` | 按住一个键 | key(键名) |
| `desktop_keyboard_release` | 释放一个键 | key(键名) |

**快捷键键名规范：**
- 修饰键：`ControlLeft`, `Alt`, `ShiftLeft`, `MetaLeft`(Win/Command)
- 功能键：`Tab`, `Escape`, `Enter`, `Backspace`, `Delete`, `Space`
- 方向键：`ArrowUp`, `ArrowDown`, `ArrowLeft`, `ArrowRight`
- 字母数字：`A`-`Z`, `0`-`9`
- 功能键：`F1`-`F12`

**快捷键示例：**
- 复制：`['ControlLeft', 'C']`
- 粘贴：`['ControlLeft', 'V']`
- 切换窗口：`['Alt', 'Tab']`
- 全选：`['ControlLeft', 'A']`

---

## 核心工作流程

### 流程一：点击屏幕上的元素

```
1. desktop_screenshot(max_width=1366, max_height=768, quality=60)
   → 获取截图图片，返回 width=1366, height=768
   
2. [可选] 借助视觉模型（如 UI-TARS）分析截图，获取目标元素的像素坐标
   → 返回 pixel_x, pixel_y（基于 1366x768 图片的像素坐标）
   
3. 坐标转换
   normalized_x = round(pixel_x / 1366 × 1000)
   normalized_y = round(pixel_y / 768 × 1000)
   
4. desktop_mouse_move(x=normalized_x, y=normalized_y)
   → 鼠标移动到目标位置
   
5. desktop_mouse_click(button="left")
   → 左键点击
```

### 流程二：拖拽操作

```
1. desktop_mouse_move(x=start_x, y=start_y)
   → 移动到拖拽起点

2. desktop_mouse_press()
   → 按住左键（开始拖拽）

3. desktop_mouse_drag(x=end_x, y=end_y)
   → 拖拽到目标位置

4. desktop_mouse_release()
   → 释放左键（结束拖拽）
```

### 流程三：文本输入

```
1. desktop_mouse_move(x=..., y=...)
   → 移动到输入框位置

2. desktop_mouse_click(button="left")
   → 点击输入框获得焦点

3. desktop_keyboard_type(text="要输入的文本")
   → 输入文本
```

### 流程四：快捷键操作

```
desktop_keyboard_hotkey(keys=['ControlLeft', 'C'])
→ 执行复制
```

### 流程五：查看屏幕状态

```
1. desktop_screen_info()
   → 获取屏幕物理分辨率、缩放倍数等信息

2. desktop_mouse_position()
   → 获取当前鼠标在归一化坐标中的位置
```

---

## 最佳实践

### 操作前先感知
- **先截图**确认当前屏幕状态，再决定下一步操作
- 使用 `desktop_screen_info()` 了解屏幕基本信息

### 坐标精度
- 截图分辨率越高，坐标定位越精确
- 推荐使用 `max_width=1366, max_height=768` 保证图片质量
- 如果坐标不准，降低截图分辨率减少干扰

### 操作确认
- 每次操作后可以再次截图确认结果
- 鼠标移动后可以 `desktop_mouse_position()` 确认位置

### 错误处理
- 如果无 WebSocket 连接，工具会返回错误，需重试
- 鼠标操作默认超时 10 秒
- 拖拽三步必须按序执行：press → drag → release

### 安全建议
- 桌面操作涉及系统控制，每次工具调用需用户批准
- 避免在敏感界面（密码输入等）进行桌面操作