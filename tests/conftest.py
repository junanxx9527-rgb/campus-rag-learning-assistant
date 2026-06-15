"""pytest 夹具：隔离的数据目录 + TestClient + 常用令牌。

关键：在导入 backend 之前设置环境变量，使配置（数据目录/迭代数/上传上限）
指向一次性的临时空间，测试之间互不污染，也不会动到真实 data/ 目录。
"""
from __future__ import annotations

import os
import tempfile

# 必须在 import backend.* 之前设置 —— 配置在导入时即读取这些环境变量
os.environ["CAMPUS_DATA_DIR"] = tempfile.mkdtemp(prefix="campus_test_")
os.environ["PBKDF2_ITERATIONS"] = "10000"     # 测试用低迭代数，避免拖慢
os.environ["MAX_UPLOAD_MB"] = "1"             # 便于测试上传超限（无需造大文件）
os.environ["STUDY_HEARTBEAT_MAX_MIN"] = "2"

import pytest
from fastapi.testclient import TestClient

from backend import ratelimit
from backend.main import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:        # with 触发 lifespan → init_db
        yield c


@pytest.fixture(autouse=True)
def _reset_rate_limit():
    """每个用例前清空限流计数，避免跨用例的登录次数相互影响。"""
    ratelimit._buckets.clear()
    yield


def _token(client, username, password):
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture
def teacher_token(client):
    return _token(client, "teacher", "123456")


@pytest.fixture
def student_token(client):
    return _token(client, "student", "123456")


@pytest.fixture(scope="session")
def seeded_doc(client):
    """会话级：以教师身份上传一份可检索的课程资料，供问答/错题用例使用。"""
    tok = _token(client, "teacher", "123456")
    content = (
        "# 第3章 列表与切片\n"
        "列表切片 a[1:3] 含头不含尾，返回下标 1 和 2 的元素，不包含下标 3。\n"
        "range(1,5) 生成 1,2,3,4，同样不包含结束值 5。\n"
    )
    r = client.post(
        "/api/documents/upload",
        headers={"Authorization": f"Bearer {tok}"},
        files={"file": ("qiepian.md", content.encode("utf-8"), "text/markdown")},
    )
    assert r.status_code == 200, r.text
    return r.json()
