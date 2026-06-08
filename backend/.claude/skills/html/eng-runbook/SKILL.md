---
id: html-eng-runbook
name: "工程 Runbook"
en_name: "Engineering Runbook"
emoji: 📕
description: "服务概述 + alerts 表 + dashboards + 操作命令 + on-call + 事故清单"
category: doc
tags: ["runbook", "ops", "oncall", "sre"]
---

> 本模板继承 `_shared_directives.md` 中的所有共享设计指令（字体栈、基线网格、颜色对比度、响应式断点、输出格式、无障碍要求）。以下为模板专属指令。
【模板: Engineering Runbook】
【意图】工程 oncall 用的可拷贝命令的 runbook 单页。
【布局】
- Service overview (拓扑 + 依赖)
- Alerts table (severity / threshold / runbook link)
- Dashboards links 卡片
- Common procedures (mono 代码块, 一键复制)
- On-call rotation (本周 + 下周)
- Incident response checklist