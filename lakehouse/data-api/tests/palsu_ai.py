"""ClickHouse palsu untuk fitur AI: lakehouse kecil dari `tests/fixtures/ai/lake.json`.

Logikanya sama dengan server palsu di `tests/fixtures/ai/golden_v2.ts`, supaya peta data Python
dan v2 dibangun dari jawaban yang sama. Query bebas buatan LLM (`SELECT * FROM (…) LIMIT n`) dijawab
oleh `jawab_sql`, yang diatur tiap tes.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from data_api.features.ai import llm as llm_mod
from data_api.features.ai import mandiri, router
from data_api.shared.errors import Upstream

LAKE = json.loads((Path(__file__).resolve().parent / "fixtures" / "ai" / "lake.json").read_text())
GALAT_RUSAK = "Code: 60. DB::Exception: Table silver.rusak does not exist. (UNKNOWN_TABLE)"


def teks_ch(v: Any) -> str:
    """`toString()` ClickHouse untuk nilai fixture (angka bulat tanpa `.0`)."""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def baris(t: dict[str, Any]) -> list[dict[str, Any]]:
    return t.get("baris", []) * t.get("ulang", 1)


class ChPalsuAi:
    def __init__(self, lake: dict[str, Any] = LAKE) -> None:
        self.lake = lake
        self.log: list[str] = []
        self.jawab_sql: Callable[[str], list[dict[str, Any]]] = lambda sql: []
        self.database = [
            "INFORMATION_SCHEMA",
            "bronze_x",
            "default",
            "information_schema",
            "lake",
            "serving",
            "silver",
            "system",
        ]
        self.database_gagal = False

    def tutup(self) -> None:
        pass

    def query(self, sql: str, params: dict[str, Any] | None = None, rid: str | None = None) -> list[dict[str, Any]]:
        self.log.append(sql)
        s = " ".join(sql.split())
        if s.startswith("SELECT * FROM ( "):
            return self.jawab_sql(sql)
        if s == "SHOW DATABASES":
            if self.database_gagal:
                raise Upstream("Lakehouse tidak dapat dibaca", "Code: 497. DB::Exception: not enough privileges")
            return [{"name": n} for n in self.database]
        tabel = self.lake["tabel"]
        if m := re.fullmatch(r"SHOW TABLES FROM (silver|serving)", s):
            return [{"name": n} for n in tabel[m[1]]]
        if m := re.search(r"FROM lake\.`(\w+)\.dataset_catalog`$", s):
            isi = self.lake["katalog"][m[1]]
            if isi is None:
                raise Upstream("Lakehouse tidak dapat dibaca", "Code: 60. DB::Exception: katalog tidak ada")
            kunci = ("table_name", "title", "description", "tier")
            return [{c: r.get(c) or "" for c in kunci} for r in isi]
        if m := re.fullmatch(r"DESCRIBE TABLE (silver|serving)\.`([^`]+)`", s):
            t = tabel[m[1]][m[2]]
            if t.get("rusak"):
                raise Upstream("Lakehouse tidak dapat dibaca", GALAT_RUSAK)
            return [{"name": c, "type": tp, "default_type": "", "comment": ""} for c, tp in t["kolom"]]
        if (m := re.search(r"FROM (silver|serving)\.`([^`]+)`$", s)) and s.startswith("SELECT count() AS __n"):
            return [self._statistik(s, baris(tabel[m[1]][m[2]]))]
        raise AssertionError(f"SQL tak dikenal ChPalsuAi: {s[:200]}")

    @staticmethod
    def _statistik(s: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
        def nilai(c: str) -> list[Any]:
            return [r[c] for r in rows if r.get(c) is not None]

        out: dict[str, Any] = {"__n": str(len(rows))}
        for fn, c, alias in re.findall(r"toString\((min|max)\(`([^`]+)`\)\) AS (\w+)", s):
            v = nilai(c)
            out[alias] = teks_ch(min(v) if fn == "min" else max(v)) if v else None
        for c, alias in re.findall(r"uniq\(`([^`]+)`\) AS (\w+)", s):
            out[alias] = str(len(set(nilai(c))))
        for n, c, alias in re.findall(r"groupUniqArray\((\d+)\)\(`([^`]+)`\)\)\) AS (\w+)", s):
            out[alias] = [x[:48] for x in sorted({teks_ch(x) for x in nilai(c)})[: int(n)]]
        return out


# ---------- LLM palsu di lapis HTTP (dipakai tes router/kontrak/mandiri) ----------

IP_PUBLIK = "93.184.215.14"


def balasan_llm(content: str = "", *tool_calls: tuple[str, dict]) -> dict[str, Any]:
    """Badan respons `/chat/completions` OpenAI-compatible."""
    calls = [
        {"id": f"c{i}", "type": "function", "function": {"name": nama, "arguments": json.dumps(args)}}
        for i, (nama, args) in enumerate(tool_calls, 1)
    ]
    return {"choices": [{"message": {"content": content, "tool_calls": calls}}]}


class LlmHttpPalsu:
    """Handler `httpx.MockTransport`: menjawab berurutan (respons terakhir diulang) dan mencatat request."""

    def __init__(self, *jawaban: Any, jeda: float = 0.0) -> None:
        self.jawaban = list(jawaban) or [balasan_llm("Jawaban palsu")]
        self.request: list[Any] = []
        self.jeda = jeda

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.request.append(req)
        if self.jeda:
            time.sleep(self.jeda)
        j = self.jawaban.pop(0) if len(self.jawaban) > 1 else self.jawaban[0]
        return j if isinstance(j, httpx.Response) else httpx.Response(200, json=j)

    def isi(self, i: int = -1) -> dict[str, Any]:
        return json.loads(self.request[i].content)


def pasang_llm(monkeypatch, llm: LlmHttpPalsu, resolver=None) -> None:
    """Ganti jaringan LLM kedua mode dengan `llm`, dan DNS mode mandiri dengan `resolver` (bawaan: IP publik)."""
    monkeypatch.setattr(
        router, "KlienLlm", lambda konf, transport=None: llm_mod.KlienLlm(konf, transport or httpx.MockTransport(llm))
    )
    monkeypatch.setattr(mandiri, "buat_transport_dasar", lambda: httpx.MockTransport(llm))
    monkeypatch.setattr(mandiri, "resolve_dns", resolver or (lambda host, port: [IP_PUBLIK]))
    monkeypatch.setattr(llm_mod, "JEDA_ULANG", (0.0, 0.0))


def ndjson(teks: str) -> list[dict[str, Any]]:
    return [json.loads(b) for b in teks.splitlines() if b]
