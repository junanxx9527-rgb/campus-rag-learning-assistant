"""关键路径与安全失败路径的端到端测试（FastAPI TestClient）。

覆盖：认证、注册降权、水平/垂直越权、会话、限流、上传限额、
RAG 问答+引用、错题诊断、真实学习时长心跳，以及在线大模型路径（mock）。
"""
from __future__ import annotations

import time

from backend.config import settings
from backend.database import get_conn, hash_password
from backend.rag import llm


# ------------------------------------------------------------------ 认证
def test_login_success(client):
    r = client.post("/api/auth/login", json={"username": "student", "password": "123456"})
    assert r.status_code == 200
    assert r.json()["user"]["role"] == "student"


def test_login_wrong_password_401(client):
    r = client.post("/api/auth/login", json={"username": "student", "password": "nope"})
    assert r.status_code == 401


def test_me_requires_auth(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer forged"}).status_code == 401


# ------------------------------------------------------------------ 注册：防提权 + 校验
def test_register_forces_student_role(client):
    r = client.post("/api/auth/register",
                    json={"username": f"u{int(time.time()*1000)}", "password": "abc123", "role": "teacher"})
    assert r.status_code == 200
    assert r.json()["user"]["role"] == "student"          # 自封 teacher 被降级


def test_register_short_password_400(client):
    r = client.post("/api/auth/register", json={"username": "abcd", "password": "123"})
    assert r.status_code == 400


# ------------------------------------------------------------------ 越权（垂直）
def test_student_cannot_upload(client, student_token):
    r = client.post("/api/documents/upload",
                    headers={"Authorization": f"Bearer {student_token}"},
                    files={"file": ("x.txt", b"hi", "text/plain")})
    assert r.status_code == 403


def test_student_cannot_delete(client, student_token):
    r = client.delete("/api/documents/1", headers={"Authorization": f"Bearer {student_token}"})
    assert r.status_code == 403


def test_teacher_can_upload(client, teacher_token):
    r = client.post("/api/documents/upload",
                    headers={"Authorization": f"Bearer {teacher_token}"},
                    files={"file": ("note.txt", b"Python is a language", "text/plain")})
    assert r.status_code == 200
    assert r.json()["num_chunks"] >= 1


# ------------------------------------------------------------------ 上传限额
def test_oversize_upload_413(client, teacher_token):
    big = b"x" * (settings.MAX_UPLOAD_MB * 1024 * 1024 + 1024)
    r = client.post("/api/documents/upload",
                    headers={"Authorization": f"Bearer {teacher_token}"},
                    files={"file": ("big.txt", big, "text/plain")})
    assert r.status_code == 413


def test_bad_extension_400(client, teacher_token):
    r = client.post("/api/documents/upload",
                    headers={"Authorization": f"Bearer {teacher_token}"},
                    files={"file": ("evil.exe", b"MZ", "application/octet-stream")})
    assert r.status_code == 400


# ------------------------------------------------------------------ 限流
def test_login_rate_limit_429(client):
    codes = [client.post("/api/auth/login",
                         json={"username": "student", "password": "bad"}).status_code
             for _ in range(12)]
    assert 429 in codes


# ------------------------------------------------------------------ 口令哈希透明升级
def test_password_rehash_on_login(client):
    # 写入一个迭代数低于当前配置的用户，模拟历史弱哈希
    legacy_iters = settings.PBKDF2_ITERATIONS // 2
    h, s, _ = hash_password("legacy123", iterations=legacy_iters)
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO users(username, password_hash, salt, pw_iterations, role, display_name, created_at)"
            " VALUES(?,?,?,?,?,?,datetime('now'))",
            ("legacy_user", h, s, legacy_iters, "student", "老用户"),
        )
    # 登录应成功，并把迭代数升级到当前配置值
    assert client.post("/api/auth/login",
                       json={"username": "legacy_user", "password": "legacy123"}).status_code == 200
    with get_conn() as conn:
        row = conn.execute("SELECT pw_iterations FROM users WHERE username='legacy_user'").fetchone()
    assert row["pw_iterations"] == settings.PBKDF2_ITERATIONS


# ------------------------------------------------------------------ RAG 问答 + 引用溯源
def test_qa_returns_answer_with_citations(client, student_token, seeded_doc):
    r = client.post("/api/qa/ask",
                    headers={"Authorization": f"Bearer {student_token}"},
                    json={"question": "切片 a[1:3] 包含哪些元素？"})
    assert r.status_code == 200
    body = r.json()
    assert body["answer"]
    assert len(body["citations"]) >= 1
    c = body["citations"][0]
    assert c["source"] and "section" in c and "excerpt" in c     # 溯源字段齐全


def test_qa_empty_question_400(client, student_token):
    r = client.post("/api/qa/ask",
                    headers={"Authorization": f"Bearer {student_token}"},
                    json={"question": "   "})
    assert r.status_code == 400


# ------------------------------------------------------------------ 错题诊断
def test_mistake_diagnosis(client, student_token, seeded_doc):
    r = client.post("/api/mistakes",
                    headers={"Authorization": f"Bearer {student_token}"},
                    json={"content": "概念混淆：我以为 a[1:3] 包含下标 3 的元素"})
    assert r.status_code == 200
    d = r.json()
    assert d["error_type"]
    assert "knowledge_point" in d


def test_mistake_review_loop_closure(client):
    """诊断 → 复习 → 掌握 闭环：标记 mastered 后该错题退出薄弱点与掌握度扣分。"""
    # 新注册用户 → 干净的错题数据，便于断言绝对值
    uname = f"rev{int(time.time() * 1000)}"
    tok = client.post("/api/auth/register", json={"username": uname, "password": "abc123"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}

    mid = client.post("/api/mistakes", headers=h,
                      json={"content": "range(1,5) 我以为包含 5，循环边界算错了"}).json()["id"]

    rep1 = client.get("/api/mistakes/report", headers=h).json()
    assert rep1["total_mistakes"] == 1 and rep1["mastered_count"] == 0
    assert len(rep1["weak_points"]) >= 1
    assert len(client.get("/api/mistakes?status=pending", headers=h).json()) == 1
    assert len(client.get("/api/mistakes?status=mastered", headers=h).json()) == 0

    # 标记已掌握
    assert client.patch(f"/api/mistakes/{mid}/status", headers=h, json={"status": "mastered"}).status_code == 200

    rep2 = client.get("/api/mistakes/report", headers=h).json()
    assert rep2["total_mistakes"] == 0          # 不再算薄弱点
    assert rep2["mastered_count"] == 1
    assert rep2["weak_points"] == []
    assert len(client.get("/api/mistakes?status=pending", headers=h).json()) == 0
    assert len(client.get("/api/mistakes?status=mastered", headers=h).json()) == 1

    # 掌握度：已掌握的错题不再扣分
    km = client.get("/api/analytics/dashboard", headers=h).json()["knowledge_mastery"]
    assert all(row["errors"] == 0 for row in km)

    # 失败路径：非法状态 400，不存在/越权 404
    assert client.patch(f"/api/mistakes/{mid}/status", headers=h, json={"status": "bogus"}).status_code == 400
    assert client.patch("/api/mistakes/999999/status", headers=h, json={"status": "mastered"}).status_code == 404


# ------------------------------------------------------------------ 真实学习时长心跳
def test_study_heartbeat_records_and_caps(client, student_token):
    h = {"Authorization": f"Bearer {student_token}"}
    before = client.get("/api/analytics/dashboard", headers=h).json()["overview"]["study_minutes"]
    # 正常一分钟
    r1 = client.post("/api/analytics/heartbeat", headers=h, json={"seconds": 60})
    assert abs(r1.json()["recorded_minutes"] - 1.0) < 1e-6
    # 超过单次上限的值应被服务层封顶到 STUDY_HEARTBEAT_MAX_MIN 分钟（600s 通过路由校验但超过 2min 上限）
    r2 = client.post("/api/analytics/heartbeat", headers=h, json={"seconds": 600})
    assert r2.json()["recorded_minutes"] == float(settings.STUDY_HEARTBEAT_MAX_MIN)
    # 非法值被拒（负数 / 超大）
    assert client.post("/api/analytics/heartbeat", headers=h, json={"seconds": -5}).status_code == 400
    assert client.post("/api/analytics/heartbeat", headers=h, json={"seconds": 99999}).status_code == 400
    after = client.get("/api/analytics/dashboard", headers=h).json()["overview"]["study_minutes"]
    assert after > before


def test_heartbeat_requires_auth(client):
    assert client.post("/api/analytics/heartbeat", json={"seconds": 60}).status_code == 401


# ------------------------------------------------------------------ 在线大模型路径（mock，无需真实 key）
def test_online_llm_path_with_mock(monkeypatch):
    monkeypatch.setattr(settings, "LLM_BASE_URL", "http://mock.local/v1")
    monkeypatch.setattr(settings, "LLM_API_KEY", "test-key")

    class _Resp:
        def raise_for_status(self): ...
        def json(self):
            return {"choices": [{"message": {"content": "这是在线模型答案"}}]}

    import httpx
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _Resp())

    answer, mode = llm.generate_answer("什么是切片", [{"source": "x", "section": "y", "text": "切片说明"}])
    assert mode == "online"
    assert answer == "这是在线模型答案"


def test_client_ip_ignores_forged_xff_by_default(monkeypatch):
    """默认不信任 X-Forwarded-For，防止伪造该头绕过限流。"""
    from backend import ratelimit

    class _Req:
        def __init__(self, peer, xff):
            self.client = type("C", (), {"host": peer})()
            self.headers = {"x-forwarded-for": xff}

    monkeypatch.setattr(settings, "TRUST_PROXY", False)
    assert ratelimit.client_ip(_Req("1.2.3.4", "9.9.9.9")) == "1.2.3.4"   # XFF 被忽略
    # 显式信任反代时，取链中倒数第 hops 跳（不可被客户端伪造的那一个）
    monkeypatch.setattr(settings, "TRUST_PROXY", True)
    monkeypatch.setattr(settings, "TRUSTED_PROXY_HOPS", 1)
    assert ratelimit.client_ip(_Req("1.2.3.4", "8.8.8.8, 7.7.7.7")) == "7.7.7.7"


def test_online_llm_falls_back_offline_on_error(monkeypatch):
    monkeypatch.setattr(settings, "LLM_BASE_URL", "http://mock.local/v1")
    monkeypatch.setattr(settings, "LLM_API_KEY", "test-key")
    monkeypatch.setattr(settings, "LLM_MAX_RETRIES", 0)

    import httpx
    def _boom(*a, **k):
        raise httpx.ConnectError("refused")
    monkeypatch.setattr(httpx, "post", _boom)

    answer, mode = llm.generate_answer("问题", [{"source": "x", "section": "y", "text": "内容片段。"}])
    assert mode == "offline"           # 在线失败自动降级
    assert answer
