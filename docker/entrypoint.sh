#!/bin/sh
# 启动入口：首次运行时把镜像内置的示例资料播种到 data 卷，再启动应用。
# （数据库迁移与默认账户由应用启动时的 init_db 负责，幂等。）
set -e

DATA_DIR="${CAMPUS_DATA_DIR:-/app/data}"
SAMPLE_DST="$DATA_DIR/sample"

if [ ! -e "$SAMPLE_DST/.seeded" ]; then
  mkdir -p "$SAMPLE_DST"
  cp -rn /app/seed/sample/. "$SAMPLE_DST"/ 2>/dev/null || true
  touch "$SAMPLE_DST/.seeded"
fi

exec python run.py
