"""
Skills 统一管理器

按 category（目录）级别管理，而不是每个子 skill。

职责：
1. 扫描 skills 目录，发现所有 categories
2. 读取/保存 skillsConfig（按 category 配置）
3. 管理各 category 的启用/禁用
4. 管理服务型 category 的生命周期（如 vision 需要启动后台服务）
5. 构建动态 skill 提示词
"""

import json
from pathlib import Path
from typing import Dict, Any, List, Optional, Set
from loguru import logger

from backend.services.skill_loader import find_all_skills


# 服务型 category → 模块名映射（需启动后台服务）
_SERVICE_CATEGORIES: Dict[str, str] = {
    "vision": "vision_service",
}

# category 显示顺序（越靠前越优先）
_CATEGORY_ORDER: List[str] = [
    "vision", "desktop", "web", "html", "document", "data", "visualization", "meta",
]

# category 显示名称
_CATEGORY_LABELS: Dict[str, str] = {
    "vision": "视觉模型",
    "desktop": "桌面控制",
    "web": "网络工具",
    "html": "HTML 模板",
    "document": "文档处理",
    "data": "数据处理",
    "visualization": "可视化图表",
    "meta": "元技能",
}

# category 描述
_CATEGORY_DESCRIPTIONS: Dict[str, str] = {
    "vision": "本地多模态视觉服务（图片理解、OCR、坐标提取）",
    "desktop": "桌面自动化（截图、鼠标、键盘操作）",
    "web": "网页抓取、API 调用、OAuth 认证",
    "html": "HTML/CSS 模板生成（仪表盘、幻灯片、邮件等）",
    "document": "PDF、Word、Excel、Markdown 文档解析处理",
    "data": "SQL 查询、CSV/JSON 处理、数据可视化",
    "visualization": "Mermaid 图表、ECharts 配置、思维导图",
    "meta": "创建新的 Skill",
}

# category 默认配置
_CATEGORY_DEFAULT_CONFIG: Dict[str, Dict[str, Any]] = {
    "vision": {"enabled": False, "port": 8889},
}


class SkillManager:
    """Skills 统一管理器（按 category 级别）"""

    def __init__(self, skills_dir: Path, config_dir: Path):
        self._skills_dir = skills_dir
        self._config_dir = config_dir
        # 所有 skills（子 skill 级别，用于子 skill 计数）
        self._skills_cache: List[Dict[str, Any]] = []
        # category 配置 {category: {enabled, port, ...}}
        self._category_config: Dict[str, Dict[str, Any]] = {}
        # 运行时状态（服务型 category）
        self._service_states: Dict[str, Dict[str, Any]] = {}

    # ===== 初始化 =====

    def initialize(self) -> None:
        """初始化：扫描 skills，加载配置"""
        self._scan_skills()
        self._load_config()
        self._migrate_legacy_config()

        # 统计
        cats = self.get_categories()
        enabled_cats = [c for c in cats if self.is_category_enabled(c["name"])]
        logger.info(
            f"[SkillManager] 初始化完成: "
            f"total_categories={len(cats)}, enabled={len(enabled_cats)}, "
            f"total_skills={len(self._skills_cache)}"
        )

    def _scan_skills(self) -> None:
        """扫描 skills 目录"""
        self._skills_cache = find_all_skills(self._skills_dir)
        logger.info(f"[SkillManager] 扫描到 {len(self._skills_cache)} 个子 skills")

    def _load_config(self) -> None:
        """从 settings.json 加载 skillsConfig"""
        settings_path = self._config_dir / "settings.json"
        if not settings_path.exists():
            self._category_config = {}
            return

        try:
            settings = json.loads(settings_path.read_text(encoding="utf-8"))
            agent_settings = settings.get("taskAgent", {})
            loaded = agent_settings.get("skillsConfig", {})
            # 保留所有配置：
            # - category 级别（如 "vision"）
            # - skill 级别（如 "skill:web-scraper"）
            self._category_config = {
                k: v for k, v in loaded.items()
                if k in _CATEGORY_LABELS or k.startswith("skill:")
            }
            logger.info(f"[SkillManager] 已加载 {len(self._category_config)} 个配置")
        except (json.JSONDecodeError, IOError) as e:
            logger.warning(f"[SkillManager] 配置加载失败: {e}")
            self._category_config = {}

    def _save_config(self) -> None:
        """保存 category 配置到 settings.json"""
        settings_path = self._config_dir / "settings.json"
        try:
            if settings_path.exists():
                settings = json.loads(settings_path.read_text(encoding="utf-8"))
            else:
                settings = {}

            if "taskAgent" not in settings:
                settings["taskAgent"] = {}

            settings["taskAgent"]["skillsConfig"] = self._category_config

            settings_path.write_text(
                json.dumps(settings, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            logger.info(f"[SkillManager] 配置已保存 ({len(self._category_config)} 项)")
        except Exception as e:
            logger.warning(f"[SkillManager] 配置保存失败: {e}")

    def _migrate_legacy_config(self) -> None:
        """迁移旧配置（visionEnabled → category:vision）"""
        settings_path = self._config_dir / "settings.json"
        if not settings_path.exists():
            return

        try:
            settings = json.loads(settings_path.read_text(encoding="utf-8"))
            agent_settings = settings.get("taskAgent", {})

            # 旧版：visionEnabled → 迁移到 category "vision"
            legacy_enabled = agent_settings.get("visionEnabled")
            if legacy_enabled is not None and "vision" not in self._category_config:
                self._category_config["vision"] = {
                    "enabled": legacy_enabled,
                    "port": agent_settings.get("visionPort", 8889),
                }
                self._save_config()
                logger.info(
                    f"[SkillManager] 已迁移旧配置: visionEnabled={legacy_enabled} "
                    f"→ skillsConfig.vision"
                )
        except Exception as e:
            logger.warning(f"[SkillManager] 旧配置迁移失败: {e}")

    # ===== 供 skill_tools.py 使用的查询方法 =====

    def find_skill_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        """按名称查找 skill（从缓存）

        Args:
            name: skill 名称

        Returns:
            skill 元数据 dict，或 None
        """
        for s in self._skills_cache:
            if s["name"] == name:
                return s
        return None

    def get_skill_dir(self, name: str) -> Optional[Path]:
        """获取 skill 目录路径

        Args:
            name: skill 名称

        Returns:
            Path 或 None
        """
        skill = self.find_skill_by_name(name)
        if skill:
            return skill.get("skill_dir")
        return None

    def get_all_skills(self) -> List[Dict[str, Any]]:
        """获取所有 skills（不分启用状态）

        Returns:
            skills 列表
        """
        return self._skills_cache.copy()

    def reload(self) -> None:
        """重新加载"""
        self._scan_skills()
        self._load_config()
        logger.info("[SkillManager] 已重新加载")

    # ===== Category 查询 =====

    def get_categories(self) -> List[Dict[str, Any]]:
        """获取所有 category 列表
        
        Returns:
            [
                {
                    "name": "vision",
                    "label": "视觉模型",
                    "description": "...",
                    "skill_count": 1,
                },
                ...
            ]
        """
        # 从 skills 中提取所有存在的 category
        cats_in_skills: Set[str] = set()
        for s in self._skills_cache:
            cat = s.get("category")
            if cat:
                cats_in_skills.add(cat)

        # 按 _CATEGORY_ORDER 排序（vision 排最前面），未知的放最后
        known = [k for k in _CATEGORY_ORDER if k in cats_in_skills]
        unknown = [k for k in cats_in_skills if k not in _CATEGORY_ORDER]
        known.extend(sorted(unknown))

        result = []
        for cat_name in known:
            count = sum(1 for s in self._skills_cache if s.get("category") == cat_name)
            result.append({
                "name": cat_name,
                "label": _CATEGORY_LABELS.get(cat_name, cat_name),
                "description": _CATEGORY_DESCRIPTIONS.get(cat_name, ""),
                "skill_count": count,
            })

        return result

    def get_category_config(self, category: str) -> Dict[str, Any]:
        """获取 category 配置"""
        return self._category_config.get(category, {})

    def is_service_category(self, category: str) -> bool:
        """判断是否为服务型 category"""
        return category in _SERVICE_CATEGORIES

    def is_category_enabled(self, category: str) -> bool:
        """判断 category 是否启用"""
        config = self._category_config.get(category, {})
        # 没配过的默认启用（除了 vision 默认禁用）
        if not config:
            if category in _CATEGORY_DEFAULT_CONFIG:
                return _CATEGORY_DEFAULT_CONFIG[category].get("enabled", True)
            return True
        return config.get("enabled", True)

    # ===== 配置管理 =====

    def set_category_enabled(self, category: str, enabled: bool) -> None:
        """设置 category 启用状态"""
        if category not in self._category_config:
            self._category_config[category] = {}
        self._category_config[category]["enabled"] = enabled
        self._save_config()

    def set_category_config_value(self, category: str, key: str, value: Any) -> None:
        """设置 category 配置项的某个值"""
        if category not in self._category_config:
            self._category_config[category] = {}
        self._category_config[category][key] = value
        self._save_config()

    def set_category_config(self, category: str, config: Dict[str, Any]) -> None:
        """设置 category 完整配置"""
        self._category_config[category] = config
        self._save_config()

    # ===== Skills 查询（按 category 过滤） =====

    def get_skills_in_category(self, category: str) -> List[Dict[str, Any]]:
        """获取指定 category 下的所有 skills"""
        return [s for s in self._skills_cache if s.get("category") == category]

    def get_enabled_skills(self) -> List[Dict[str, Any]]:
        """获取所有已启用 category 下的 skills"""
        result = []
        for s in self._skills_cache:
            cat = s.get("category")
            if cat and self.is_category_enabled(cat):
                result.append(s)
        return result

    # ===== Skill 级别配置管理 =====

    def _get_skill_config_path(self, skill_name: str) -> str:
        """获取 skill 配置在 settings.json 中的键"""
        return f"skill:{skill_name}"

    def get_skill_config(self, skill_name: str) -> Dict[str, Any]:
        """获取 skill 的用户自定义配置（合并默认值）

        Args:
            skill_name: skill 名称

        Returns:
            合并了 schema 默认值的配置字典
        """
        # 从缓存中查找 skill 的 config schema
        schema = None
        for s in self._skills_cache:
            if s["name"] == skill_name:
                schema = s.get("config")
                break

        if not schema:
            return {}

        # 获取用户存储的配置值
        config_key = self._get_skill_config_path(skill_name)
        stored = self._category_config.get(config_key, {})

        # 合并：取 schema 中的默认值，用存储值覆盖
        result = {}
        for key, item in schema.items():
            if isinstance(item, dict):
                default = item.get("default", "")
                result[key] = stored.get(key, default)
            else:
                result[key] = stored.get(key, item)

        # 存储值中可能有 schema 未定义的额外字段
        for key, value in stored.items():
            if key not in result:
                result[key] = value

        return result

    def set_skill_config(self, skill_name: str, config: Dict[str, Any]) -> None:
        """设置 skill 的用户自定义配置

        Args:
            skill_name: skill 名称
            config: 配置字典 {key: value, ...}
        """
        config_key = self._get_skill_config_path(skill_name)
        self._category_config[config_key] = config
        self._save_config()
        logger.info(f"[SkillManager] 已保存 skill 配置: {skill_name}, {len(config)} 项")

    def get_skills_with_config(self) -> List[Dict[str, Any]]:
        """获取所有 skills 及它们的配置状态

        Returns:
            [
                {
                    "name": "web-scraper",
                    "description": "...",
                    "category": "web",
                    "config": {...schema...},
                    "user_config": {...当前用户值...},
                },
                ...
            ]
        """
        result = []
        for s in self._skills_cache:
            schema = s.get("config")
            if not schema:
                continue  # 只有声明了 config 的才返回
            result.append({
                "name": s["name"],
                "description": s["description"],
                "category": s.get("category"),
                "config": schema,
                "user_config": self.get_skill_config(s["name"]),
            })
        return result

    # ===== 提示词构建 =====

    def build_skills_prompt(self) -> str:
        """构建启用的 skills 提示词
        
        Returns:
            prompt 文本（所有启用 category 下的 skill 内容）
        """
        enabled = self.get_enabled_skills()
        if not enabled:
            return ""

        from backend.services.skill_loader import format_skills_prompt

        lines = [format_skills_prompt(enabled)]

        # 为每个启用的服务型 category 注入状态提示
        for cat_name in _SERVICE_CATEGORIES:
            if self.is_category_enabled(cat_name):
                state = self._service_states.get(cat_name, {})
                if state.get("running"):
                    service_prompt = self._build_service_prompt(cat_name, state)
                    if service_prompt:
                        lines.append(service_prompt)

        return "\n".join(lines)

    def _build_service_prompt(self, category: str, state: Dict[str, Any]) -> str:
        """构建服务型 category 的状态提示词"""
        if category == "vision":
            port = state.get("port", 8889)
            return (
                "\n## 视觉能力\n\n"
                "视觉模型服务已开启，你可以通过调用以下 API 来使用视觉理解能力：\n"
                f"- 端点: http://localhost:{port}/v1/chat/completions\n"
                "- 能力: 图片理解、UI 坐标提取、OCR 识别、界面分析\n"
                "- 调用方式: POST 请求，使用 OpenAI 兼容的 chat/completions 格式\n"
                "- 图片传入: 使用 data:image/jpeg;base64,<base64_data> 格式\n\n"
                "当你需要分析用户提供的图片、截图，或执行 OCR 识别时，可以使用此服务。\n"
                "建议 temperature=0.1 用于图片理解，temperature=0.01 用于坐标提取。\n"
                "\n### 截图规范（强制）\n\n"
                "截图时**必须**使用以下参数，否则图片过大会导致分析失败或超时：\n"
                "- 分辨率: `max_width=1366, max_height=768`\n"
                "- 压缩质量: `quality=80`（最高 80）\n"
                "- 截图工具 `desktop_screenshot` 会自动限制这些值，不需要额外传参\n"
            )

        return ""

    # ===== 服务型 Category 管理 =====

    def start_service(self, category: str) -> Dict[str, Any]:
        """启动服务型 category
        
        Args:
            category: category 名称（如 "vision"）
            
        Returns:
            {"success": bool, "message": str, ...}
        """
        if category not in _SERVICE_CATEGORIES:
            return {"success": False, "message": f"Unknown service category: {category}"}

        if category == "vision":
            from backend.services import vision_service

            port = self._category_config.get(category, {}).get("port", 8889)
            result = vision_service.start_vision_service(port)

            if result["success"]:
                self._service_states[category] = {
                    "running": True,
                    "port": result.get("port", port),
                    "pid": result.get("pid"),
                }
            return result

        return {"success": False, "message": f"No service implementation for: {category}"}

    def stop_service(self, category: str) -> Dict[str, Any]:
        """停止服务型 category"""
        if category not in _SERVICE_CATEGORIES:
            return {"success": False, "message": f"Unknown service category: {category}"}

        if category == "vision":
            from backend.services import vision_service

            result = vision_service.stop_vision_service()
            if result["success"]:
                self._service_states.pop(category, None)
            return result

        return {"success": False, "message": f"No service implementation for: {category}"}

    def get_service_status(self, category: str) -> Dict[str, Any]:
        """获取服务型 category 状态

        Returns:
            {"available": bool, "running": bool, "port": int, "pid": int or None}
        """
        if category == "vision":
            from backend.services import vision_service
            return vision_service.get_vision_status()

        return {"available": False, "running": False, "port": 0, "pid": None}

    # ===== 前端接口（供 ws_manager 使用） =====

    def get_categories_with_status(self) -> List[Dict[str, Any]]:
        """获取 categories 列表，合并配置和运行时状态
        
        供前端 SettingsPanel 使用。
        
        Returns:
            [
                {
                    "name": "vision",
                    "label": "视觉模型",
                    "description": "...",
                    "skill_count": 1,
                    "enabled": True,
                    "is_service": True,
                    "config": {"port": 8889},
                    "service_status": {"available": True, ...},
                },
                ...
            ]
        """
        result = []
        for cat_info in self.get_categories():
            cat_name = cat_info["name"]
            config = self._category_config.get(cat_name, {})
            
            # 合并默认配置
            merged_config = dict(_CATEGORY_DEFAULT_CONFIG.get(cat_name, {}))
            merged_config.update(config)
            
            item = {
                "name": cat_name,
                "label": cat_info["label"],
                "description": cat_info["description"],
                "skill_count": cat_info["skill_count"],
                "enabled": self.is_category_enabled(cat_name),
                "is_service": self.is_service_category(cat_name),
                "config": {k: v for k, v in merged_config.items() if k != "enabled"},
            }
            if item["is_service"]:
                item["service_status"] = self.get_service_status(cat_name)
            result.append(item)
        return result

    # ===== 前端请求处理（供 ws_manager 委托调用）=====

    def handle_toggle(self, cat_name: str, enabled: bool) -> Dict[str, Any]:
        """处理 category 启用/禁用切换，封装完整业务逻辑

        Returns:
            {"success": True, "name": str, "enabled": bool, "service_result": dict|None}
        """
        self.set_category_enabled(cat_name, enabled)

        result: Dict[str, Any] = {
            "name": cat_name,
            "enabled": enabled,
            "success": True,
        }

        if self.is_service_category(cat_name):
            if enabled:
                sr = self.start_service(cat_name)
            else:
                sr = self.stop_service(cat_name)
            result["service_result"] = sr

        return result

    def handle_start_service(self, cat_name: str, config: Dict[str, Any]) -> Dict[str, Any]:
        """处理启动服务请求，封装完整业务逻辑

        Returns:
            {"success": bool, "name": str, "message": str, ...}
        """
        # 更新配置（端口等）
        for key, value in config.items():
            self.set_category_config_value(cat_name, key, value)

        result = self.start_service(cat_name)

        if result.get("success"):
            self.set_category_enabled(cat_name, True)

        return {
            "name": cat_name,
            **result,
        }

    def handle_stop_service(self, cat_name: str) -> Dict[str, Any]:
        """处理停止服务请求，封装完整业务逻辑

        Returns:
            {"success": bool, "name": str, "message": str, ...}
        """
        result = self.stop_service(cat_name)

        if result.get("success"):
            self.set_category_enabled(cat_name, False)

        return {
            "name": cat_name,
            **result,
        }

    # ===== 清理 =====

    def cleanup(self) -> None:
        """清理所有服务（应用退出时调用）"""
        for cat_name in list(self._service_states.keys()):
            logger.info(f"[SkillManager] 清理服务: {cat_name}")
            try:
                self.stop_service(cat_name)
            except Exception as e:
                logger.warning(f"[SkillManager] 清理 {cat_name} 失败: {e}")
        self._service_states.clear()


# ===== 全局实例 =====

_skill_manager: Optional[SkillManager] = None


def init_skill_manager(skills_dir: Path, config_dir: Path) -> SkillManager:
    """初始化全局 SkillManager"""
    global _skill_manager
    _skill_manager = SkillManager(skills_dir, config_dir)
    _skill_manager.initialize()
    return _skill_manager


def get_skill_manager() -> SkillManager:
    """获取全局 SkillManager"""
    if _skill_manager is None:
        raise RuntimeError("SkillManager 未初始化，请先调用 init_skill_manager()")
    return _skill_manager


def get_skill_manager_safe() -> Optional[SkillManager]:
    """安全获取全局 SkillManager（未初始化返回 None）"""
    return _skill_manager