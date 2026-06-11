---
id: data-sql-query
name: "SQL Query"
en_name: "SQL Query"
emoji: 🗄️
description: "SQL 数据库查询：连接管理、ORM/原生 SQL、事务、迁移、查询分析"
category: data
tags: ["data", "sql", "database", "query", "orm"]
---

## 功能概述

高效执行 SQL 数据库查询和操作，支持主流数据库的连接管理、ORM 查询、事务处理和性能分析。

## 支持的操作

| 操作 | 说明 | 依赖库 |
|------|------|--------|
| 连接管理 | 多数据库连接池管理 | SQLAlchemy / psycopg2 |
| 原生 SQL | 执行原始 SQL 查询 | sqlite3 / SQLAlchemy |
| ORM 查询 | 面向对象的数据查询 | SQLAlchemy ORM |
| 事务管理 | 事务提交/回滚/保存点 | SQLAlchemy / 连接驱动 |
| 迁移管理 | 数据库 Schema 版本管理 | alembic |
| 查询分析 | EXPLAIN 执行计划分析 | SQLAlchemy / 原生 EXPLAIN |
| 批量操作 | 批量插入/更新/删除 | SQLAlchemy / executemany |
| 异步查询 | asyncio 数据库操作 | sqlalchemy[asyncio] / asyncpg |
| 导出结果 | 查询结果导出为 CSV/JSON/Excel | pandas / csv |
| Schema 检查 | 表结构、索引、约束检查 | SQLAlchemy inspect |

## 推荐 Python 库

```python
# 1. SQLAlchemy - Python 最强大的 ORM 框架
#    pip install sqlalchemy
from sqlalchemy import create_engine, text, MetaData, Table, inspect
from sqlalchemy.orm import Session, sessionmaker, declarative_base

# 2. 数据库驱动
#    pip install psycopg2-binary   # PostgreSQL
#    pip install pymysql           # MySQL
#    pip install sqlite3            # 内置
#    pip install duckdb            # DuckDB (分析型)

# 3. Alembic - 数据库迁移
#    pip install alembic

# 4. asyncpg - PostgreSQL 异步驱动
#    pip install asyncpg
```

## 使用方式

### 通用数据库连接器

```python
from sqlalchemy import create_engine, text, inspect
from sqlalchemy.orm import Session, sessionmaker
from typing import Any, Dict, List, Optional
from pathlib import Path
import pandas as pd

class DatabaseConnector:
    """通用数据库连接器"""
    
    def __init__(self, connection_string: str, echo: bool = False, pool_size: int = 5):
        """
        Args:
            connection_string: SQLAlchemy 连接字符串
                如: "sqlite:///data.db"
                    "postgresql://user:pass@localhost:5432/db"
                    "mysql+pymysql://user:pass@localhost:3306/db"
            echo: 是否打印 SQL
            pool_size: 连接池大小
        """
        self.engine = create_engine(
            connection_string,
            echo=echo,
            pool_size=pool_size,
            max_overflow=10,
        )
        self.SessionLocal = sessionmaker(bind=self.engine)
    
    def execute_query(self, sql: str, params: Optional[Dict] = None) -> List[Dict]:
        """执行 SQL 查询，返回字典列表"""
        with self.engine.connect() as conn:
            result = conn.execute(text(sql), parameters=params or {})
            columns = result.keys()
            return [dict(zip(columns, row)) for row in result.fetchall()]
    
    def execute_update(self, sql: str, params: Optional[Dict] = None) -> int:
        """执行 INSERT/UPDATE/DELETE，返回影响行数"""
        with self.engine.connect() as conn:
            result = conn.execute(text(sql), parameters=params or {})
            conn.commit()
            return result.rowcount
    
    def query_to_dataframe(self, sql: str, params: Optional[Dict] = None) -> 'pd.DataFrame':
        """查询结果直接转为 pandas DataFrame"""
        return pd.read_sql(text(sql), self.engine, params=params)
    
    def get_tables(self) -> List[str]:
        """获取所有表名"""
        inspector = inspect(self.engine)
        return inspector.get_table_names()
    
    def get_table_schema(self, table_name: str) -> List[Dict]:
        """获取表结构信息"""
        inspector = inspect(self.engine)
        columns = inspector.get_columns(table_name)
        return [
            {
                "name": col["name"],
                "type": str(col["type"]),
                "nullable": col.get("nullable", True),
                "default": col.get("default"),
                "primary_key": col.get("primary_key", False),
            }
            for col in columns
        ]
    
    def begin_transaction(self):
        """开启事务（作为上下文管理器使用）"""
        return self.engine.begin()
    
    def close(self):
        """关闭连接池"""
        self.engine.dispose()

# 使用示例
db = DatabaseConnector("sqlite:///example.db")
users = db.execute_query("SELECT * FROM users WHERE age > :min_age", {"min_age": 18})
df = db.query_to_dataframe("SELECT date, revenue FROM sales")
```

### ORM 模型查询

```python
from sqlalchemy.orm import declarative_base, Session
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey
from datetime import datetime

Base = declarative_base()

# 定义模型
class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    email = Column(String(200), unique=True)
    age = Column(Integer)
    created_at = Column(DateTime, default=datetime.utcnow)

class Order(Base):
    __tablename__ = "orders"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    amount = Column(Float)
    status = Column(String(20), default="pending")


# CRUD 操作
def orm_crud_examples(db: DatabaseConnector):
    """ORM 增删改查示例"""
    session = db.SessionLocal()
    
    try:
        # 增
        new_user = User(name="张三", email="zhang@example.com", age=25)
        session.add(new_user)
        session.commit()
        print(f"新增用户 ID: {new_user.id}")
        
        # 查（条件、排序、限制）
        users = session.query(User).filter(
            User.age >= 18,
            User.name.like("%张%"),
        ).order_by(User.created_at.desc()).limit(10).all()
        
        # 查（聚合）
        from sqlalchemy import func
        avg_age = session.query(func.avg(User.age)).scalar()
        count = session.query(func.count(User.id)).filter(User.age > 18).scalar()
        
        # 查（JOIN）
        results = session.query(User, Order).join(
            Order, User.id == Order.user_id
        ).filter(Order.status == "completed").all()
        
        # 改
        user = session.query(User).filter(User.id == 1).first()
        if user:
            user.name = "李四"
            session.commit()
        
        # 删
        session.query(User).filter(User.age < 18).delete()
        session.commit()
        
    finally:
        session.close()
    
    return {"total_users": count, "avg_age": avg_age}
```

### 批量操作

```python
import pandas as pd
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

def bulk_insert_from_csv(db: DatabaseConnector, csv_path: str, table_name: str):
    """从 CSV 批量导入数据"""
    df = pd.read_csv(csv_path)
    df.to_sql(table_name, db.engine, if_exists="append", index=False, chunksize=1000)
    return f"已导入 {len(df)} 行数据"


def bulk_update(db: DatabaseConnector, table_name: str, updates: List[Dict], key_column: str = "id"):
    """批量更新
    
    Args:
        updates: [{"id": 1, "status": "active"}, ...]
    """
    session = db.SessionLocal()
    try:
        from sqlalchemy import text as sql_text
        table = db.get_table_schema(table_name)
        
        for row in updates:
            set_clause = ", ".join(
                f"{k} = :{k}" for k in row if k != key_column
            )
            sql = f"UPDATE {table_name} SET {set_clause} WHERE {key_column} = :{key_column}"
            session.execute(sql_text(sql), row)
        
        session.commit()
        return f"已更新 {len(updates)} 条记录"
    finally:
        session.close()
```

### 异步查询

```python
# 需要安装: pip install sqlalchemy[asyncio] asyncpg
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.ext.asyncio import async_sessionmaker
import asyncio

class AsyncDatabaseConnector:
    """异步数据库连接器"""
    
    def __init__(self, connection_string: str):
        # 注意：异步连接字符串前缀不同
        # "postgresql+asyncpg://user:pass@localhost/db"
        # "sqlite+aiosqlite:///data.db"
        self.engine = create_async_engine(connection_string, echo=False)
        self.SessionLocal = async_sessionmaker(self.engine, class_=AsyncSession)
    
    async def execute_query(self, sql: str, params: Optional[Dict] = None) -> List[Dict]:
        async with self.SessionLocal() as session:
            result = await session.execute(text(sql), params)
            columns = result.keys()
            return [dict(zip(columns, row)) for row in result.fetchall()]
    
    async def close(self):
        await self.engine.dispose()


# 使用示例
async def async_example():
    db = AsyncDatabaseConnector("sqlite+aiosqlite:///async.db")
    results = await db.execute_query("SELECT * FROM users")
    await db.close()
    return results
```

### 查询分析（EXPLAIN）

```python
def analyze_query(db: DatabaseConnector, sql: str) -> Dict:
    """分析 SQL 查询执行计划"""
    with db.engine.connect() as conn:
        # 根据不同数据库使用不同的 EXPLAIN 语法
        dialect = db.engine.dialect.name
        
        if dialect == "sqlite":
            explain_sql = f"EXPLAIN QUERY PLAN {sql}"
        elif dialect == "postgresql":
            explain_sql = f"EXPLAIN ANALYZE {sql}"
        else:
            explain_sql = f"EXPLAIN {sql}"
        
        result = conn.execute(text(explain_sql))
        plan = [row[0] for row in result.fetchall()]
    
    return {
        "database": dialect,
        "query": sql,
        "execution_plan": plan,
        "suggestions": _get_query_suggestions(plan),
    }

def _get_query_suggestions(plan: List[str]) -> List[str]:
    """基于执行计划给出优化建议"""
    suggestions = []
    plan_text = "\n".join(plan).lower()
    
    if "fullscan" in plan_text or "full scan" in plan_text:
        suggestions.append("⚠️ 检测到全表扫描，考虑添加索引")
    if "temp" in plan_text and "sort" in plan_text:
        suggestions.append("⚠️ 使用了临时排序，考虑对排序列加索引")
    if "nested loop" in plan_text and "seq" in plan_text:
        suggestions.append("⚠️ 嵌套循环涉及顺序扫描，考虑添加 JOIN 列索引")
    
    return suggestions
```

## 示例场景

### 场景 1：数据仓库 ETL

```python
# 从 SQLite 读取 → 转换 → 写入 PostgreSQL
source_db = DatabaseConnector("sqlite:///source.db")
target_db = DatabaseConnector("postgresql://user:pass@localhost:5432/warehouse")

# 提取
df = source_db.query_to_dataframe("""
    SELECT o.id, o.amount, o.created_at, u.name as user_name
    FROM orders o JOIN users u ON o.user_id = u.id
    WHERE o.created_at >= '2024-01-01'
""")

# 转换
df["year"] = pd.to_datetime(df["created_at"]).dt.year
df["month"] = pd.to_datetime(df["created_at"]).dt.month

# 加载
df.to_sql("orders_processed", target_db.engine, if_exists="append", index=False)
```

### 场景 2：分页查询

```python
def paginated_query(db: DatabaseConnector, table: str, page: int = 1, page_size: int = 20):
    """通用分页查询"""
    offset = (page - 1) * page_size
    
    # 获取总数
    count_sql = f"SELECT COUNT(*) as total FROM {table}"
    total = db.execute_query(count_sql)[0]["total"]
    
    # 获取数据
    data_sql = f"SELECT * FROM {table} LIMIT :limit OFFSET :offset"
    data = db.execute_query(data_sql, {"limit": page_size, "offset": offset})
    
    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": (total + page_size - 1) // page_size,
        "data": data,
    }
```

### 场景 3：数据库健康检查

```python
def health_check(db: DatabaseConnector) -> Dict:
    """数据库健康检查"""
    status = {"connected": False, "tables": 0, "size": 0, "issues": []}
    
    try:
        # 连接测试
        db.execute_query("SELECT 1")
        status["connected"] = True
        
        # 表数量
        tables = db.get_tables()
        status["tables"] = len(tables)
        
        # 检查各表行数
        for table in tables:
            try:
                count = db.execute_query(f"SELECT COUNT(*) as c FROM {table}")[0]["c"]
                status[f"{table}_rows"] = count
            except Exception:
                status["issues"].append(f"无法读取表 {table}")
        
        # 检查慢查询（PostgreSQL）
        if "postgresql" in str(db.engine.url):
            slow = db.execute_query("""
                SELECT query, calls, total_time
                FROM pg_stat_statements
                WHERE total_time > 1000
                ORDER BY total_time DESC LIMIT 5
            """)
            if slow:
                status["slow_queries"] = slow
        
    except Exception as e:
        status["issues"].append(f"连接失败: {str(e)}")
    
    return status
```

## 常见问题

| 问题 | 解决方案 |
|------|---------|
| 连接泄漏 | 使用上下文管理器管理 Session，确保关闭 |
| N+1 查询 | 使用 `joinedload()` / `selectinload()` 预加载关联 |
| SQL 注入 | 始终使用参数化查询，不要拼接字符串 |
| 长事务阻塞 | 保持事务简短，不用事务执行只读查询 |
| 大结果集内存溢出 | 使用 `yield_per()` 分块读取或流式游标 |
| 连接字符串安全 | 敏感信息使用环境变量，不要硬编码 |