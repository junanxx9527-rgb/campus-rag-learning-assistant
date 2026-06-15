# 多阶段构建：builder 阶段带编译器以应对 3.14 上可能需要源码编译的依赖；
# 运行阶段保持 slim、非 root。
FROM python:3.14-slim AS builder
RUN apt-get update \
 && apt-get install -y --no-install-recommends gcc \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.14-slim
LABEL org.opencontainers.image.title="校园智能学习辅助平台" \
      org.opencontainers.image.description="基于大模型与RAG技术的校园智能学习辅助平台"

ENV PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOST=0.0.0.0 \
    PORT=8000 \
    CAMPUS_DATA_DIR=/app/data

WORKDIR /app
COPY --from=builder /install /usr/local

# 源码与运行所需资产
COPY backend ./backend
COPY frontend ./frontend
COPY scripts ./scripts
COPY migrations ./migrations
COPY alembic.ini run.py ./
# 示例资料另存一份；data 卷挂载会遮盖 /app/data，故由 entrypoint 按需播种到卷
COPY data/sample /app/seed/sample
COPY docker/entrypoint.sh /app/entrypoint.sh

RUN chmod +x /app/entrypoint.sh \
 && adduser --disabled-password --gecos "" appuser \
 && mkdir -p /app/data \
 && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3).status==200 else 1)"

ENTRYPOINT ["/app/entrypoint.sh"]
