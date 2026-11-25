"""Bangun `gold.mart_gci_gpci_readiness` — pre-compute kesiapan 28 indikator.

Fase 2.1.7 Medallion. Readiness GCI/GPCI sekarang dihitung di setiap permintaan
(`platform-v2/lib/gci/readiness.ts` dan port-nya di Data API): katalog
`bronze_meta`, total `dataset_sync`, kolom `dataset_column`, lalu baris dataset
dibaca satu per satu untuk "nilai terbaru" dan tren. Itu kerja pipeline, bukan
kerja app — jadi hasilnya dibekukan ke Gold oleh modul ini.

Mart ini **prosedural**, bukan satu SELECT, karena pemilihan kolom ukuran
mengikuti nama kolom metadata (`/jumlah|total|.../`, ambang 90% numerik) dan
harus membaca tabel Silver yang namanya baru diketahui saat jalan. Definisi dan
alarannya dicatat di `marts_p1.BANGUN_KHUSUS`.

Isi mart (kolom `cakupan`):
  indikator — 28 baris kesiapan + metadata indikator + dataset/nilai/tren (JSON)
  benchmark — 28 objek `gci-gpci-benchmarks.json` (payload JSON persis)
  kearney   — baris `gci_kearney_resmi` (angka resmi Kearney yang tayang)

Sumber: `silver.gci_gpci_indicators`, `silver.gci_gpci_benchmark`,
`silver.gci_kearney_resmi`, ditambah metadata katalog (`lake.bronze_meta.*`,
bukan baris Bronze) dan baris `silver.<table_name>` untuk nilai terbaru/tren.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata

try:  # dimuat sebagai paket (Dagster: PYTHONPATH=/app)
    from .mart import STAGING_DB, ddl_staging, tukar_ke_gold
except ImportError:  # dimuat sebagai berkas lepas (skrip manual)
    import os
    import sys

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from mart import STAGING_DB, ddl_staging, tukar_ke_gold  # type: ignore[no-redef]

MART = "mart_gci_gpci_readiness"

KOLOM = """
    cakupan         String,
    urut            UInt32,
    kode            String,
    payload         String,
    framework       String,
    dimensi         String,
    grup            String,
    nama            String,
    definisi        String,
    pemilik         String,
    data_tersedia   UInt8,
    draft_readiness String,
    match           String,
    measure         String,
    catatan         String,
    status          String,
    dataset         String,
    terbaru         String,
    tren            String,
    official_no     Nullable(UInt16)"""

KOLOM_NAMA = [
    "cakupan", "urut", "kode", "payload", "framework", "dimensi", "grup", "nama",
    "definisi", "pemilik", "data_tersedia", "draft_readiness", "match", "measure",
    "catatan", "status", "dataset", "terbaru", "tren", "official_no",
]

READINESS_ORDER = {"gap": 0, "partial": 1, "ready": 2}
_LABEL_RE = "periode|tahun|bulan|tanggal"
_MEASURE_LATEST = "jumlah|total|nilai|pajak|pendapatan|kunjungan|pengunjung|wisatawan|persen|rata|kamar|realisasi"

META = "lake.`bronze_meta.dataset_catalog`"
META_SEC = "lake.`bronze_meta_sec.dataset_catalog`"
SYNC = "lake.`bronze_meta.dataset_sync`"
SYNC_SEC = "lake.`bronze_meta_sec.dataset_sync`"
COL = "lake.`bronze_meta.dataset_column`"
COL_SEC = "lake.`bronze_meta_sec.dataset_column`"


# ── peniru JavaScript (angka/teks) ────────────────────────────────────────────

_SPASI_JS = "\t\n\v\f\r " + "".join(
    map(chr, [0xA0, 0x1680, *range(0x2000, 0x200B), 0x2028, 0x2029, 0x202F, 0x205F, 0x3000, 0xFEFF])
)


def _teks(v) -> str:
    """`String(v)` untuk sel: bilangan bulat tanpa `.0`, boolean huruf kecil."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        if math.isnan(v):
            return "NaN"
        if math.isinf(v):
            return "Infinity" if v > 0 else "-Infinity"
        if v.is_integer() and abs(v) < 1e21:
            return str(int(v))
    return str(v)


def _kunci(s: str):
    """Kunci urut peniru `localeCompare` untuk label periode.

    Label yang dipakai readiness adalah tahun/tanggal/nama bulan ASCII; ICU
    membandingkan huruf tanpa membedakan kapital (kapital hanya tingkat
    tersier), jadi NFKD + casefold + teks asli sudah cukup dan stabil.
    """
    return (unicodedata.normalize("NFKD", s).casefold(), s)


def _angka(v) -> float | None:
    """`num()` readiness: hanya teks angka polos (tanpa pemisah ribuan)."""
    s = _teks(v).strip(_SPASI_JS)
    if not re.fullmatch(r"-?[0-9]+(\.[0-9]+)?", s):
        return None
    return float(s)


# ── baca sumber ───────────────────────────────────────────────────────────────


def _rows(ch, sql: str, params: dict | None = None) -> list[dict]:
    r = ch.query(sql, parameters=params)
    return [dict(zip(r.column_names, row, strict=True)) for row in r.result_rows]


def _indikator(ch) -> list[dict]:
    """28 indikator GCI/GPCI (urutan sumber dipertahankan sebagai `urut`)."""
    hasil = []
    for i, r in enumerate(_rows(ch, "SELECT * FROM silver.gci_gpci_indicators")):
        try:
            match = json.loads(r["match"]) if r.get("match") else []
        except ValueError:
            match = []
        official = r.get("officialno")
        hasil.append(
            {
                "urut": i,
                "framework": r.get("framework") or "",
                "dimensi": r.get("dimension") or "",
                "grup": r.get("group") or "",
                "kode": r.get("code") or "",
                "nama": r.get("name") or "",
                "definisi": r.get("definition") or "",
                "pemilik": r.get("owner") or "",
                "data_tersedia": 1 if str(r.get("dataavailable")).lower() == "true" else 0,
                "draft_readiness": r.get("draftreadiness") or "gap",
                "match": match,
                "measure": r.get("measure"),
                "catatan": r.get("note") or "",
                "official_no": int(official) if official not in (None, "") else None,
            }
        )
    return hasil


def _katalog(ch) -> list[dict]:
    return _rows(
        ch,
        f"""SELECT slug, title FROM {META}
            UNION ALL
            SELECT slug, title FROM {META_SEC}""",
    )


def _total(ch) -> dict[str, int]:
    hasil: dict[str, int] = {}
    for r in _rows(
        ch,
        f"""SELECT slug, toString(total) AS total FROM {SYNC}
            UNION ALL SELECT slug, toString(total) AS total FROM {SYNC_SEC}""",
    ):
        try:
            hasil[r["slug"]] = int(r["total"])
        except (TypeError, ValueError):
            hasil[r["slug"]] = 0
    return hasil


def _tabel_silver(ch) -> set[str]:
    return {r["name"] for r in _rows(ch, "SHOW TABLES FROM silver")}


def _tabel_untuk(ch, slug: str) -> str | None:
    r = _rows(
        ch,
        f"""SELECT table_name FROM {META} WHERE slug={{slug:String}}
            UNION ALL SELECT table_name FROM {META_SEC} WHERE slug={{slug:String}} LIMIT 1""",
        {"slug": slug},
    )
    return r[0]["table_name"] if r else None


def _kolom(ch, slug: str) -> list[dict]:
    return _rows(
        ch,
        f"""SELECT key_asli, tipe FROM {COL} WHERE slug={{slug:String}}
            UNION ALL
            SELECT key_asli, tipe FROM {COL_SEC} WHERE slug={{slug:String}}
            ORDER BY ord""",
        {"slug": slug},
    )


def _baris_silver(ch, tabel: str) -> list[dict]:
    return _rows(ch, f"SELECT * FROM silver.`{tabel}`")


class _Pemuat:
    """Cache per jalan: katalog, total, tabel, kolom, dan baris dataset."""

    def __init__(self, ch) -> None:
        self.ch = ch
        self.katalog = _katalog(ch)
        self.total = _total(ch)
        self.silver = _tabel_silver(ch)
        self._kolom: dict[str, list[dict]] = {}
        self._baris: dict[str, list[dict]] = {}

    def kolom(self, slug: str) -> list[dict]:
        if slug not in self._kolom:
            self._kolom[slug] = _kolom(self.ch, slug)
        return self._kolom[slug]

    def baris(self, slug: str) -> list[dict]:
        if slug not in self._baris:
            tabel = _tabel_untuk(self.ch, slug)
            self._baris[slug] = (
                _baris_silver(self.ch, tabel) if tabel and tabel in self.silver else []
            )
        return self._baris[slug]


# ── readiness ─────────────────────────────────────────────────────────────────


def _cocok(ind: dict, katalog: list[dict]) -> list[dict]:
    if not ind["match"]:
        return []
    return [
        d
        for d in katalog
        if any(kw in (d.get("title") or "").lower() for kw in ind["match"])
    ]


def _nilai_terbaru(p: _Pemuat, slug: str, measure: str | None) -> dict | None:
    """`latestValue`: label = kolom periode pertama (atau kolom pertama)."""
    cols = [c["key_asli"] for c in p.kolom(slug)]
    rows = p.baris(slug)
    if not rows or not cols:
        return None
    measure_re = re.compile(measure, re.IGNORECASE) if measure else re.compile(_MEASURE_LATEST, re.IGNORECASE)
    label_re = re.compile(_LABEL_RE, re.IGNORECASE)

    def is_num(key: str) -> bool:
        return sum(1 for r in rows if _angka(r.get(key)) is not None) >= len(rows) * 0.9

    value_col = next(
        (c for c in cols if measure_re.search(c) and not label_re.search(c) and is_num(c)), None
    ) or next((c for c in cols if not label_re.search(c) and is_num(c)), None)
    if not value_col:
        return None
    label_col = next((c for c in cols if label_re.search(c)), cols[0])
    for r in sorted(rows, key=lambda r: _kunci(_teks(r.get(label_col))), reverse=True):
        v = _angka(r.get(value_col))
        if v is not None:
            return {"label": _teks(r.get(label_col)), "value": v, "datasetSlug": slug}
    return None


def _tren(p: _Pemuat, slug: str, measure: str | None) -> list[dict]:
    """`trendSeries`: label periode → nilai, 24 titik terakhir."""
    cols = [c["key_asli"] for c in p.kolom(slug)]
    rows = p.baris(slug)
    if not rows or not cols:
        return []
    measure_re = re.compile(measure, re.IGNORECASE) if measure else re.compile(
        "jumlah|total|nilai|kunjungan|pengunjung|wisatawan|kamar|realisasi|persen|rata", re.IGNORECASE
    )
    label_re = re.compile(_LABEL_RE, re.IGNORECASE)

    def is_num(key: str) -> bool:
        return sum(1 for r in rows if _angka(r.get(key)) is not None) >= len(rows) * 0.9

    value_col = next(
        (c for c in cols if measure_re.search(c) and not label_re.search(c) and is_num(c)), None
    ) or next((c for c in cols if not label_re.search(c) and is_num(c)), None)
    if not value_col:
        return []
    label_col = next((c for c in cols if label_re.search(c)), cols[0])
    titik = [
        {"label": _teks(r.get(label_col)), "value": _angka(r.get(value_col)) or 0.0}
        for r in rows
    ]
    return sorted((b for b in titik if b["label"] != ""), key=lambda b: _kunci(b["label"]))[-24:]


def _readiness(p: _Pemuat) -> list[dict]:
    hasil = []
    for ind in _indikator(p.ch):
        matched = _cocok(ind, p.katalog)
        with_data = sorted(
            (
                {"slug": d["slug"], "title": d.get("title") or "", "total": p.total.get(d["slug"], 0)}
                for d in matched
                if p.total.get(d["slug"], 0) > 0
            ),
            key=lambda d: -d["total"],
        )
        status = "gap" if not matched else "ready" if with_data else "partial"
        if READINESS_ORDER[status] > READINESS_ORDER[ind["draft_readiness"]]:
            status = ind["draft_readiness"]
        terbaru: dict | None = None
        tren: list[dict] = []
        if with_data:
            try:
                terbaru = _nilai_terbaru(p, with_data[0]["slug"], ind["measure"])
                tren = _tren(p, with_data[0]["slug"], ind["measure"])
            except Exception:  # noqa: BLE001 — satu dataset rusak tidak boleh menggagalkan 28 indikator
                terbaru, tren = None, []
        hasil.append({**ind, "status": status, "dataset": with_data[:5], "terbaru": terbaru, "tren": tren})
    return hasil


# ── benchmark & angka resmi Kearney ──────────────────────────────────────────


def _benchmark(ch) -> list[tuple[int, str, str]]:
    hasil = []
    for i, r in enumerate(_rows(ch, "SELECT * FROM silver.gci_gpci_benchmark")):
        try:
            data_needed = json.loads(r["data_needed"] or "[]")
        except ValueError:
            data_needed = []
        obj = {
            "indexMetric": r.get("index_metric"),
            "indexSource": r.get("index_source"),
            "unit": r.get("unit"),
            "frontier": {"city": r.get("frontier_city"), "value": _teks(r.get("frontier_value"))},
            "jakarta": {"value": r.get("jakarta_value"), "note": r.get("jakarta_note")},
            "target": r.get("target"),
            "dataNeeded": data_needed,
        }
        hasil.append((i, r.get("metric_id") or "", json.dumps(obj, ensure_ascii=False)))
    return hasil


def _kearney(ch) -> list[tuple[int, str, str]]:
    hasil = []
    for i, r in enumerate(_rows(ch, "SELECT * FROM silver.gci_kearney_resmi")):
        obj = {
            "indikator": r.get("indikator"),
            "kategori": r.get("kategori"),
            "nilai": _teks(r.get("nilai")),
            "satuan": r.get("satuan"),
            "tahun": _teks(r.get("tahun")),
            "sumber": r.get("sumber"),
            "pj": r.get("pj"),
            "catatan": r.get("catatan"),
        }
        hasil.append((i, r.get("indikator") or "", json.dumps(obj, ensure_ascii=False)))
    return hasil


# ── publikasi ────────────────────────────────────────────────────────────────


def _kosong_payload() -> str:
    return ""


def bangun(ch) -> str:
    """Bangun `_staging.mart_gci_gpci_readiness` dari sumber Silver, lalu tukar."""
    p = _Pemuat(ch)
    baris: list[tuple] = []

    for r in _readiness(p):
        baris.append(
            (
                "indikator",
                r["urut"],
                r["kode"],
                _kosong_payload(),
                r["framework"],
                r["dimensi"],
                r["grup"],
                r["nama"],
                r["definisi"],
                r["pemilik"],
                r["data_tersedia"],
                r["draft_readiness"],
                json.dumps(r["match"], ensure_ascii=False),
                _teks(r["measure"]),
                r["catatan"],
                r["status"],
                json.dumps(r["dataset"], ensure_ascii=False),
                json.dumps(r["terbaru"], ensure_ascii=False) if r["terbaru"] else "",
                json.dumps(r["tren"], ensure_ascii=False),
                r["official_no"],
            )
        )

    for urut, kode, payload in _benchmark(ch):
        baris.append(("benchmark", urut, kode, payload, "", "", "", "", "", "", 0, "", "[]", "", "", "", "[]", "", "[]", None))

    for urut, kode, payload in _kearney(ch):
        baris.append(("kearney", urut, kode, payload, "", "", "", "", "", "", 0, "", "[]", "", "", "", "[]", "", "[]", None))

    ch.command(ddl_staging(MART, kolom=KOLOM, order_by="cakupan, urut"))
    ch.insert(MART, baris, database=STAGING_DB, column_names=KOLOM_NAMA)
    return tukar_ke_gold(ch, MART)


__all__ = ["KOLOM", "MART", "bangun"]
