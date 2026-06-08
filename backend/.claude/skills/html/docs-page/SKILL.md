---
id: html-docs-page
name: "技术文档页"
en_name: "Docs Page"
emoji: 📘
description: "三栏文档页: 侧导航 + 正文 + 右 TOC"
category: doc
tags: ["docs", "api", "tutorial", "guide"]
---

> 本模板继承 `_shared_directives.md` 中的所有共享设计指令（字体栈、基线网格、颜色对比度、响应式断点、输出格式、无障碍要求）。以下为模板专属指令。
【模板: 技术文档页】
【意图】API / 教程文档单页, 长读体验优先。
【布局】
- Inline-start nav (sections + sticky)
- Article body (含代码块, callouts, 表格)
- Inline-end TOC (sticky, scroll-spy)
- 顶栏 search + version + 主题切换
【设计细节】
- 代码块: 圆角 + dark + 语言标签 + 复制按钮
- callout: info / warn / danger 三色