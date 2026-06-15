"""载入示例课程资料并构建知识库（幂等）。

可单独运行：
    python -m scripts.seed
也会被 run.py 在首次启动时自动调用。
"""
from __future__ import annotations

from backend.config import SAMPLE_DIR
from backend.database import get_conn, get_pilot_course_id, init_db, now
from backend.services import ingest, mistakes

# 第二门演示课程：用于展示「多课程切换」。暂无资料，知识库为空时前端有对应空状态。
SECOND_COURSE = {
    "name": "数据结构与算法",
    "description": "演示课程：线性表、树、图与常见算法，用于展示多课程切换。",
    "knowledge_points": [
        ("数组与链表", "数组,链表,顺序表,指针,随机访问", "线性表的两种基本存储结构及其取舍。"),
        ("栈与队列", "栈,队列,先进先出,后进先出,FIFO,LIFO", "受限线性表及其典型应用场景。"),
        ("二叉树", "二叉树,遍历,前序,中序,后序,完全二叉树", "树结构的基本概念与遍历方式。"),
        ("排序算法", "排序,冒泡,快速排序,归并,时间复杂度", "常见排序算法的思想与复杂度对比。"),
        ("查找与哈希", "查找,二分,哈希表,散列,冲突", "高效查找的基本方法与哈希思想。"),
    ],
}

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


def seed_second_course() -> bool:
    """创建第二门演示课程及其知识点（幂等）。返回是否新建。"""
    with get_conn() as conn:
        existing = conn.execute(
            "SELECT id FROM courses WHERE name=?", (SECOND_COURSE["name"],)
        ).fetchone()
        if existing:
            return False
        cur = conn.execute(
            "INSERT INTO courses(name, description, created_at) VALUES(?,?,?)",
            (SECOND_COURSE["name"], SECOND_COURSE["description"], now()),
        )
        cid = cur.lastrowid
        conn.executemany(
            "INSERT INTO knowledge_points(course_id, name, keywords, description) VALUES(?,?,?,?)",
            [(cid, n, k, d) for (n, k, d) in SECOND_COURSE["knowledge_points"]],
        )
    return True


def seed_sample() -> None:
    init_db()
    course_id = get_pilot_course_id()
    print("[seed] 检查示例课程资料 …")
    n_docs = seed_documents(course_id)
    n_mis = seed_demo_mistakes(course_id)
    new_course = seed_second_course()
    if n_docs == 0 and n_mis == 0 and not new_course:
        print("[seed] 示例数据已存在，跳过。")
    else:
        extra = "，新增演示课程《数据结构与算法》" if new_course else ""
        print(f"[seed] 完成：新增 {n_docs} 份资料、{n_mis} 条示例错题{extra}。")


if __name__ == "__main__":
    seed_sample()
