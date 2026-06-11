---
id: meta-skill-creator
name: "Skill 创建器"
en_name: "Skill Creator"
emoji: 🛠️
description: "帮助用户快速创建新的 skill，自动生成标准格式的 SKILL.md 文件及配套模板"
category: meta
tags: ["meta", "skill", "generator", "template"]
---

> 这是本系统的元技能（meta-skill）—— 用于创建其他 skills 的 skill。

## 🎯 功能

- 根据用户描述自动生成 SKILL.md 文件
- 提供多种预设模板（基础、文档处理、数据处理、Web/API、自动化）
- 自动创建 references/、templates/、scripts/ 等子目录
- 验证已创建的 skill 格式完整性

## 📋 模板类型

| 类型 | 适用场景 | 特征 |
|------|---------|------|
| `basic` | 通用技能，无特殊子目录需求 | 仅 SKILL.md |
| `document` | PDF/Word/Excel 等文档处理 | 含 references/ |
| `data` | 数据分析、SQL 查询等 | 含 references/、templates/ |
| `web` | API 调用、网页抓取等 | 含 scripts/、references/ |
| `automation` | 自动化流程、CI/CD 等 | 含 scripts/、templates/ |
| `ai` | AI 增强类技能 | 含 references/ |

## 🔧 工具使用

使用 `skill_create` 工具创建新 skill：

```
skill_create({
    "name": "my-skill-name",
    "description": "简短描述",
    "category": "document",
    "type": "document",
    "usage": "使用说明（可选）"
})
```

## 📝 Skill 文件结构规范

所有由本工具创建的 SKILL.md 遵循以下结构：

```yaml
---
id: {category}-{name}
name: "技能名称"
en_name: "English Name"
emoji: 📄
description: "简短描述"
category: {category}
tags: [tag1, tag2]
---

## 功能概述

[技能要完成的任务]

## 使用方式

[如何使用这个技能]

## 示例

[使用示例]
```

## 🗂️ 目录结构规范

```
skills/{category}/
└── {skill-name}/
    ├── SKILL.md            # 核心定义（必需）
    ├── references/         # 参考资料（可选）
    ├── templates/          # 生成模板（可选）
    ├── scripts/            # 执行脚本（可选）
    └── assets/             # 静态资源如图片（可选）