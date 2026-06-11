"""
Skill MCP 工具

通过 Claude Agent SDK 的 @tool 装饰器注册两个工具：
- skills_list: 列出所有可用 skills（渐进式披露 Tier 1）
- skill_view: 加载完整 skill 内容（渐进式披露 Tier 2-3）

参考 new_agent/tools/skills_tool.py 的渐进式披露设计。
"""

import json
from typing import Dict, Any

from loguru import logger

from .skill_loader import (
    find_all_skills,
    find_skill_by_name,
    load_skill_content,
    load_skill_file,
    format_skills_prompt,
)

# 全局 skills 缓存（启动时加载一次）
_skills_cache: list[Dict[str, Any]] | None = None
_skills_dir: str = ""


def init_skills(skills_dir: str) -> list[Dict[str, Any]]:
    """初始化 skills 缓存（启动时调用一次）
    
    Args:
        skills_dir: .claude/skills/ 目录路径
    
    Returns:
        所有 skills 的元数据列表
    """
    global _skills_cache, _skills_dir
    _skills_dir = skills_dir
    
    from pathlib import Path
    skills = find_all_skills(Path(skills_dir))
    _skills_cache = skills
    
    logger.info(f"[SkillTools] 已加载 {len(skills)} 个 skills")
    return skills


def get_all_skills() -> list[Dict[str, Any]]:
    """获取所有 skills（使用缓存）"""
    global _skills_cache
    if _skills_cache is None:
        return []
    return _skills_cache


# ===== MCP 工具函数（通过 SDK @tool 装饰器注册） =====

def create_skills_mcp_server():
    """创建 skills MCP Server
    
    使用 claude_agent_sdk 的 @tool 和 create_sdk_mcp_server。
    注意：此函数在 config.py 中调用，依赖 SDK 已安装。
    
    Returns:
        SDK MCP Server dict 或 None
    """
    try:
        from claude_agent_sdk import tool, create_sdk_mcp_server
        
        @tool("skills_list", "List all available skills with name and description", {
            "category": str,
        })
        async def skills_list(args):
            return await skills_list_handler(args)
        
        @tool("skill_view", "Load full content of a skill or a linked file within it", {
            "name": str,
            "file_path": str,
        })
        async def skill_view(args):
            return await skill_view_handler(args)
        
        server = create_sdk_mcp_server(
            name="skills",
            version="1.0.0",
            tools=[skills_list, skill_view],
        )
        
        logger.info("[SkillTools] MCP Server 已创建")
        return server
        
    except ImportError as e:
        logger.warning(f"[SkillTools] SDK 不可用，skills 工具未注册: {e}")
        return None


async def skills_list_handler(args: dict) -> dict:
    """skills_list 工具处理函数"""
    category = args.get("category")
    skills = get_all_skills()
    
    if not skills:
        return {
            "content": [{"type": "text", "text": json.dumps({
                "success": True,
                "skills": [],
                "categories": [],
                "count": 0,
                "message": "No skills found.",
            }, ensure_ascii=False)}]
        }
    
    # 按 category 过滤
    filtered = skills
    if category:
        filtered = [s for s in skills if s.get("category") == category]
    
    # 提取分类
    categories = sorted({s.get("category") for s in skills if s.get("category")})
    
    # 排序
    sorted_skills = sorted(filtered, key=lambda s: (s.get("category") or "", s["name"]))
    
    result_skills = []
    for s in sorted_skills:
        result_skills.append({
            "name": s["name"],
            "description": s["description"],
            "category": s.get("category"),
        })
    
    return {
        "content": [{"type": "text", "text": json.dumps({
            "success": True,
            "skills": result_skills,
            "categories": categories,
            "count": len(result_skills),
            "hint": "Use skill_view(name) to load full content of a skill.",
        }, ensure_ascii=False)}]
    }


async def skill_view_handler(args: dict) -> dict:
    """skill_view 工具处理函数"""
    from pathlib import Path
    
    name = args.get("name", "")
    file_path = args.get("file_path")
    
    if not name:
        return {
            "content": [{"type": "text", "text": json.dumps({
                "success": False,
                "error": "Missing required parameter: name",
            }, ensure_ascii=False)}]
        }
    
    if not _skills_dir:
        return {
            "content": [{"type": "text", "text": json.dumps({
                "success": False,
                "error": "Skills 未初始化",
            }, ensure_ascii=False)}]
        }
    
    skills_dir = Path(_skills_dir)
    skill_info = find_skill_by_name(skills_dir, name)
    
    if not skill_info:
        all_skills = get_all_skills()
        available = [s["name"] for s in all_skills[:20]]
        return {
            "content": [{"type": "text", "text": json.dumps({
                "success": False,
                "error": f"Skill '{name}' not found.",
                "available_skills": available,
                "hint": "Use skills_list to see all available skills.",
            }, ensure_ascii=False)}]
        }
    
    skill_dir = skill_info["skill_dir"]
    
    if file_path:
        content = load_skill_file(skill_dir, file_path)
        if content is None:
            linked = skill_info.get("linked_files", {})
            return {
                "content": [{"type": "text", "text": json.dumps({
                    "success": False,
                    "error": f"File '{file_path}' not found in skill '{name}'.",
                    "available_files": linked,
                    "hint": "Use one of the available file paths above.",
                }, ensure_ascii=False)}]
            }
        
        return {
            "content": [{"type": "text", "text": json.dumps({
                "success": True,
                "name": name,
                "file": file_path,
                "content": content,
            }, ensure_ascii=False)}]
        }
    
    content = load_skill_content(skill_dir)
    if not content:
        return {
            "content": [{"type": "text", "text": json.dumps({
                "success": False,
                "error": f"Failed to read skill content for '{name}'.",
            }, ensure_ascii=False)}]
        }
    
    result = {
        "success": True,
        "name": skill_info["name"],
        "description": skill_info["description"],
        "content": content,
        "category": skill_info.get("category"),
        "path": skill_info.get("path"),
    }
    
    if skill_info.get("linked_files"):
        result["linked_files"] = skill_info["linked_files"]
        result["usage_hint"] = (
            "To view linked files, call skill_view with file_path parameter "
            "(e.g., skill_view(name='...', file_path='references/api.md'))"
        )
    
    return {
        "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]
    }


# ===== 构建 prompt 片段 =====

def build_skills_system_prompt() -> str:
    """构建 skills 系统提示（启动时注入）
    
    在 system prompt 中列出所有可用的 skills，
    让 LLM 知道有哪些 skills 可以用。
    
    Returns:
        prompt 文本
    """
    skills = get_all_skills()
    if not skills:
        return ""
    
    return format_skills_prompt(skills)