# HTML 共享设计指令

## 字体栈
- **中文字体**: `"Noto Sans SC", "PingFang SC", "Microsoft YaHei", "Source Han Sans SC", sans-serif`
- **日文字体**: `"Noto Sans JP", "Hiragino Sans", "Yu Gothic", sans-serif`
- **英文字体**: `"Inter", "SF Pro Display", "Segoe UI", Roboto, sans-serif`
- **等宽字体**: `"JetBrains Mono", "Fira Code", "SF Mono", Consolas, monospace`

## 基线网格
- **基线单位**: 8px
- **间距规则**: 所有 margin/padding 应为 8px 的倍数（8、16、24、32、40、48、64）
- **行高**: 正文 1.6-1.8，标题 1.2-1.4

## 颜色对比度
- **最小对比度**: 4.5:1（正文文本）
- **大文本对比度**: 3:1（≥18px 粗体 或 ≥24px 正文）
- **推荐工具**: 使用 WebAIM Contrast Checker 验证

## 响应式断点
- **手机**: 0-640px
- **平板**: 641-1024px
- **桌面**: 1025px+

## 禁止内容
- 禁止使用 lorem ipsum 或任何占位文本
- 所有文本内容必须基于用户提供的实际内容生成

## 输出格式
- 必须是纯 HTML，不使用 Markdown 代码围栏包裹
- 输出必须以 `<!DOCTYPE html>` 开头
- 输出必须以 `</html>` 结尾
- 所有 CSS 必须内联在 `<style>` 标签中（单文件 HTML）
- 不允许使用外部资源链接（字体除外，可通过 `@import` 或 `<link>` 引入）
- 页面编码必须为 UTF-8
- 必须包含 `<meta charset="UTF-8">` 和 `<meta name="viewport" content="width=device-width, initial-scale=1.0">`

## 无障碍
- 图片必须提供 `alt` 属性
- 表单元素必须关联 `<label>`
- 合理使用语义化 HTML 标签（`<header>`, `<nav>`, `<main>`, `<article>`, `<section>`, `<footer>`）
- 颜色不能作为传递信息的唯一方式