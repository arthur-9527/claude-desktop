---
id: html-flowai-team-dashboard
name: "FlowAI 团队管理"
en_name: "FlowAI Team Dashboard"
emoji: 🌊
description: "三个 tab 的团队管理后台: 成员、详情、活动日志, 含图表 + CSV 导出"
category: dashboard
tags: ["flowai", "team", "members"]
---

> 本模板继承 `_shared_directives.md` 中的所有共享设计指令（字体栈、基线网格、颜色对比度、响应式断点、输出格式、无障碍要求）。以下为模板专属指令。
【模板: FlowAI 团队管理 Dashboard】
【意图】FlowAI 美学的团队管理 admin 单页。
【布局】
- Tabs: Team Members / Team Details / Activity Log
- KPI stat row
- Member table (avatar + 角色 + 状态)
- Role distribution bar chart
- Online presence + activity sparklines
- Top contributors panel
【设计细节】
- light/dark 切换, hover tooltip, click-to-zoom panels
- CSV export 按钮 (前端实现)