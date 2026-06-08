---
id: html-resume-modern
name: "极简简历"
en_name: "Modern Resume"
emoji: 📄
description: "现代极简简历, A4 单页, 适合打印或导出 PDF"
category: resume
tags: ["resume", "cv", "简历"]
---

> 本模板继承 `_shared_directives.md` 中的所有共享设计指令（字体栈、基线网格、颜色对比度、响应式断点、输出格式、无障碍要求）。以下为模板专属指令。
【模板: 现代极简简历】
- 容器宽度模拟 A4: `w-[210mm] min-h-[297mm] mx-auto`, 内边距 16-20mm。
- 顶部姓名巨大 (text-4xl), 底下一行 contact (邮箱 / 电话 / 城市 / GitHub / LinkedIn), 中间用细竖线分隔。
- 主体两栏可选: 左 60% 主线（经历/项目/教育）, 右 40% 副线（技能/语言/获奖）。
- 章节标题: small caps 风格, 上方一条短 accent 线 (w-8 h-0.5)。
- 经历每条: 公司 + 职位 + 时间区间 (右对齐), 下方 1-3 条 bullet 用动词开头。
- 不使用花哨颜色, 黑白灰 + 1 个 accent (深蓝 / 墨绿)。
- 添加 @media print 样式, 隐藏不必要的元素, 颜色保留。