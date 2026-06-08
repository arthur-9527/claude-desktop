---
id: html-panel-output
name: "Panel 输出格式"
en_name: "Panel Output Format"
emoji: 📋
description: "同时输出 content（语音播报文本）和 html（前端展示内容）的格式规范"
category: output
tags: ["panel", "output", "content", "html"]
---

# Panel 输出格式

> 本技能定义 Agent 输出时的 Panel 格式规范，用于同时输出语音播报文本和前端展示 HTML。

## 使用场景

当 Agent 需要向用户展示可视化内容（如数据卡片、图表、列表等）时，使用 Panel 输出格式：
- **content**: 用于语音播报的文本，会经过二次改写适配人物形象
- **html**: 用于前端 2D HTML 窗口展示的内容

## 输出格式

```
【Panel】
content: {用于语音播报的文本内容，简洁明了}
html:
{用于前端展示的 HTML 内容，可参考其他 HTML 技能模板}
【/Panel】
```

## 格式说明

### content 字段
- 纯文本格式，用于 TTS 语音播报
- 会经过二次改写适配角色语言风格
- 应简洁明了，1-3 句话为宜
- 不包含任何 HTML 标签或 Markdown 格式

### html 字段
- 完整的 HTML 代码，用于前端 2D 窗口展示
- **必须**参考现有的 HTML 技能模板（如 card-twitter、deck-simple 等）
- 所有 CSS 必须内联在 `<style>` 标签中
- 页面尺寸适配：宽度 800px，高度自适应
- 必须包含 `<!DOCTYPE html>` 声明

## 示例输出

```
【Panel】
content: 今天天气不错，温度在 20 到 25 度之间，适合出门走走。
html:
<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <style>
    body { font-family: 'Noto Sans SC', sans-serif; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 24px; border-radius: 12px; }
    .weather-card { display: flex; flex-direction: column; align-items: center; }
    .temp { font-size: 48px; font-weight: bold; }
    .range { font-size: 18px; opacity: 0.8; }
  </style>
</head>
<body>
  <div class="weather-card">
    <div class="temp">☀️ 22°C</div>
    <div class="range">20°C - 25°C</div>
    <p>适合出门走走</p>
  </div>
</body>
</html>
【/Panel】
```

## 关联 HTML 技能

Agent 可自由选择以下 HTML 技能模板来生成 html 内容：

| 技能名称 | 用途 | 适合场景 |
|---------|------|---------|
| card-twitter | 推特金句卡片 | 简短文字展示 |
| card-xiaohongshu | 小红书卡片 | 图文展示 |
| deck-simple | 简洁幻灯片 | 信息展示 |
| data-report | 数据报告 | 数据可视化 |
| social-carousel | 社交轮播图 | 多图展示 |

使用 `skill_view(name='技能名')` 查看具体模板规范。

## 注意事项

1. **必须同时输出两个字段**：content 和 html 缺一不可
2. **content 不含 HTML**：content 是纯文本，用于语音播报
3. **html 必须完整**：包含完整的 HTML 结构，不能是片段
4. **选择合适的模板**：根据展示内容选择合适的 HTML 技能模板
5. **响应式设计**：HTML 应适配不同屏幕尺寸