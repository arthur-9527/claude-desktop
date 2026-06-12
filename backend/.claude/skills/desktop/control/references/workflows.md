# Desktop 工作流程示例

## 示例 1：打开浏览器访问网站

**目标**：在 Chrome 浏览器中打开 google.com

```
# 步骤 1: 截图确认桌面状态
desktop_screenshot(max_width=1366, max_height=768, quality=60)
→ 返回图片，确认 Chrome 图标可见

# 步骤 2: 如果看到 Chrome 图标，点击启动
# 假设 Chrome 图标在截图中的像素坐标为 (50, 720)（1366×768 截图）
# 坐标转换：x=round(50/1366×1000)=37, y=round(720/768×1000)=938
desktop_mouse_move(x=37, y=938)
desktop_mouse_click(button="left")
→ Chrome 打开

# 步骤 3: 等待后截图确认
desktop_screenshot(max_width=1366, max_height=768, quality=60)
→ 确认 Chrome 已打开，地址栏获得焦点

# 步骤 4: 输入网址
desktop_keyboard_type(text="google.com")
desktop_keyboard_hotkey(keys=['Enter'])
```

## 示例 2：在搜索框中输入查询

**目标**：在百度搜索框中输入"天气预报"并搜索

```
# 步骤 1: 截图定位搜索框
desktop_screenshot(max_width=1366, max_height=768, quality=80)
→ 获取当前页面截图

# 步骤 2: [可选] 借助视觉模型获取搜索框像素坐标
# 假设截图尺寸 1366×768，搜索框像素坐标 (400, 300)
# 坐标转换
# normalized_x = round(400/1366×1000) = 293
# normalized_y = round(300/768×1000) = 391

# 步骤 3: 点击搜索框
desktop_mouse_move(x=293, y=391)
desktop_mouse_click(button="left")

# 步骤 4: 输入文字
desktop_keyboard_type(text="天气预报")

# 步骤 5: 按回车搜索
desktop_keyboard_hotkey(keys=['Enter'])

# 步骤 6: 截图确认结果
desktop_screenshot(max_width=1366, max_height=768, quality=60)
```

## 示例 3：拖拽文件

**目标**：将文件从桌面拖拽到打开的应用窗口

```
# 步骤 1: 截图确认文件位置
desktop_screenshot(max_width=1366, max_height=768, quality=60)

# 步骤 2: 移动到文件图标（假设归一化坐标 x=100, y=800）
desktop_mouse_move(x=100, y=800)

# 步骤 3: 按住鼠标开始拖拽
desktop_mouse_press()

# 步骤 4: 拖拽到目标位置（假设归一化坐标 x=600, y=300）
desktop_mouse_drag(x=600, y=300)

# 步骤 5: 释放鼠标结束拖拽
desktop_mouse_release()

# 步骤 6: 截图确认操作结果
desktop_screenshot(max_width=1366, max_height=768, quality=60)
```

## 示例 4：右键菜单操作

**目标**：在文件上右键弹出菜单，选择"复制"

```
# 步骤 1: 移动到目标文件
desktop_mouse_move(x=150, y=750)

# 步骤 2: 右键点击
desktop_mouse_click(button="right")

# 步骤 3: 截图查看右键菜单
desktop_screenshot(max_width=1366, max_height=768, quality=60)

# 步骤 4: 找到"复制"菜单项，移动到该位置
# 假设"复制"在右键菜单中的归一化坐标 (160, 680)
desktop_mouse_move(x=160, y=680)
desktop_mouse_click(button="left")
```

## 示例 5：滚动页面并截图

**目标**：滚动长页面到底部

```
# 步骤 1: 先截图查看当前位置
desktop_screenshot(max_width=1366, max_height=768, quality=60)

# 步骤 2: 执行滚动操作（多步滚动）
desktop_mouse_scroll(direction="down", amount=5)
# 等待内容加载...

# 步骤 3: 继续滚动
desktop_mouse_scroll(direction="down", amount=5)

# 步骤 4: 截图查看滚动后的内容
desktop_screenshot(max_width=1366, max_height=768, quality=60)
```

## 示例 6：使用快捷键组合

**目标**：复制选中文本并粘贴到记事本

```
# 步骤 1: 选择文本
# 按住 Shift + 右箭头选中文本
desktop_keyboard_press(key="ShiftLeft")
desktop_keyboard_press(key="ArrowRight")
desktop_keyboard_release(key="ArrowRight")
desktop_keyboard_press(key="ArrowRight")
desktop_keyboard_release(key="ArrowRight")
desktop_keyboard_release(key="ShiftLeft")

# 步骤 2: 复制 (Ctrl+C)
desktop_keyboard_hotkey(keys=['ControlLeft', 'C'])

# 步骤 3: 切换到记事本 (Alt+Tab)
desktop_keyboard_hotkey(keys=['Alt', 'Tab'])

# 步骤 4: 粘贴 (Ctrl+V)
desktop_keyboard_hotkey(keys=['ControlLeft', 'V'])
```

## 示例 7：结合 UI-TARS 的精确点击

**目标**：使用 UI-TARS 识别的坐标精确点击按钮

```
# 前提：UI-TARS 服务已启动在 localhost:8080

# 步骤 1: 截图（固定尺寸保证坐标一致性）
desktop_screenshot(max_width=1366, max_height=768, quality=80)
→ 返回 base64_data, width=1366, height=768

# 步骤 2: 发送截图给 UI-TARS 进行分析
# POST http://localhost:8080/v1/chat/completions
# {
#   "messages": [{
#     "role": "user",
#     "content": [
#       {"type": "text", "text": "找到'提交'按钮，返回像素坐标"},
#       {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,<base64_data>"}}
#     ]
#   }],
#   "max_tokens": 1024,
#   "temperature": 0.01
# }
→ UI-TARS 返回像素坐标，如 x=683, y=400

# 步骤 3: 坐标转换
# 图片尺寸 = 1366 × 768
# normalized_x = round(683 / 1366 × 1000) = 500
# normalized_y = round(400 / 768 × 1000) = 521

# 步骤 4: 点击
desktop_mouse_move(x=500, y=521)
desktop_mouse_click(button="left")

# 步骤 5: 截图确认结果
desktop_screenshot(max_width=1366, max_height=768, quality=60)