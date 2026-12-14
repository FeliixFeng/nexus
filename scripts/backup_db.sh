#!/bin/sh
# Nexus 生产库每日备份：SQLite online backup + 保留最近 14 份
# 部署位置：ali1:/data/app/nexus/scripts/backup_db.sh（由 root cron 调用）
set -eu

APP="/data/app/nexus"
SRC="$APP/data/db.sqlite3"
BK="$APP/backups"
KEEP=14

mkdir -p "$BK"
TS=$(date +%Y%m%d-%H%M)
OUT="$BK/db-$TS.sqlite3"

python3 - "$SRC" "$OUT" <<'PY'
import sqlite3, sys
src = sqlite3.connect(sys.argv[1], timeout=10)
dst = sqlite3.connect(sys.argv[2])
with dst:
    src.backup(dst)
dst.close()
src.close()
PY

# 只保留最近 KEEP 份
ls -1t "$BK"/db-*.sqlite3 2>/dev/null | tail -n +$((KEEP + 1)) | xargs -r rm -f

echo "[$(date '+%F %T')] backup -> $OUT ($(du -h "$OUT" | cut -f1))"
