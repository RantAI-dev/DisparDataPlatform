"""Terapkan satu berkas SQL lakehouse ke ClickHouse (pelengkap scripts/apply-sql.sh
untuk server tanpa akses docker exec). Kredensial dari env CH_URL/CH_USER/CH_PASSWORD.

    uv run --with clickhouse-connect python lakehouse/scripts/terapkan-sql.py \
        lakehouse/clickhouse/sql/25-dim-fase1.sql
"""

from __future__ import annotations

import os
import sys
from urllib.parse import urlparse

import clickhouse_connect


def _split_statements(sql: str) -> list[str]:
    """Pisah per ';' di akhir baris, abaikan komentar '--' (sama dengan refresh.py)."""
    out, buf = [], []
    for line in sql.splitlines():
        s = line.strip()
        if s.startswith("--") or not s:
            continue
        buf.append(line)
        if s.endswith(";"):
            out.append("\n".join(buf).rstrip(";\n "))
            buf = []
    if buf:
        out.append("\n".join(buf).rstrip(";\n "))
    return out


def main(path: str) -> int:
    url = urlparse(os.environ.get("CH_URL", "http://lake-clickhouse:8123"))
    ch = clickhouse_connect.get_client(
        host=url.hostname or "lake-clickhouse",
        port=url.port or 8123,
        username=os.environ.get("CH_USER", "dispar"),
        password=os.environ.get("CH_PASSWORD", ""),
    )
    with open(path, encoding="utf-8") as f:
        perintah = _split_statements(f.read())
    for i, stmt in enumerate(perintah, 1):
        kepala = stmt.splitlines()[0][:90]
        ch.command(stmt)
        print(f"[{i}/{len(perintah)}] ok: {kepala}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
