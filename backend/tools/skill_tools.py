"""
Skill MCP 工具

通过 Claude Agent SDK 的 @tool 装饰器注册两个工具：
- skills_list: 列出所有可用 skills（渐进式披露 Tier 1）
- skill_view: 加载完整 skill 内容（渐进式披露 Tier 2-3）

参考 new_agent/tools/skills_tool.py 的渐进式披露设计。

注意：所有数据统一从 SkillManager 获取，不再维护独立缓存。
"""

import json
from typing import Dict, Any

from loguru import logger

from backend.services.skill_loader import (
    load_skill_content,
    load_skill_file,
    format_skills_prompt,
)
from backend.services.skill_manager import get_skill_manager_safe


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


def _get_manager_skills() -> list[Dict[str, Any]]:
    """从 SkillManager 获取已启用的 skills
    
    Returns:
        已启用 category 下的 skills 列表
    """
    manager = get_skill_manager_safe()
    if not manager:
        return []
    return manager.get_enabled_skills()


def _get_manager_all_skills() -> list[Dict[str, Any]]:
    """从 SkillManager 获取所有 skills（不分启用状态）
    
    Returns:
        所有 skills 列表
    """
    manager = get_skill_manager_safe()
    if not manager:
        return []
    return manager.get_all_skills()


def _get_manager_categories() -> list[str]:
    """从 SkillManager 获取所有 category 列表
    
    Returns:
        category 名称列表
    """
    manager = get_skill_manager_safe()
    if not manager:
        return []
    return [c["name"] for c in manager.get_categories()]


async def skills_list_handler(args: dict) -> dict:
    """skills_list 工具处理函数
    
    只返回已启用 category 下的 skills（受 skillsConfig 控制）。
    """
    category = args.get("category")
    skills = _get_manager_skills()
    
    if not skills:
        return {
            "content": [{"type": "text", "text": json.dumps({
                "success": True,
                "skills": [],
                "categories": _get_manager_categories(),
                "count": 0,
                "message": "No enabled skills found.",
            }, ensure_ascii=False)}]
        }
    
    # 按 category 过滤
    filtered = skills
    if category:
        filtered = [s for s in skills if s.get("category") == category]
    
    # 提取已启用分类
    enabled_categories = sorted({s.get("category") for s in skills if s.get("category")})
    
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
            "categories": enabled_categories,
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
    
    manager = get_skill_manager_safe()
    if not manager:
        return {
            "content": [{"type": "text", "text": json.dumps({
                "success": False,
                "error": "SkillManager 未初始化",
            }, ensure_ascii=False)}]
        }
    
    skill_info = manager.find_skill_by_name(name)
    
    if not skill_info:
        available = [s["name"] for s in manager.get_all_skills()[:20]]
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
    # 只列出已启用的 skills
    skills = _get_manager_skills()
    if not skills:
        return ""
    
    return format_skills_prompt(skills)