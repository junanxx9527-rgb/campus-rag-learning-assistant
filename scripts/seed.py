"""载入示例课程资料并构建知识库（幂等）。

可单独运行：
    python -m scripts.seed
也会被 run.py 在首次启动时自动调用。
"""
from __future__ import annotations

from backend.config import SAMPLE_DIR
from backend.database import get_conn, get_pilot_course_id, init_db
from backend.services import ingest, mistakes

# 示例错题（演示数据，绑定到 student 账户，用于展示薄弱点诊断与学习看板）
DEMO_MISTAKES = [
    ("range(1, 5) 会输出 1 到 5 共五个数吗？我以为包含 5。", "包含 5", "range 左闭右开，不含 5，输出 1、2、3、4"),
    ("写 while 循环时程序卡死不动，i 一直等于 0。", "忘了写 i += 1", "循环体内要更新循环变量，否则死循环"),
    ("b = a 之后修改 b，结果 a 也变了，不理解为什么。", "以为是复制了一份", "列表是可变对象，赋值是引用，应使用 a.copy()"),
    ("函数里算出了结果但调用后得到 None。", "函数里用了 print 没有 return", "print 只是输出，必须用 return 返回值"),
    ("0.1 + 0.2 居然不等于 0.3，是不是 Python 的 bug？", "以为相等", "浮点数精度问题，比较应使用误差范围"),
    ("int('3.14') 报错了，我以为能直接转成整数。", "直接 int 字符串小数", "应先 float() 再 int()，概念上要区分类型转换规则"),
]


def _already_seeded_files(course_id: int) -> set[str]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT filename FROM documents WHERE course_id=?", (course_id,)
        ).fetchall()
    return {r["filename"] for r in rows}


def seed_documents(course_id: int) -> int:
    existing = _already_seeded_files(course_id)
    added = 0
    for path in sorted(SAMPLE_DIR.glob("*")):
        if not path.is_file() or path.suffix.lower() not in (".md", ".txt", ".markdown"):
            continue
        if path.name in existing:
            continue
        text = path.read_text(encoding="utf-8")
        result = ingest.ingest_text(course_id, path.name, text)
        print(f"  + 已入库：{path.name}  ({result['num_chunks']} 个文本块)")
        added += 1
    return added


def seed_demo_mistakes(course_id: int) -> int:
    with get_conn() as conn:
        student = conn.execute("SELECT id FROM users WHERE username='student'").fetchone()
        if not student:
            return 0
        uid = student["id"]
        has = conn.execute(
            "SELECT COUNT(*) c FROM mistakes WHERE user_id=? AND course_id=?", (uid, course_id)
        ).fetchone()["c"]
    if has:
        return 0
    for content, mine, correct in DEMO_MISTAKES:
        mistakes.add_mistake(uid, course_id, content, mine, correct)
    return len(DEMO_MISTAKES)


def seed_sample() -> None:
    init_db()
    course_id = get_pilot_course_id()
    print("[seed] 检查示例课程资料 …")
    n_docs = seed_documents(course_id)
    n_mis = seed_demo_mistakes(course_id)
    if n_docs == 0 and n_mis == 0:
        print("[seed] 示例数据已存在，跳过。")
    else:
        print(f"[seed] 完成：新增 {n_docs} 份资料、{n_mis} 条示例错题。")


if __name__ == "__main__":
    seed_sample()
