"""SQLite 数据访问层：建表、默认数据、口令与会话辅助。

结构化数据（用户、课程、文档、文本块、知识点、问答记录、错题、学习日志）存于 SQLite；
语义向量存于 numpy 向量库（见 rag/vectorstore.py），二者通过 chunk_id 关联。
"""
from __future__ import annotations

import hashlib
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Iterator, Optional

from .config import DB_PATH

PILOT_COURSE_NAME = "Python基础"


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


# --------------------------------------------------------------------------- 口令
def hash_password(password: str, salt: Optional[str] = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000)
    return dk.hex(), salt


def verify_password(password: str, pw_hash: str, salt: str) -> bool:
    calc, _ = hash_password(password, salt)
    return secrets.compare_digest(calc, pw_hash)


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


# --------------------------------------------------------------------------- 建表
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'student',     -- student | teacher
    display_name TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,
    description TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL,
    filename TEXT NOT NULL,
    stored_path TEXT NOT NULL,
    size INTEGER DEFAULT 0,
    num_chunks INTEGER DEFAULT 0,
    uploaded_by INTEGER,
    created_at TEXT NOT NULL,
    FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL,
    course_id INTEGER NOT NULL,
    section TEXT DEFAULT '正文',
    ord INTEGER DEFAULT 0,
    text TEXT NOT NULL,
    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS knowledge_points (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    keywords TEXT DEFAULT '',
    description TEXT DEFAULT '',
    FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS qa_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    course_id INTEGER NOT NULL,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    mode TEXT DEFAULT 'offline',
    citations_json TEXT DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mistakes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    course_id INTEGER NOT NULL,
    content TEXT NOT NULL,
    my_answer TEXT DEFAULT '',
    correct_answer TEXT DEFAULT '',
    error_type TEXT DEFAULT '',
    knowledge_point_id INTEGER,
    kp_name TEXT DEFAULT '',
    diagnosis_json TEXT DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS study_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    course_id INTEGER NOT NULL,
    activity TEXT NOT NULL,       -- ask | mistake | review
    minutes REAL DEFAULT 0,
    created_at TEXT NOT NULL
);
"""

# 《Python基础》知识点体系（用于错题→知识点映射、薄弱点诊断）
DEFAULT_KNOWLEDGE_POINTS = [
    ("变量与数据类型", "变量 赋值 整数 浮点 int float bool 类型 type 数据类型", "Python 变量定义、基本数据类型及类型转换。"),
    ("运算符与表达式", "运算符 加减乘除 取余 取整 // % 比较 逻辑 and or not 优先级", "算术、比较、逻辑运算符及表达式求值。"),
    ("字符串", "字符串 string str 索引 切片 拼接 格式化 format f-string 方法", "字符串的索引、切片、常用方法与格式化。"),
    ("条件语句", "条件 if elif else 分支 判断 布尔", "if/elif/else 分支结构与条件判断。"),
    ("循环结构", "循环 for while range break continue 遍历 迭代", "for/while 循环、range、break/continue 控制。"),
    ("列表与元组", "列表 list 元组 tuple 索引 切片 append 增删改查 嵌套", "列表与元组的创建、索引切片与常用操作。"),
    ("字典与集合", "字典 dict 键 值 key value 集合 set 去重 映射", "字典键值对操作与集合的特性。"),
    ("函数", "函数 def 参数 返回值 return 默认参数 关键字参数 作用域 局部 全局 lambda", "函数定义、参数传递、返回值与作用域。"),
    ("模块与包", "模块 module 包 package import from 标准库 pip", "模块导入、包结构与标准库使用。"),
    ("文件操作", "文件 open read write with 读写 路径 编码 close", "文件的打开、读写与 with 上下文管理。"),
    ("异常处理", "异常 try except finally raise 错误 报错 捕获", "try/except 异常捕获与处理机制。"),
    ("面向对象", "类 class 对象 实例 self 属性 方法 继承 init 封装 多态", "类与对象、属性方法、继承与封装。"),
]


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)

        # 默认课程
        row = conn.execute("SELECT id FROM courses WHERE name=?", (PILOT_COURSE_NAME,)).fetchone()
        if row is None:
            cur = conn.execute(
                "INSERT INTO courses(name, description, created_at) VALUES(?,?,?)",
                (PILOT_COURSE_NAME, "试点课程：面向高校的 Python 程序设计基础。", now()),
            )
            course_id = cur.lastrowid
        else:
            course_id = row["id"]

        # 默认知识点
        kp_count = conn.execute(
            "SELECT COUNT(*) c FROM knowledge_points WHERE course_id=?", (course_id,)
        ).fetchone()["c"]
        if kp_count == 0:
            conn.executemany(
                "INSERT INTO knowledge_points(course_id, name, keywords, description) VALUES(?,?,?,?)",
                [(course_id, n, k, d) for (n, k, d) in DEFAULT_KNOWLEDGE_POINTS],
            )

        # 默认账户
        defaults = [
            ("student", "123456", "student", "示例学生"),
            ("teacher", "123456", "teacher", "罗鹏老师"),
        ]
        for username, pw, role, display in defaults:
            exists = conn.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone()
            if not exists:
                h, s = hash_password(pw)
                conn.execute(
                    "INSERT INTO users(username, password_hash, salt, role, display_name, created_at) VALUES(?,?,?,?,?,?)",
                    (username, h, s, role, display, now()),
                )


def get_pilot_course_id() -> int:
    with get_conn() as conn:
        row = conn.execute("SELECT id FROM courses WHERE name=?", (PILOT_COURSE_NAME,)).fetchone()
        return int(row["id"]) if row else 1
