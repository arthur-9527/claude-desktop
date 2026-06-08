---
id: html-kanban-board
name: "看板 / Kanban"
en_name: "Kanban Board"
emoji: 📌
description: "To do / In progress / In review / Done 四列, 卡片 + 头像 + 泳道"
category: dashboard
tags: ["kanban", "trello", "sprint", "看板"]
---

> 本模板继承 `_shared_directives.md` 中的所有共享设计指令（字体栈、基线网格、颜色对比度、响应式断点、输出格式、无障碍要求）。以下为模板专属指令。
【模板: Kanban 看板】
【意图】类 Trello 的 Kanban 单页。
【布局】
- 顶部 filter bar (assignee / label / search)
- 4 列: To do / In progress / In review / Done
- 卡片含: 标题 / labels / due / avatar / 评论数
- 可选 swimlanes (按 epic / assignee 分组)
【设计细节】
- 不需要真 drag, 但视觉上要像可拖