"""一键启动脚本。

用法：
    python run.py            # 初始化数据库 + 载入示例资料（首次）+ 启动服务
    python run.py --no-seed  # 不载入示例资料

启动后浏览器访问 http://127.0.0.1:8000
默认账户：student / 123456 （学生），teacher / 123456 （教师）
"""
from __future__ import annotations

import sys

import uvicorn

from backend.config import settings
from backend.database import init_db


def main() -> None:
    init_db()

    if "--no-seed" not in sys.argv:
        try:
            from scripts.seed import seed_sample

            seed_sample()
        except Exception as exc:
            print(f"[run] 载入示例资料时出现问题（不影响启动）：{exc}")

    uvicorn.run("backend.main:app", host=settings.HOST, port=settings.PORT, reload=False)


if __name__ == "__main__":
    main()
