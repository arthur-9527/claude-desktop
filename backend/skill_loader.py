"""
Skill 加载器

扫描 .claude/skills/ 目录，递归发现所有 SKILL.md 文件，
解析 YAML frontmatter 提取元数据。

支持 category 子目录组织：
    .claude/skills/
    └── html/
        ├── dashboard/
        │   ├── SKILL.md
        │   └── references/
        └── deck-tech/
            └── SKILL.md
"""

import re
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

import yaml

# 排除目录
_EXCLUDED_DIRS = frozenset({".git", ".github", "__pycache__"})

# 最多字符
MAX_NAME_LENGTH = 64
MAX_DESCRIPTION_LENGTH = 200


def parse_frontmatter(content: str) -> Tuple[Dict[str, Any], str]:
    """解析 Markdown 文件的 YAML frontmatter
    
    Args:
        content: 文件原始内容
    
    Returns:
        (frontmatter_dict, body_without_frontmatter)
    """
    # 必须从 --- 开始
    if not content.startswith("---"):
        return {}, content
    
    # 找到结束的 ---
    end_idx = content.find("---", 3)
    if end_idx == -1:
        return {}, content
    
    fm_text = content[3:end_idx].strip()
    body = content[end_idx + 3:].strip()
    
    if not fm_text:
        return {}, body
    
    try:
        frontmatter = yaml.safe_load(fm_text) or {}
    except yaml.YAMLError:
        return {}, content
    
    return frontmatter, body


def _get_category_from_path(skill_md_path: Path, skills_dir: Path) -> Optional[str]:
    """从路径提取 category
    
    例如: skills_dir/html/dashboard/SKILL.md → "html"
    """
    try:
        rel = skill_md_path.parent.relative_to(skills_dir)
        parts = rel.parts
        if len(parts) >= 2:
            return parts[0]
    except ValueError:
        pass
    return None


def find_all_skills(skills_dir: Path) -> List[Dict[str, Any]]:
    """递归扫描 skills 目录，发现所有 SKILL.md
    
    Args:
        skills_dir: .claude/skills/ 目录路径
    
    Returns:
        [
            {
                "name": "管理后台仪表板",
                "description": "...",
                "category": "html",
                "path": "html/dashboard",
                "skill_dir": Path(".../html/dashboard"),
            },
            ...
        ]
    """
    if not skills_dir.exists():
        return []
    
    skills = []
    seen_names: set = set()
    
    for skill_md in skills_dir.rglob("SKILL.md"):
        # 跳过排除目录
        if any(part in _EXCLUDED_DIRS for part in skill_md.parts):
            continue
        
        skill_dir = skill_md.parent
        
        try:
            content = skill_md.read_text(encoding="utf-8")[:8000]
            frontmatter, body = parse_frontmatter(content)
        except (UnicodeDecodeError, PermissionError):
            continue
        except Exception:
            continue
        
        # 名称
        name = frontmatter.get("name")
        if not name:
            name = skill_dir.name
        name = name[:MAX_NAME_LENGTH]
        
        if name in seen_names:
            continue
        seen_names.add(name)
        
        # 描述
        description = frontmatter.get("description", "")
        if not description:
            # 从 body 第一行非空非标题提取
            for line in body.split("\n"):
                line = line.strip()
                if line and not line.startswith("#"):
                    description = line[:MAX_DESCRIPTION_LENGTH]
                    break
        
        if len(description) > MAX_DESCRIPTION_LENGTH:
            description = description[:MAX_DESCRIPTION_LENGTH - 3] + "..."
        
        category = _get_category_from_path(skill_md, skills_dir)
        
        # 相对路径（目录/名）
        try:
            rel_dir = str(skill_dir.relative_to(skills_dir))
        except ValueError:
            rel_dir = skill_dir.name
        
        # 检查 linked files
        linked_files = _list_linked_files(skill_dir)
        
        # 解析配置声明（从 frontmatter 的 config 字段）
        config_schema = frontmatter.get("config", {})

        skills.append({
            "name": name,
            "description": description,
            "category": category,
            "path": rel_dir,
            "skill_dir": skill_dir,
            "linked_files": linked_files if linked_files else None,
            "config": config_schema if config_schema else None,
        })
    
    return skills


def _list_linked_files(skill_dir: Path) -> Dict[str, List[str]]:
    """列出 skill 目录下的 linked files（references/templates/scripts/assets）"""
    linked: Dict[str, List[str]] = {}
    
    for subdir_name in ["references", "templates", "scripts", "assets"]:
        subdir = skill_dir / subdir_name
        if not subdir.exists():
            continue
        files = []
        for f in subdir.rglob("*"):
            if f.is_file():
                try:
                    rel = str(f.relative_to(skill_dir))
                    files.append(rel)
                except ValueError:
                    pass
        if files:
            linked[subdir_name] = sorted(files)
    
    return linked


def load_skill_content(skill_dir: Path) -> Optional[str]:
    """读取 SKILL.md 完整内容
    
    Args:
        skill_dir: skill 目录路径
    
    Returns:
        完整的 Markdown 内容（去除 frontmatter 后），或 None
    """
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.exists():
        return None
    
    try:
        content = skill_md.read_text(encoding="utf-8")
        _, body = parse_frontmatter(content)
        return body if body else content
    except Exception:
        return None


def load_skill_file(skill_dir: Path, file_path: str) -> Optional[str]:
    """读取 skill 目录下的指定文件（linked file）
    
    Args:
        skill_dir: skill 目录
        file_path: 相对路径，如 "references/api.md"
    
    Returns:
        文件内容，或 None
    """
    # 安全检查：防止路径遍历
    if ".." in file_path:
        return None
    
    target = skill_dir / file_path
    try:
        # 确保解析后仍在 skill_dir 内
        target = target.resolve()
        skill_dir.resolve()
        if not str(target).startswith(str(skill_dir.resolve())):
            return None
    except Exception:
        return None
    
    if not target.exists() or not target.is_file():
        return None
    
    try:
        return target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return f"[Binary file: {target.name}, size: {target.stat().st_size} bytes]"
    except Exception:
        return None


def find_skill_by_name(skills_dir: Path, name: str) -> Optional[Dict[str, Any]]:
    """按名称查找 skill
    
    Args:
        skills_dir: skills 根目录
        name: skill 名称
    
    Returns:
        skill 元数据 dict，或 None
    """
    all_skills = find_all_skills(skills_dir)
    for s in all_skills:
        if s["name"] == name:
            return s
    return None


def format_skills_prompt(skills: List[Dict[str, Any]], max_count: int = 100) -> str:
    """将 skills 列表格式化为 prompt 片段
    
    按 category 分组，每组列出 name + description。
    
    Args:
        skills: find_all_skills 的返回结果
        max_count: 最多列出的 skill 数量
    
    Returns:
        prompt 文本
    """
    if not skills:
        return ""
    
    # 按 category 分组
    by_cat: Dict[str, List[Dict]] = {}
    uncategorized = []
    
    for s in skills:
        cat = s.get("category")
        if cat:
            by_cat.setdefault(cat, []).append(s)
        else:
            uncategorized.append(s)
    
    lines = ["\n## Available Skills\n"]
    lines.append(f"Use `skills_list` to list all, `skill_view(name)` to load full content.\n")
    
    count = 0
    for cat_name in sorted(by_cat.keys()):
        cat_skills = by_cat[cat_name]
        if count >= max_count:
            break
        lines.append(f"### {cat_name}")
        for s in cat_skills:
            if count >= max_count:
                break
            lines.append(f"- **{s['name']}**: {s['description']}")
            count += 1
        lines.append("")
    
    if uncategorized and count < max_count:
        lines.append("### Other")
        for s in uncategorized:
            if count >= max_count:
                break
            lines.append(f"- **{s['name']}**: {s['description']}")
            count += 1
        lines.append("")
    
    return "\n".join(lines)