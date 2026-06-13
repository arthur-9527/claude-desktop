"""
数据库连接管理与 Schema 迁移

使用 SQLite 3 + WAL 模式，提供：
- 连接池管理（单连接 + 线程安全锁）
- Schema 版本追踪与自动迁移
- FTS5 全文索引支持
"""

import sqlite3
import sys
import time
import threading
from pathlib import Path
from typing import Optional, List
from loguru import logger

# ===== 数据库路径 =====

def get_data_dir() -> Path:
    """获取数据目录路径（兼容开发环境和 PyInstaller 打包环境）

    开发环境: backend/.claude/data/
    PyInstaller --onedir 打包后: resources/.claude/data/
    运行时数据统一放在 .claude/ 下，与源码分离。
    """
    if getattr(sys, 'frozen', False):
        # PyInstaller 打包后: sys.executable 在 ai-backend/ 或 resources/ 下
        exe_dir = Path(sys.executable).parent
        # --onedir 模式: exe_dir = resources/ai-backend/
        # --onefile 旧模式: exe_dir = resources/
        if exe_dir.name in ('ai-backend', 'resources'):
            base_dir = exe_dir.parent if exe_dir.name == 'ai-backend' else exe_dir
        else:
            base_dir = exe_dir
        return base_dir / '.claude' / 'data'
    else:
        # 开发环境: backend/.claude/data/
        return Path(__file__).parent.parent / '.claude' / 'data'


DB_DIR = get_data_dir()
DB_PATH = DB_DIR / "sessions.db"

# ===== Schema 版本 =====

CURRENT_SCHEMA_VERSION = 4

# ===== 迁移定义 =====

MIGRATIONS: List[tuple[int, List[str]]] = [
    # 版本 1: 初始表结构
    (1, [
        # 元表：追踪 schema 版本
        """
        CREATE TABLE IF NOT EXISTS schema_version (
            version     INTEGER PRIMARY KEY,
            applied_at  REAL NOT NULL,
            description TEXT
        )
        """,

        # 会话表
        """
        CREATE TABLE IF NOT EXISTS sessions (
            session_id      TEXT PRIMARY KEY,
            custom_title    TEXT,
            summary         TEXT,
            first_prompt    TEXT,
            git_branch      TEXT,
            cwd             TEXT,
            tag             TEXT,
            created_at      REAL NOT NULL,
            last_modified   REAL NOT NULL,
            message_count   INTEGER DEFAULT 0,
            total_turns     INTEGER DEFAULT 0,
            total_cost_usd  REAL DEFAULT 0.0,
            metadata        TEXT DEFAULT '{}',
            is_active       INTEGER DEFAULT 1
        )
        """,

        # 消息表
        """
        CREATE TABLE IF NOT EXISTS messages (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id      TEXT NOT NULL,
            uuid            TEXT,
            type            TEXT NOT NULL,
            role            TEXT NOT NULL,
            content         TEXT NOT NULL,
            raw_message     TEXT,
            turn_index      INTEGER DEFAULT 0,
            token_count     INTEGER,
            created_at      REAL NOT NULL,
            FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
        )
        """,

        # 索引
        """
        CREATE INDEX IF NOT EXISTS idx_messages_session
            ON messages(session_id, created_at)
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_messages_type
            ON messages(session_id, type)
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_sessions_last_modified
            ON sessions(last_modified DESC)
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_sessions_active
            ON sessions(is_active, last_modified DESC)
        """,
    ]),
    # 版本 2: 跨 session 上下文记忆表
    (2, [
        """
        CREATE TABLE IF NOT EXISTS context_memory (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id      TEXT NOT NULL UNIQUE,
            summary         TEXT NOT NULL,
            keywords        TEXT DEFAULT '[]',
            message_count   INTEGER DEFAULT 0,
            tool_names      TEXT DEFAULT '[]',
            created_at      REAL NOT NULL
        )
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_memory_keywords
            ON context_memory(keywords)
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_memory_created
            ON context_memory(created_at DESC)
        """,
    ]),
    # 版本 3: 图片持久化存储表（无 FK，由应用层管理清理）
    (3, [
        """
        CREATE TABLE IF NOT EXISTS images (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            image_id        TEXT NOT NULL UNIQUE,
            session_id      TEXT NOT NULL,
            base64_data     TEXT NOT NULL,
            thumbnail       TEXT NOT NULL,
            width           INTEGER DEFAULT 0,
            height          INTEGER DEFAULT 0,
            format          TEXT DEFAULT 'jpeg',
            created_at      REAL NOT NULL
        )
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_images_session
            ON images(session_id, created_at)
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_images_image_id
            ON images(image_id)
        """,
    ]),
    # 版本 4: sessions 表增加内容摘要字段 + 优化 context_memory 索引
    (4, [
        """
        ALTER TABLE sessions ADD COLUMN content_summary TEXT DEFAULT '{}'
        """,
        """
        ALTER TABLE sessions ADD COLUMN extracted_count INTEGER DEFAULT 0
        """,
        # 为 content_summary 添加索引（加速 JSON 搜索）
        """
        CREATE INDEX IF NOT EXISTS idx_sessions_extracted
            ON sessions(extracted_count, message_count)
        """,
    ]),
]

# ===== 连接管理 =====

class Database:
    """SQLite 数据库连接管理器（线程安全单连接 + WAL 模式）"""

    _instance: Optional["Database"] = None
    _lock = threading.Lock()

    def __init__(self, db_path: Optional[str] = None):
        self._db_path = str(db_path or DB_PATH)
        self._conn: Optional[sqlite3.Connection] = None
        self._conn_lock = threading.Lock()

    @classmethod
    def get_instance(cls) -> "Database":
        """获取全局单例"""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    @property
    def conn(self) -> sqlite3.Connection:
        """获取数据库连接（懒初始化）"""
        if self._conn is None:
            with self._conn_lock:
                if self._conn is None:
                    self._ensure_db_dir()
                    self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
                    self._conn.row_factory = sqlite3.Row
                    self._conn.execute("PRAGMA journal_mode=WAL")
                    self._conn.execute("PRAGMA foreign_keys=ON")
                    logger.info(f"[DB] 已连接: {self._db_path}")
        return self._conn

    def close(self) -> None:
        """关闭连接"""
        if self._conn:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None

    @staticmethod
    def _ensure_db_dir() -> None:
        """确保数据目录存在"""
        DB_DIR.mkdir(parents=True, exist_ok=True)

    # ===== Schema 迁移 =====

    def get_schema_version(self) -> int:
        """获取当前数据库 schema 版本"""
        try:
            self.conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_version ("
                "version INTEGER PRIMARY KEY, applied_at REAL NOT NULL, description TEXT)"
            )
            row = self.conn.execute(
                "SELECT MAX(version) as v FROM schema_version"
            ).fetchone()
            return row["v"] if row and row["v"] else 0
        except Exception:
            return 0

    def migrate(self, target_version: Optional[int] = None) -> int:
        """执行数据库迁移到目标版本

        Args:
            target_version: 目标版本号（None = 最新）

        Returns:
            最终版本号
        """
        if target_version is None:
            target_version = CURRENT_SCHEMA_VERSION

        current = self.get_schema_version()
        logger.info(f"[DB] 当前 schema 版本: v{current}, 目标: v{target_version}")

        applied_count = 0
        for version, statements in MIGRATIONS:
            if version <= current:
                continue
            if version > target_version:
                break

            logger.info(f"[DB] 执行迁移 v{current} → v{version}...")
            for sql in statements:
                try:
                    self.conn.execute(sql)
                except sqlite3.OperationalError as e:
                    # 忽略已存在的表/索引
                    if "already exists" in str(e).lower():
                        continue
                    raise

            self.conn.execute(
                "INSERT OR REPLACE INTO schema_version VALUES (?, ?, ?)",
                (version, time.time(), f"Migration to v{version}"),
            )
            self.conn.commit()
            current = version
            applied_count += 1

        if applied_count:
            logger.info(f"[DB] 迁移完成: 应用了 {applied_count} 个迁移 → v{current}")
        else:
            logger.info(f"[DB] 已是最新版本 v{current}")

        return current

    def reset_db(self) -> None:
        """重置数据库（仅用于开发和恢复场景）"""
        logger.warning("[DB] 重置数据库...")
        tables = [
            "blocks_fts", "messages_fts",
            "compressed_blocks", "images", "messages", "sessions",
            "schema_version",
        ]
        for table in tables:
            try:
                self.conn.execute(f"DROP TABLE IF EXISTS {table}")
            except sqlite3.OperationalError:
                pass
        self.conn.commit()
        logger.info("[DB] 数据库已重置")


# ===== 便捷函数 =====

def get_db() -> Database:
    """获取数据库实例"""
    return Database.get_instance()


def init_db() -> Database:
    """初始化数据库（确保目录 + 执行迁移）"""
    db = get_db()
    # 触发连接（自动创建目录）
    _ = db.conn
    db.migrate()
    return db


def close_db() -> None:
    """关闭数据库连接"""
    Database.get_instance().close()