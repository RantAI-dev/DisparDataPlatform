"""Agen data Jakpar AI, port `platform-v2/lib/ai/agent.ts` (mode `ask` dan `bi`).

Alat (semuanya baca saja): search_data, describe_table, run_sql, make_chart. SQL dari LLM hanya lewat
`penjaga_sql.jaga_sql`, lalu dijalankan `k.q` dengan akun read-only Data API. Event yang dikirim
sama dengan `AgentEvent` v2: `status | step | step_done | chart | answer | done`.

Agen berjalan sinkron di thread pekerja (lihat `router.py`). `batal` di-set saat klien memutus;
diperiksa sebelum setiap panggilan LLM dan setiap query.
"""

from __future__ import annotations

import itertools
import json
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from data_api.shared.errors import ApiError
from data_api.shared.konteks import Konteks
from data_api.shared.respons import angka_js

from . import peta_data, prompt, queries
from .llm import Dibatalkan, KlienLlm
from .models import ModeAi, PesanRiwayat
from .penjaga_sql import jaga_sql

TOOL_RESULT_MAX = 8000
MAX_ITER = 10
# Laravel (php-fpm 320 dtk) dan proxy Nuxt (330 dtk) memotong aliran; lewat anggaran ini iterasi
# berikutnya wajib menjawab supaya jawaban sempat terkirim. Tambahan portal, v2 tidak punya.
ANGGARAN_DETIK = 240
RIWAYAT_MAKS = 12
MAKS_GRAFIK = 8
TTL_DATABASE = 600

Kirim = Callable[[dict[str, Any]], None]

# Nomor langkah `s1, s2, …` berlanjut lintas request, seperti `stepSeq` modul v2.
_urutan_langkah = itertools.count(1)


@dataclass
class _Ctx:
    k: Konteks
    peta: peta_data.PetaData
    kirim: Kirim
    batal: threading.Event | None
    angka: set[float] = field(default_factory=set)
    grafik: int = 0


class _GalatAlat(Exception):
    """Galat yang dilaporkan ke LLM sebagai hasil tool (bukan galat request)."""


def _cek_batal(batal: threading.Event | None) -> None:
    if batal is not None and batal.is_set():
        raise Dibatalkan


def _json(o: Any) -> str:
    """`JSON.stringify` v2: ringkas, UTF-8, angka bulat tanpa `.0`."""
    return json.dumps(angka_js(o), ensure_ascii=False, separators=(",", ":"))


def _teks(v: Any) -> str:
    """`String(v)` JavaScript untuk argumen tool dari LLM."""
    if isinstance(v, str):
        return v
    if v is None:
        return "undefined"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int | float):
        return _json(v)
    if isinstance(v, list):
        return ",".join("" if x is None else _teks(x) for x in v)
    return "[object Object]"


def _teks_galat(e: Exception) -> str:
    t = f"{e.message}: {e.detail}" if isinstance(e, ApiError) and e.detail else str(e)
    return re.sub(r"\s+", " ", t)[:600]


def _kumpulkan_angka(ctx: _Ctx, rows: list[dict[str, Any]]) -> None:
    for r in rows:
        for v in r.values():
            if isinstance(v, bool):
                continue
            if isinstance(v, int | float):
                n = float(v)
            elif isinstance(v, str) and re.fullmatch(r"-?[0-9]+(\.[0-9]+)?", v.strip()):
                n = float(v)
            else:
                continue
            if n == n and n not in (float("inf"), float("-inf")):
                ctx.angka.add(n)


def _database(k: Konteks) -> frozenset[str]:
    """Daftar database ClickHouse untuk penjaga SQL. Gagal dibaca → semua query AI ditolak (fail-closed)."""
    try:
        return k.cache.ambil(("ai", "database"), TTL_DATABASE, lambda: frozenset(queries.daftar_database(k)))
    except ApiError:
        raise _GalatAlat("Daftar database tidak dapat dibaca; query AI ditolak demi keamanan") from None


def _select(ctx: _Ctx, sql: str, limit: int) -> tuple[list[dict[str, Any]], list[str]]:
    _cek_batal(ctx.batal)
    h = jaga_sql(sql, limit, _database(ctx.k))
    if not h.ok:
        raise _GalatAlat(h.error)
    _cek_batal(ctx.batal)
    mentah = ctx.k.q(h.sql)
    # Kolom audit Bronze (_ingested_at, _source_url, …) tidak pernah ditampilkan.
    columns = [c for c in mentah[0] if not c.startswith("_")] if mentah else []
    rows = [{c: r.get(c) for c in columns} for r in mentah] if mentah and len(columns) != len(mentah[0]) else mentah
    return angka_js(rows), columns


def _jalankan_tool(ctx: _Ctx, call: dict[str, Any]) -> str:
    id_ = f"s{next(_urutan_langkah)}"
    fn = call["function"]
    try:
        args = json.loads(fn["arguments"]) if fn.get("arguments") else {}
    except (TypeError, ValueError):
        return _json({"error": "Argumen tool bukan JSON yang valid"})
    if not isinstance(args, dict):
        args = {}
    nama = fn["name"]

    if nama == "search_data":
        query = _teks(args["query"]) if args.get("query") is not None else ""
        ctx.kirim({"type": "step", "id": id_, "tool": nama, "label": f"Mencari data: “{query}”"})
        hits = peta_data.cari_tabel(ctx.peta, query, 6)
        ctx.kirim(
            {
                "type": "step_done",
                "id": id_,
                "ok": True,
                "tables": [_ringkas_tabel(t) for t in hits],
            }
        )
        if not hits:
            return "Tidak ada tabel yang cocok. Coba kata kunci lain atau lihat DATA MAP."
        return "\n\n".join(peta_data.blok_detail(t) for t in hits)

    if nama == "describe_table":
        tabel = args.get("tables")
        refs = [
            _teks(r)
            for r in (tabel if isinstance(tabel, list) else [tabel if tabel is not None else args.get("table")])
        ][:6]
        ctx.kirim({"type": "step", "id": id_, "tool": nama, "label": f"Membaca struktur: {', '.join(refs)}"})
        ketemu = [(r, peta_data.temukan_tabel(ctx.peta, r)) for r in refs]
        ctx.kirim(
            {
                "type": "step_done",
                "id": id_,
                "ok": any(t for _, t in ketemu),
                "tables": [_ringkas_tabel(t) for _, t in ketemu if t],
            }
        )
        return "\n\n".join(
            peta_data.blok_detail(t) if t else f"{r}: tabel tidak ada. Cek nama di DATA MAP." for r, t in ketemu
        )

    if nama == "run_sql":
        sql = _teks(args["sql"]) if args.get("sql") is not None else ""
        ctx.kirim({"type": "step", "id": id_, "tool": nama, "label": "Menjalankan query", "sql": sql})
        try:
            rows, columns = _select(ctx, sql, 1000)
            _kumpulkan_angka(ctx, rows)
            ctx.kirim(
                {
                    "type": "step_done",
                    "id": id_,
                    "ok": True,
                    "columns": columns,
                    "rows": rows[:50],
                    "rowCount": len(rows),
                }
            )
            tampil = rows[:100]
            hasil: dict[str, Any] = {"columns": columns, "rows": tampil, "rowCount": len(rows)}
            if len(rows) > len(tampil):
                hasil["note"] = f"Hanya 100 dari {len(rows)} baris ditampilkan — agregasikan di SQL."
            return _json(hasil)
        except Dibatalkan:
            raise
        except Exception as e:
            galat = _teks_galat(e)
            ctx.kirim({"type": "step_done", "id": id_, "ok": False, "error": galat})
            return _json({"error": galat})

    if nama == "make_chart":
        sql = _teks(args["sql"]) if args.get("sql") is not None else ""
        kind = _teks(args.get("kind"))
        kind = kind if kind in prompt.CHART_KINDS else "bar"
        judul = _teks(args["title"]) if args.get("title") is not None else "Grafik"
        y = [_teks(v) for v in (args.get("y") if isinstance(args.get("y"), list) else [args.get("y")]) if v]
        x = _teks(args["x"]) if args.get("x") else None
        series = _teks(args["series"]) if args.get("series") else None
        ctx.kirim({"type": "step", "id": id_, "tool": nama, "label": f"Membuat grafik: {judul}", "sql": sql})
        try:
            if ctx.grafik >= MAKS_GRAFIK:
                raise _GalatAlat("Batas 8 grafik per jawaban tercapai")
            rows, columns = _select(ctx, sql, 500)
            perlu = [*y, *([x] if kind != "kpi" and x else []), *([series] if series else [])]
            hilang = [c for c in perlu if c not in columns]
            if not rows:
                raise _GalatAlat("Query tidak mengembalikan baris — grafik tidak dibuat")
            if hilang:
                raise _GalatAlat(
                    f"Kolom tidak ada di hasil query: {', '.join(hilang)}. Kolom hasil: {', '.join(columns)}"
                )
            if kind != "kpi" and not x:
                raise _GalatAlat("Parameter x wajib untuk jenis grafik ini")
            _kumpulkan_angka(ctx, rows)
            ctx.grafik += 1
            fmt = args["format"] if args.get("format") in ("percent", "rupiah") else "number"
            chart: dict[str, Any] = {"id": id_, "title": judul}
            if args.get("subtitle"):
                chart["subtitle"] = _teks(args["subtitle"])
            chart["kind"] = kind
            if x is not None:
                chart["x"] = x
            chart["y"] = y
            if series is not None:
                chart["series"] = series
            chart |= {"format": fmt, "sql": sql, "columns": columns, "rows": rows}
            ctx.kirim({"type": "chart", "chart": chart})
            ctx.kirim({"type": "step_done", "id": id_, "ok": True, "columns": columns, "rowCount": len(rows)})
            return _json({"ok": True, "drawn": kind, "rowCount": len(rows), "columns": columns, "preview": rows[:30]})
        except Dibatalkan:
            raise
        except Exception as e:
            galat = _teks_galat(e)
            ctx.kirim({"type": "step_done", "id": id_, "ok": False, "error": galat})
            return _json({"error": galat, "hint": "Perbaiki SQL/kolom lalu panggil make_chart lagi."})

    return _json({"error": f"Tool tidak dikenal: {nama}"})


def _ringkas_tabel(t: peta_data.TabelInfo) -> dict[str, Any]:
    d: dict[str, Any] = {"fq": t.fq}
    if t.title is not None:
        d["title"] = t.title
    d["rows"] = t.rows
    return d


# ---------- verifikasi angka (versi ringan dari citations.rs) ----------

SKALA = {
    "rb": 1e3,
    "ribu": 1e3,
    "k": 1e3,
    "jt": 1e6,
    "juta": 1e6,
    "m": 1e9,
    "miliar": 1e9,
    "milyar": 1e9,
    "triliun": 1e12,
    "t": 1e12,
}
# `\w`, `\d`, dan `\b` JavaScript hanya ASCII; ditulis eksplisit supaya sama.
_ANGKA = re.compile(
    r"(?<![A-Za-z0-9_.,])([0-9][0-9.,]*)(\s*%|\s*(rb|ribu|jt|juta|miliar|milyar|triliun)(?![A-Za-z0-9_]))?", re.I
)


def _bacaan(tok: str) -> list[float]:
    hasil: list[float] = []
    t = re.sub(r"[.,]$", "", tok)
    if re.fullmatch(r"[0-9]{1,3}(\.[0-9]{3})+(,[0-9]+)?", t):
        hasil.append(float(t.replace(".", "").replace(",", ".", 1)))
    if re.fullmatch(r"[0-9]{1,3}(,[0-9]{3})+(\.[0-9]+)?", t):
        hasil.append(float(t.replace(",", "")))
    if re.fullmatch(r"[0-9]+,[0-9]+", t):
        hasil.append(float(t.replace(",", ".", 1)))
    if re.fullmatch(r"[0-9]+(\.[0-9]+)?", t):
        hasil.append(float(t))
    return [v for v in dict.fromkeys(hasil) if v not in (float("inf"), float("-inf"))]


# Batas pemeriksaan (tambahan portal): jawaban raksasa, mis. dari LLM mode mandiri, tidak boleh
# membuat verifikasi memakan CPU tanpa batas. Hasil tetap paling banyak 12 angka seperti v2.
MAKS_ANGKA_DIPERIKSA = 300


def angka_tak_terverifikasi(jawaban: str, pool: set[float], pertanyaan: str) -> list[str]:
    teks = re.sub(r"`[^`]*`", " ", re.sub(r"```[\s\S]*?```", " ", jawaban))
    nilai = list(pool)
    salah: list[str] = []
    unik: set[str] = set()
    for i, m in enumerate(_ANGKA.finditer(teks)):
        if i >= MAKS_ANGKA_DIPERIKSA or len(unik) >= 12:
            break
        tok = m[1]
        skala = SKALA.get((m[3] or "").lower(), 1)
        kandidat = [v * skala for v in _bacaan(tok)]
        if not kandidat:
            continue
        dasar = kandidat[0]
        if skala == 1 and dasar <= 31:
            continue
        if skala == 1 and dasar.is_integer() and 1900 <= dasar <= 2100:
            continue
        if tok in pertanyaan:
            continue
        tol = 0.051 if skala > 1 else 0.006
        ok = any(
            v == c or abs(v - c) <= max(0.051, abs(v) * tol) or (abs(v) <= 1 and abs(v * 100 - c) <= 0.051)
            for c in kandidat
            for v in nilai
        )
        if not ok:
            salah.append(m[0].strip())
            unik.add(salah[-1])
    return list(dict.fromkeys(salah))[:12]


# ---------- loop ----------


def prompt_sistem(peta: peta_data.PetaData, mode: ModeAi) -> str:
    gold = [t for t in peta.tables if t.db == "serving" and t.rows > 0]
    return (
        prompt.SYSTEM_BASE
        + (prompt.SYSTEM_BI if mode == "bi" else prompt.SYSTEM_ASK)
        + prompt.KEPALA_DATA_MAP
        + peta_data.bagian_katalog(peta)
        + prompt.KEPALA_DETAIL_GOLD
        + "\n".join(map(peta_data.blok_detail, gold))
        + prompt.LANGUAGE_LINE
    )


def detail_relevan(peta: peta_data.PetaData, teks: str) -> str:
    hits = [t for t in peta_data.cari_tabel(peta, teks, 5) if t.db == "silver"]
    if not hits:
        return ""
    out = prompt.KEPALA_DETAIL_RELEVAN
    for t in hits:
        b = peta_data.blok_detail(t)
        if len(out) + len(b) > 9000:
            break
        out += b + "\n"
    return out


def jalankan(
    k: Konteks,
    mode: ModeAi,
    riwayat: list[PesanRiwayat],
    llm: KlienLlm,
    kirim: Kirim,
    batal: threading.Event | None = None,
    sesi: str | None = None,
) -> None:
    t0 = time.monotonic()
    kirim({"type": "status", "text": "Membaca peta data…"})
    _cek_batal(batal)
    peta = peta_data.ambil(k)

    hist = riwayat[-RIWAYAT_MAKS:]
    akhir_user = hist[-1] if hist else None
    if akhir_user is None or akhir_user.role != "user":
        raise ValueError("Pesan terakhir harus dari user")
    user_sebelum = " ".join(m.content for m in [m for m in hist if m.role == "user"][-2:])

    pesan: list[dict[str, Any]] = [{"role": "system", "content": prompt_sistem(peta, mode)}]
    for m in hist[:-1]:
        if m.role == "user":
            pesan.append({"role": "user", "content": m.content})
        else:
            qs = (m.queries or [])[:4]
            tambahan = (
                "\n\n(Query yang dipakai di jawaban ini:\n" + "\n".join(f"```sql\n{s}\n```" for s in qs) + ")"
                if qs
                else ""
            )
            pesan.append({"role": "assistant", "content": (m.content or "(grafik)") + tambahan})
    pesan.append(
        {
            "role": "user",
            "content": f"{akhir_user.content}\n\n{prompt.CATATAN_MODE[mode]}{detail_relevan(peta, user_sebelum)}",
        }
    )

    ctx = _Ctx(k, peta, kirim, batal)
    jawaban = ""
    langkah = 0
    diperbaiki = False

    for it in range(MAX_ITER + 1):
        akhir = it == MAX_ITER or time.monotonic() - t0 > ANGGARAN_DETIK
        kirim({"type": "status", "text": "Menganalisis pertanyaan…" if it == 0 else "Menyusun langkah berikutnya…"})
        if akhir:
            pesan.append({"role": "user", "content": prompt.MINTA_JAWABAN_AKHIR})
        balasan = llm.chat_dengan_tools(pesan, [] if akhir else prompt.TOOLS, batal=batal, sesi=sesi)

        if balasan.tool_calls and not akhir:
            asisten: dict[str, Any] = {
                "role": "assistant",
                "content": balasan.content or None,
                "tool_calls": balasan.tool_calls,
            }
            if balasan.reasoning:
                asisten["reasoning_content"] = balasan.reasoning
            pesan.append(asisten)
            for call in balasan.tool_calls:
                _cek_batal(batal)
                langkah += 1
                hasil = _jalankan_tool(ctx, call)
                pesan.append({"role": "tool", "tool_call_id": call.get("id"), "content": hasil[:TOOL_RESULT_MAX]})
            continue

        jawaban = balasan.content
        if not jawaban and not akhir:
            pesan.append({"role": "assistant", "content": ""})
            pesan.append({"role": "user", "content": prompt.BALASAN_KOSONG})
            continue

        # Satu putaran perbaikan bila ada angka yang tidak ditemukan di hasil tool.
        salah = angka_tak_terverifikasi(jawaban, ctx.angka, akhir_user.content)
        if salah and not diperbaiki and not akhir:
            diperbaiki = True
            kirim({"type": "status", "text": "Memverifikasi angka…"})
            pesan.append({"role": "assistant", "content": jawaban})
            pesan.append({"role": "user", "content": prompt.ANGKA_TIDAK_DITEMUKAN.format(daftar=", ".join(salah))})
            continue
        break

    kirim({"type": "answer", "text": jawaban})
    kirim(
        {
            "type": "done",
            "unverified": angka_tak_terverifikasi(jawaban, ctx.angka, akhir_user.content),
            "steps": langkah,
            "ms": int((time.monotonic() - t0) * 1000),
        }
    )
