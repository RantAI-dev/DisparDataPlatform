"""DATA MAP: peta seluruh data yang bisa dibaca AI (Silver + Gold), port `platform-v2/lib/ai/data-map.ts`.

Isinya per tabel: judul dan deskripsi katalog, jumlah baris, kolom bertipe, rentang nilai
(angka/tanggal), dan contoh nilai teks yang benar-benar tersimpan. Dibangun sekali lalu di-cache
30 menit lewat `k.cache` (v2: stale-while-revalidate), karena butuh ±600 query ringan.
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from data_api.shared.errors import ApiError
from data_api.shared.konteks import Konteks

from . import queries

TTL = 30 * 60
KONKURENSI = 8
MAKS_KOLOM_STATISTIK = 30
SAMPEL_N = 12
# Kolom teks dengan nilai unik ≤ ini dianggap kategori (contoh nilainya ditampilkan).
MAKS_KATEGORI = 80

KEY_LIKE = re.compile(
    r"(^|_)(tahun|year|bulan|month|periode|period|tanggal|date|tgl|kode|code|id|no|nomor|kuartal|triwulan|semester"
    r"|minggu|week|lat|lon|latitude|longitude|rt|rw)($|_)",
    re.I,
)


@dataclass
class KolomInfo:
    name: str
    type: str
    kind: str  # num | date | text | other
    min: str | None = None
    max: str | None = None
    uniq: int | None = None
    samples: list[str] | None = None


@dataclass
class TabelInfo:
    db: str
    name: str
    fq: str
    rows: int = 0
    title: str | None = None
    description: str | None = None
    tier: str | None = None
    cols: list[KolomInfo] = field(default_factory=list)
    # kolom kunci (tahun, bulan, kategori): satu baris per kombinasi ini
    grain: list[str] = field(default_factory=list)
    # kolom angka yang dijumlahkan
    measures: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass
class PetaData:
    built_at: float
    tables: list[TabelInfo]


def tipe_dasar(t: str) -> str:
    while m := re.fullmatch(r"(Nullable|LowCardinality)\((.*)\)", t):
        t = m[2]
    return t


def jenis(t: str) -> str:
    b = tipe_dasar(t)
    if re.match(r"(U?Int\d+|Float\d+|Decimal)", b):
        return "num"
    if re.match(r"(Date|DateTime)", b):
        return "date"
    if re.match(r"(String|FixedString|Enum)", b):
        return "text"
    return "other"


def _bilangan(v: Any) -> int:
    """`Number(x ?? 0)` untuk hitungan ClickHouse (UInt64 dikirim sebagai teks)."""
    return int(float(v)) if v not in (None, "") else 0


def _katalog(k: Konteks) -> dict[str, dict[str, Any]]:
    hasil: dict[str, dict[str, Any]] = {}
    for ns in queries.NS_KATALOG:
        try:
            baris = queries.katalog(k, ns)
        except ApiError:
            continue  # katalog opsional
        for r in baris:
            kunci = re.sub(r"^.*\.", "", r["table_name"])
            if kunci and kunci not in hasil:
                hasil[kunci] = r
    return hasil


def _jelaskan(k: Konteks, db: str, nama: str, kat: dict[str, Any] | None) -> TabelInfo:
    kat = kat or {}
    info = TabelInfo(
        db=db,
        name=nama,
        fq=f"{db}.{nama}",
        title=kat.get("title") or None,
        description=re.sub(r"\s+", " ", kat["description"])[:300] if kat.get("description") else None,
        tier=kat.get("tier") or None,
    )
    try:
        info.cols = [
            KolomInfo(c["name"], tipe_dasar(c["type"]), jenis(c["type"]))
            for c in queries.kolom(k, db, nama)
            if not c["name"].startswith("_")
        ]
        stat_cols = info.cols[:MAKS_KOLOM_STATISTIK]
        st = queries.statistik(k, db, nama, [(c.name, c.kind) for c in stat_cols], SAMPEL_N)
        info.rows = _bilangan(st.get("__n"))
        for i, c in enumerate(stat_cols):
            if c.kind in ("num", "date"):
                c.min, c.max = st.get(f"mn{i}"), st.get(f"mx{i}")
            elif c.kind == "text":
                c.uniq = _bilangan(st.get(f"u{i}"))
                if c.uniq <= MAKS_KATEGORI:
                    c.samples = st.get(f"s{i}") or []
        for c in info.cols:
            if c.kind == "date" or KEY_LIKE.search(c.name):
                info.grain.append(c.name)
            elif c.kind == "text" and c.uniq is not None and c.uniq <= MAKS_KATEGORI and c.uniq < info.rows:
                info.grain.append(c.name)
            elif c.kind == "num":
                info.measures.append(c.name)
    except Exception as e:  # satu tabel rusak tidak menggagalkan peta
        pesan = (e.detail or e.message) if isinstance(e, ApiError) else str(e)
        info.error = pesan[:160]
    return info


def bangun(k: Konteks) -> PetaData:
    silver = queries.daftar_tabel(k, "silver")
    serving = queries.daftar_tabel(k, "serving")
    katalog = _katalog(k)
    target = [("serving", n) for n in serving if n.startswith("mart_") and not n.endswith("_baru")]
    target += [("silver", n) for n in silver]
    with ThreadPoolExecutor(KONKURENSI) as ex:
        tabel = list(ex.map(lambda t: _jelaskan(k, t[0], t[1], katalog.get(t[1])), target))
    return PetaData(time.time(), tabel)


def ambil(k: Konteks) -> PetaData:
    return k.cache.ambil(("ai", "peta-data"), TTL, lambda: bangun(k))


# ---------- render untuk prompt ----------


def _fmt(n: int) -> str:
    """`toLocaleString("id-ID")` untuk bilangan bulat."""
    return f"{n:,}".replace(",", ".")


def _slug(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", unicodedata.normalize("NFKD", s.lower()))
    return re.sub(r"^_|_$", "", s)


def baris_ringkas(t: TabelInfo) -> str:
    """Satu baris per tabel, untuk daftar lengkap di system prompt (sengaja ringkas)."""
    maks = 20 if t.db == "serving" else 6
    cols = [c.name for c in t.cols]
    tampil = ", ".join(cols[:maks]) + (", …" if len(cols) > maks else "")
    # Judul hanya ditulis kalau menambah informasi di luar nama tabel.
    s = _slug(t.title) if t.title else ""
    judul = f' "{t.title[:80]}"' if s and s[:40] not in t.name else ""
    return f"- {t.fq} [{_fmt(t.rows)}]{judul}: {tampil}"


def blok_detail(t: TabelInfo) -> str:
    """Uraian lengkap satu tabel: kolom, rentang, nilai yang tersimpan, grain."""
    kepala = (
        f"{t.fq} ({_fmt(t.rows)} baris)"
        + (f' — "{t.title}"' if t.title else "")
        + (f" [sumber {t.tier}]" if t.tier else "")
    )
    baris = [kepala]
    if t.description:
        baris.append(f"  deskripsi: {t.description}")
    if t.error:
        baris.append(f"  (tidak bisa dibaca: {t.error})")
    if t.grain or t.measures:
        baris.append(
            f"  grain: satu baris per {' × '.join(t.grain) if t.grain else '(baris detail)'}"
            + (f"; ukuran: {', '.join(t.measures)} (SUM untuk total)" if t.measures else "")
        )
    for c in t.cols:
        s = f"    {c.name} {c.type}"
        if c.min is not None and c.max is not None and (c.min != "" or c.max != ""):
            s += f" — rentang {c.min}..{c.max}"
        if c.kind == "text" and c.uniq is not None:
            s += f" — {_fmt(c.uniq)} nilai unik"
            if c.samples:
                s += ": " + " | ".join(json.dumps(v, ensure_ascii=False) for v in c.samples)
        baris.append(s)
    return "\n".join(baris)


def bagian_katalog(peta: PetaData) -> str:
    """Daftar lengkap semua tabel (dipakai di system prompt, stabil → bisa di-cache provider)."""
    gold = [t for t in peta.tables if t.db == "serving" and t.rows > 0]
    silver = [t for t in peta.tables if t.db == "silver" and t.rows > 0]
    kosong = [t for t in peta.tables if t.rows == 0]
    return "\n".join(
        [
            "GOLD (database `serving`, mart teragregasi — utamakan untuk angka):",
            *map(baris_ringkas, gold),
            "",
            f"SILVER (database `silver`, baris detail bertipe — {len(silver)} tabel; [n] = jumlah baris):",
            *map(baris_ringkas, silver),
            f"\nTabel kosong (0 baris, jangan dipakai): {', '.join(t.fq for t in kosong)}" if kosong else "",
        ]
    )


# ---------- pencarian ----------

STOP = frozenset(
    "yang dan di ke dari untuk dengan pada per atau berapa apa saja tampilkan buat buatkan grafik chart data jumlah "
    "total tahun bulan jakarta dki provinsi the of in by show".split(" ")
)


def _istilah(teks: str) -> list[str]:
    return list(dict.fromkeys(t for t in re.split(r"[^a-z0-9]+", teks.lower()) if len(t) > 2 and t not in STOP))


def cari_tabel(peta: PetaData, query: str, k: int = 8) -> list[TabelInfo]:
    ts = _istilah(query)
    if not ts:
        return []
    skor_tabel: list[tuple[float, TabelInfo]] = []
    for t in peta.tables:
        if t.rows <= 0:
            continue
        nama, judul, desk = t.name.lower(), (t.title or "").lower(), (t.description or "").lower()
        cols = " ".join(c.name.lower() for c in t.cols)
        nilai = " ".join(v for c in t.cols for v in (c.samples or [])).lower()
        skor: float = 0
        for w in ts:
            skor += 3 * (w in nama) + 3 * (w in judul) + 2 * (w in cols) + (w in desk) + (w in nilai)
        if t.db == "serving":
            skor *= 1.3
        if skor > 0:
            skor_tabel.append((skor, t))
    skor_tabel.sort(key=lambda x: (-x[0], -x[1].rows))
    return [t for _, t in skor_tabel[:k]]


def temukan_tabel(peta: PetaData, ref: str) -> TabelInfo | None:
    r = re.sub(r"[`\"]", "", ref.strip()).lower()
    tanpa_db = re.sub(r"^(silver|serving)\.", "", r)
    return next((t for t in peta.tables if t.fq.lower() == r), None) or next(
        (t for t in peta.tables if t.name.lower() == tanpa_db), None
    )
