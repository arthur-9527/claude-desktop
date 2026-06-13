"""
Skill Creator MCP 工具

提供 3 个工具让 AI 可以自主创建和管理 skills：
- skill_create: 根据描述创建新的 skill
- skill_validate: 验证已有 skill 的格式完整性
- skill_template: 获取可用的模板列表

设计哲学：
- AI 完全自主创建 skills（元技能自举）
- 模板化保证一致性
- 验证确保格式正确
"""

import json
import re
import time
from pathlib import Path
from typing import Dict, Any, Optional

from loguru import logger

# ===== 模板定义 =====

_TEMPLATES = {
    "basic": {
        "name": "基础模板",
        "description": "通用技能，无特殊子目录需求。仅生成 SKILL.md。",
        "subdirs": [],
        "filename": "basic.md",
    },
    "document": {
        "name": "文档处理模板",
        "description": "PDF/Word/Excel 等文档处理技能。会自动创建 references/ 子目录。",
        "subdirs": ["references"],
        "filename": "document.md",
    },
    "data": {
        "name": "数据处理模板",
        "description": "数据分析、SQL 查询等数据类技能。会自动创建 references/ 和 templates/ 子目录。",
        "subdirs": ["references", "templates"],
        "filename": "data.md",
    },
    "web": {
        "name": "Web/API 模板",
        "description": "API 调用、网页抓取等网络类技能。会自动创建 scripts/ 和 references/ 子目录。",
        "subdirs": ["scripts", "references"],
        "filename": "basic.md",
    },
    "automation": {
        "name": "自动化模板",
        "description": "CI/CD、自动化流程等技能。会自动创建 scripts/ 和 templates/ 子目录。",
        "subdirs": ["scripts", "templates"],
        "filename": "basic.md",
    },
    "ai": {
        "name": "AI 增强模板",
        "description": "大模型增强、提示词优化等 AI 类技能。会自动创建 references/ 子目录。",
        "subdirs": ["references"],
        "filename": "basic.md",
    },
}

# ===== 工具函数 =====

def _sanitize_name(name: str) -> str:
    """将名称转换为安全的目录名/ID
    
    Args:
        name: 原始名称（如 "PDF Reader" 或 "pdf-reader"）
    
    Returns:
        安全的 kebab-case 字符串
    """
    # 转小写
    name = name.lower().strip()
    # 替换空格和特殊字符为连字符
    name = re.sub(r'[^a-z0-9\u4e00-\u9fff\-]', '-', name)
    # 合并连续连字符
    name = re.sub(r'-+', '-', name)
    # 去掉首尾连字符
    name = name.strip('-')
    return name


def _to_display_name(name: str) -> str:
    """将 kebab-case 转换为可读名称
    
    Args:
        name: kebab-case 名称（如 "pdf-reader"）
    
    Returns:
        可读名称（如 "PDF Reader"）
    """
    # 按连字符分割
    parts = name.split('-')
    # 每个单词首字母大写
    display = ' '.join(part.capitalize() for part in parts)
    return display


def _get_templates_dir() -> Path:
    """获取 skill-creator 模板目录"""
    # skill_creator_tools.py 在 backend/tools/ 下，需上溯两级到 backend/.claude/
    here = Path(__file__).parent.parent
    return here / ".claude" / "skills" / "meta" / "skill-creator" / "templates"


def _load_template(template_type: str) -> Optional[str]:
    """加载模板文件内容
    
    Args:
        template_type: 模板类型（basic/document/data 等）
    
    Returns:
        模板文件内容，或 None
    """
    template_info = _TEMPLATES.get(template_type)
    if not template_info:
        return None
    
    template_file = _get_templates_dir() / template_info["filename"]
    if not template_file.exists():
        logger.warning(f"[SkillCreator] 模板文件不存在: {template_file}")
        return None
    
    try:
        return template_file.read_text(encoding="utf-8")
    except Exception as e:
        logger.warning(f"[SkillCreator] 读取模板失败: {e}")
        return None


def _render_template(template: str, params: Dict[str, str]) -> str:
    """填充模板参数
    
    Args:
        template: 模板内容
        params: 参数字典
    
    Returns:
        渲染后的内容
    """
    result = template
    for key, value in params.items():
        placeholder = "{" + key + "}"
        result = result.replace(placeholder, value)
    return result


def _create_skill_directory(skills_dir: Path, category: str, name: str, subdirs: list) -> Optional[Path]:
    """创建 skill 目录结构
    
    Args:
        skills_dir: skills 根目录
        category: 分类
        name: skill 名称
        subdirs: 子目录列表
    
    Returns:
        skill 目录路径，或 None（如果已存在）
    """
    skill_dir = skills_dir / category / name
    
    if skill_dir.exists():
        # 检查是否已有 SKILL.md
        if (skill_dir / "SKILL.md").exists():
            logger.warning(f"[SkillCreator] Skill 已存在: {skill_dir}")
            return None
    
    # 创建目录
    skill_dir.mkdir(parents=True, exist_ok=True)
    
    # 创建子目录
    for subdir in subdirs:
        (skill_dir / subdir).mkdir(parents=True, exist_ok=True)
    
    logger.info(f"[SkillCreator] 已创建目录: {skill_dir}")
    return skill_dir


def _validate_skill(skill_dir: Path) -> Dict[str, Any]:
    """验证 skill 格式完整性
    
    Args:
        skill_dir: skill 目录路径
    
    Returns:
        验证结果 dict
    """
    issues = []
    warnings = []
    
    # 检查 SKILL.md 是否存在
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.exists():
        return {
            "valid": False,
            "issues": ["缺少 SKILL.md 文件"],
            "warnings": [],
        }
    
    # 读取内容
    try:
        content = skill_md.read_text(encoding="utf-8")
    except Exception as e:
        return {
            "valid": False,
            "issues": [f"无法读取 SKILL.md: {e}"],
            "warnings": [],
        }
    
    # 检查 frontmatter
    if not content.startswith("---"):
        issues.append("缺少 YAML frontmatter（必须以 --- 开头）")
    else:
        # 检查必要的 frontmatter 字段
        end_idx = content.find("---", 3)
        if end_idx == -1:
            issues.append("YAML frontmatter 未正确关闭（缺少结束 ---）")
        else:
            fm_text = content[3:end_idx].strip()
            required_fields = ["id", "name", "description"]
            for field in required_fields:
                if f"{field}:" not in fm_text:
                    issues.append(f"缺少必需字段: {field}")
    
    # 检查 body
    body_start = content.find("---", 3) + 3 if content.startswith("---") else 0
    body = content[body_start:].strip()
    if not body:
        warnings.append("SKILL.md body 为空")
    
    # 检查目录结构
    expected_subdirs = ["references", "templates", "scripts", "assets"]
    existing_dirs = []
    for subdir_name in expected_subdirs:
        subdir = skill_dir / subdir_name
        if subdir.exists() and subdir.is_dir():
            files = [f.name for f in subdir.iterdir() if f.is_file()]
            if files:
                existing_dirs.append(subdir_name)
    
    return {
        "valid": len(issues) == 0,
        "issues": issues,
        "warnings": warnings,
        "existing_subdirs": existing_dirs,
    }


# ===== 全局状态 =====

_skills_dir: str = ""


def init_skill_creator(skills_dir: str) -> None:
    """初始化 skill creator（启动时调用）
    
    Args:
        skills_dir: .claude/skills/ 目录路径
    """
    global _skills_dir
    _skills_dir = skills_dir
    logger.info(f"[SkillCreator] 已初始化, skills_dir={skills_dir}")


# ===== MCP 工具 =====

def create_skill_creator_server():
    """创建 Skill Creator MCP Server
    
    使用 claude_agent_sdk 的 @tool 和 create_sdk_mcp_server。
    注册 3 个工具：
    - skill_create: 创建新 skill
    - skill_validate: 验证 skill 格式
    - skill_template: 获取模板列表
    
    Returns:
        SDK MCP Server dict 或 None
    """
    try:
        from claude_agent_sdk import tool, create_sdk_mcp_server
        
        @tool(
            "skill_create",
            "创建一个新的 skill。根据 name/description/category/type 自动生成 SKILL.md 并创建目录结构。"
            "创建后会刷新 skills 缓存，新 skill 立即可用。"
            "config 参数为可选，用于声明技能的配置需求（如 API Key、代理 URL 等）。",
            {
                "name": str,
                "description": str,
                "category": str,
                "type": str,
                "usage": str,
                "config": str,
            },
        )
        async def skill_create(args):
            logger.info(f"[🛠️ SkillCreator] skill_create 被调用: name={args.get('name')}, category={args.get('category')}, type={args.get('type')}")
            result = await _create_skill_handler(args)
            return result
        
        @tool(
            "skill_validate",
            "验证已创建的 skill 格式完整性。检查 SKILL.md 的 YAML frontmatter、必需字段、目录结构等。",
            {
                "name": str,
            },
        )
        async def skill_validate(args):
            logger.info(f"[🛠️ SkillCreator] skill_validate 被调用: name={args.get('name')}")
            result = await _validate_skill_handler(args)
            return result
        
        @tool(
            "skill_template",
            "获取可用的 skill 模板列表。返回所有预设模板的类型和说明，帮助用户选择合适的模板类型。",
            {},
        )
        async def skill_template(args):
            logger.info(f"[🛠️ SkillCreator] skill_template 被调用")
            result = await _template_list_handler(args)
            return result
        
        server = create_sdk_mcp_server(
            name="skill_creator",
            version="1.0.0",
            tools=[skill_create, skill_validate, skill_template],
        )
        
        logger.info("[🛠️ SkillCreator] MCP Server 已创建 (3 个工具)")
        return server
        
    except ImportError as e:
        logger.warning(f"[SkillCreator] SDK 不可用，skill creator 工具未注册: {e}")
        return None


async def _create_skill_handler(args: dict) -> dict:
    """skill_create 工具处理函数
    
    流程：
    1. 验证必填参数
    2. 清理名称
    3. 加载模板
    4. 渲染模板内容
    5. 创建目录结构
    6. 写入 SKILL.md
    7. 刷新 skills 缓存
    """
    name = args.get("name", "")
    description = args.get("description", "")
    category = args.get("category", "other")
    template_type = args.get("type", "basic")
    usage = args.get("usage", "")
    
    # 验证必填参数
    if not name:
        return {
            "content": [{"type": "text", "text": json.dumps({
                "success": False,
                "error": "缺少必填参数: name",
            }, ensure_ascii=False)}]
        }
    
    if not description:
        return {
            "content": [{"type": "text", "text": json.dumps({
                "success": False,
                "error": "缺少必填参数: description",
            }, ensure_ascii=False)}]
        }
    
    if not _skills_dir:
        return {
            "content": [{"type": "text", "text": json.dumps({
                "success": False,
                "error": "Skill Creator 未正确初始化（_skills_dir 为空）",
            }, ensure_ascii=False)}]
        }
    
    # 检查模板是否有效
    template_info = _TEMPLATES.get(template_type)
    if not template_info:
        available = list(_TEMPLATES.keys())
        return {
            "content": [{"type": "text", "text": json.dumps({
                "success": False,
                "error": f"不支持的模板类型: '{template_type}'",
                "available_templates": available,
                "hint": f"请使用 skill_template 查看可用模板。支持的模板类型: {', '.join(available)}",
            }, ensure_ascii=False)}]
        }
    
    # 清理名称
    safe_name = _sanitize_name(name)
    display_name = args.get("display_name") or _to_display_name(safe_name)
    en_name = _sanitize_name(name).replace('-', ' ').title()
    skill_id = f"{category}-{safe_name}"
    
    # 加载模板
    template_content = _load_template(template_type)
    if not template_content:
        return {
            "content": [{"type": "text", "text": json.dumps({
                "success": False,
                "error": f"模板 '{template_type}' 文件加载失败",
                "template_file": str(_get_templates_dir() / template_info["filename"]),
            }, ensure_ascii=False)}]
        }
    
    # 处理 config 参数（JSON 字符串或 dict）
    config_raw = args.get("config")
    config_yaml = ""
    if config_raw:
        try:
            if isinstance(config_raw, str):
                config_dict = json.loads(config_raw)
            elif isinstance(config_raw, dict):
                config_dict = config_raw
            else:
                config_dict = {}
            
            # 将 config dict 渲染为 YAML 片段
            config_lines = ["config:"]
            for key, item in config_dict.items():
                if isinstance(item, dict):
                    config_lines.append(f"  {key}:")
                    for sub_key, sub_val in item.items():
                        if isinstance(sub_val, bool):
                            config_lines.append(f"    {sub_key}: {str(sub_val).lower()}")
                        elif isinstance(sub_val, (int, float)):
                            config_lines.append(f"    {sub_key}: {sub_val}")
                        else:
                            config_lines.append(f'    {sub_key}: "{sub_val}"')
                else:
                    if isinstance(item, bool):
                        config_lines.append(f"  {key}: {str(item).lower()}")
                    elif isinstance(item, (int, float)):
                        config_lines.append(f"  {key}: {item}")
                    else:
                        config_lines.append(f'  {key}: "{item}"')
            config_yaml = "\n" + "\n".join(config_lines)
        except (json.JSONDecodeError, TypeError) as e:
            logger.warning(f"[SkillCreator] config 参数解析失败: {e}")
            config_yaml = ""

    # 渲染模板
    rendered = _render_template(template_content, {
        "category": category,
        "name": safe_name,
        "name_display": display_name,
        "en_name": en_name,
        "description": description,
        "usage": usage or "暂无详细使用说明",
    })

    # 如果有 config，追加到 frontmatter 尾部（在结束的 --- 之前）
    if config_yaml:
        # 找到 frontmatter 结束位置
        end_marker = "\n---\n"
        end_idx = rendered.find(end_marker)
        if end_idx != -1:
            # 在 --- 之前插入 config YAML
            rendered = rendered[:end_idx] + config_yaml + rendered[end_idx:]
    
    # 创建目录
    skills_path = Path(_skills_dir)
    skill_dir = _create_skill_directory(skills_path, category, safe_name, template_info["subdirs"])
    
    if skill_dir is None:
        return {
            "content": [{"type": "text", "text": json.dumps({
                "success": False,
                "error": f"Skill '{display_name}' 已存在（{category}/{safe_name}/SKILL.md）",
                "hint": "可以使用不同的 name 创建，或先删除已有 skill 后再创建。",
            }, ensure_ascii=False)}]
        }
    
    # 写入 SKILL.md
    skill_md_path = skill_dir / "SKILL.md"
    try:
        skill_md_path.write_text(rendered, encoding="utf-8")
        logger.info(f"[SkillCreator] 已写入 SKILL.md: {skill_md_path}")
    except Exception as e:
        logger.error(f"[SkillCreator] 写入 SKILL.md 失败: {e}")
        return {
            "content": [{"type": "text", "text": json.dumps({
                "success": False,
                "error": f"写入 SKILL.md 失败: {e}",
            }, ensure_ascii=False)}]
        }
    
    # 刷新 SkillManager 缓存（使新 skill 立即生效）
    try:
        from backend.services.skill_manager import get_skill_manager_safe
        manager = get_skill_manager_safe()
        if manager:
            manager.reload()
            logger.info(f"[SkillCreator] SkillManager 缓存已刷新")
        else:
            logger.warning(f"[SkillCreator] SkillManager 未初始化，跳过缓存刷新")
    except Exception as e:
        logger.warning(f"[SkillCreator] 刷新 SkillManager 缓存失败: {e}")
    
    return {
        "content": [{"type": "text", "text": json.dumps({
            "success": True,
            "name": display_name,
            "id": skill_id,
            "path": f"{category}/{safe_name}",
            "absolute_path": str(skill_dir),
            "category": category,
            "type": template_type,
            "description": description,
            "created_subdirs": template_info["subdirs"],
            "message": (
                f"✅ 已创建 skill: {display_name}\n"
                f"   ID: {skill_id}\n"
                f"   路径: {category}/{safe_name}/\n"
                f"   模板: {template_type}\n\n"
                f"📋 后续操作:\n"
                f"   1. 使用 skill_validate(name='{display_name}') 验证格式\n"
                f"   2. 使用技能系统的 skills_list 查看新 skill\n"
                f"   3. 可以在 references/ 或 templates/ 子目录添加辅助文件"
            ),
        }, ensure_ascii=False)}]
    }


async def _validate_skill_handler(args: dict) -> dict:
    """skill_validate 工具处理函数"""
    name = args.get("name", "")
    
    if not name:
        return {
            "content": [{"type": "text", "text": json.dumps({
                "success": False,
                "error": "缺少必填参数: name",
            }, ensure_ascii=False)}]
        }
    
    if not _skills_dir:
        return {
            "content": [{"type": "text", "text": json.dumps({
                "success": False,
                "error": "Skill Creator 未初始化",
            }, ensure_ascii=False)}]
        }
    
    # 从 SkillManager 查找 skill
    from backend.services.skill_manager import get_skill_manager_safe
    manager = get_skill_manager_safe()
    all_skills = manager.get_all_skills() if manager else []
    
    # 按名称模糊匹配
    matches = [s for s in all_skills if name.lower() in s["name"].lower()]
    
    if not matches:
        available = [s["name"] for s in all_skills[:20]]
        return {
            "content": [{"type": "text", "text": json.dumps({
                "success": False,
                "error": f"未找到名称为 '{name}' 的 skill",
                "hint": "请使用 skills_list 查看所有可用 skills",
                "available_skills": available if all_skills else [],
            }, ensure_ascii=False)}]
        }
    
    # 取第一个匹配结果
    skill_info = matches[0]
    skill_dir = skill_info.get("skill_dir")
    
    if not skill_dir:
        return {
            "content": [{"type": "text", "text": json.dumps({
                "success": False,
                "error": f"Skill '{name}' 的目录信息不可用",
            }, ensure_ascii=False)}]
        }
    
    result = _validate_skill(skill_dir)
    
    # 添加 skill 基本信息
    result["name"] = skill_info["name"]
    result["path"] = skill_info.get("path", "")
    result["category"] = skill_info.get("category")
    
    return {
        "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]
    }


async def _template_list_handler(args: dict) -> dict:
    """skill_template 工具处理函数"""
    templates = []
    for key, info in _TEMPLATES.items():
        templates.append({
            "type": key,
            "name": info["name"],
            "description": info["description"],
            "subdirs": info["subdirs"],
        })
    
    return {
        "content": [{"type": "text", "text": json.dumps({
            "success": True,
            "templates": templates,
            "count": len(templates),
            "hint": (
                "选择合适的模板类型后，使用 skill_create 创建 skill。\n"
                "示例: skill_create(name='pdf-reader', description='读取PDF文件', "
                "category='document', type='document', usage='支持文本提取和表格识别')"
            ),
        }, ensure_ascii=False)}]
    }