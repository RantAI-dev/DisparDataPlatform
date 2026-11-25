"""Bangun `gold.mart_atlas_spasial` — titik peta atlas + kecamatan pra-hitung.

Fase 2.1.6 Medallion. Sumber barisnya empat lapisan titik yang sekarang
dibundel di `platform-v2` sebagai berkas TS/JSON dan dipakai `/spatial`,
`/v1/spasial`, `/v1/atlas/*`:

    golf       — `silver.ent_golf`        (14 lapangan)
    souvenir   — `silver.ent_souvenir`    (67 toko)
    seni       — `silver.ent_seni_venue`  (138 venue)
    poi        — `silver.atlas`           (397 POI gabungan kategori)

`kecamatan` (geo_key, sama dengan kunci GeoJSON) dihitung di sini dengan
algoritma point-in-polygon yang identik dengan `shared/peta.py` Data API, supaya
app tidak perlu mengulang 6.000+ uji poligon per permintaan. Baris tanpa
koordinat tetap disimpan (kecamatan kosong) agar tidak ada data hilang.

Mart ini prosedural karena GeoJSON bukan tabel ClickHouse; alasannya dicatat di
`marts_p1.BANGUN_KHUSUS`.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

try:  # dimuat sebagai paket (Dagster: PYTHONPATH=/app)
    from .mart import STAGING_DB, ddl_staging, tukar_ke_gold
except ImportError:  # dimuat sebagai berkas lepas (skrip manual)
    import os
    import sys

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from mart import STAGING_DB, ddl_staging, tukar_ke_gold  # type: ignore[no-redef]

MART = "mart_atlas_spasial"

KOLOM = """
    cakupan   String,
    urut      UInt32,
    id        String,
    nama      String,
    kategori  String,
    kota      String,
    alamat    String,
    lat       Nullable(Float64),
    lon       Nullable(Float64),
    rating    Nullable(Float64),
    kecamatan String,
    detail    String"""

KOLOM_NAMA = [
    "cakupan", "urut", "id", "nama", "kategori", "kota", "alamat",
    "lat", "lon", "rating", "kecamatan", "detail",
]

# Aset peta (bukan data): salinan yang dipakai Data API, ada di dalam lakehouse/
# sehingga ikut terbawa image Dagster (`COPY . /app/`, PYTHONPATH=/app).
GEOJSON = Path(__file__).resolve().parents[1] / "data-api/data_api/shared/dki-jakarta.geojson"


# ── point-in-polygon (port `shared/peta.py`) ─────────────────────────────────

Ring = list[list[float]]


def geo_key(s: str) -> str:
    return re.sub("[^a-z]", "", s.lower())


def _poligon(g: dict) -> list[tuple[tuple[float, float, float, float], list[Ring]]]:
    daftar = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"] if g["type"] == "MultiPolygon" else []
    hasil = []
    for rings in daftar:
        a = b = float("inf")
        c = d = float("-inf")
        for x, y in rings[0] if rings else []:
            a, b, c, d = min(a, x), min(b, y), max(c, x), max(d, y)
        hasil.append(((a, b, c, d), rings))
    return hasil


def _baca_kecamatan() -> list[tuple[str, tuple]]:
    geo = json.loads(GEOJSON.read_text(encoding="utf-8"))
    return [(geo_key(f["properties"]["kecamatan"]), tuple(_poligon(f["geometry"]))) for f in geo["features"]]


def _in_ring(x: float, y: float, ring: Ring) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < ((xj - xi) * (y - yi)) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _in_poly(x: float, y: float, poly: tuple) -> bool:
    (a, b, c, d), rings = poly
    if x < a or x > c or y < b or y > d:
        return False
    if not _in_ring(x, y, rings[0]):
        return False
    return not any(_in_ring(x, y, r) for r in rings[1:])


def kecamatan_titik(polis: list[tuple[str, tuple]], lon: float, lat: float) -> str:
    for kunci, polys in polis:
        if any(_in_poly(lon, lat, p) for p in polys):
            return kunci
    return ""


# ── baca sumber ──────────────────────────────────────────────────────────────


def _rows(ch, sql: str) -> list[dict]:
    r = ch.query(sql)
    return [dict(zip(r.column_names, row, strict=True)) for row in r.result_rows]


def _angka(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) else None


def _koordinat(baris: dict, lat_k: str, lon_k: str) -> tuple[float | None, float | None]:
    """Angka koordinat; buang pasangan di luar batas bumi atau (0, 0)."""
    lat, lon = _angka(baris.get(lat_k)), _angka(baris.get(lon_k))
    if lat is None or lon is None:
        return None, None
    if abs(lat) > 90 or abs(lon) > 180 or (lat == 0 and lon == 0):
        return None, None
    return lat, lon


def _baris(
    cakupan: str,
    urut: int,
    id_: str,
    nama: str,
    kategori: str,
    kota: str,
    alamat: str,
    lat,
    lon,
    rating,
    polis,
    asli: dict,
) -> tuple:
    kec = kecamatan_titik(polis, lon, lat) if lat is not None and lon is not None else ""
    return (
        cakupan,
        urut,
        id_ or f"{cakupan}-{urut}",
        nama or "",
        kategori or "",
        kota or "",
        alamat or "",
        lat,
        lon,
        rating,
        kec,
        json.dumps(asli, ensure_ascii=False, default=str),
    )


def _kumpulkan(ch, polis) -> list[tuple]:
    baris: list[tuple] = []

    for i, r in enumerate(_rows(ch, "SELECT * FROM silver.ent_golf")):
        lat, lon = _koordinat(r, "lat", "lng")
        baris.append(
            _baris("golf", i, r.get("id") or "", r.get("name") or "", r.get("kind") or "",
                   r.get("city") or "", r.get("address") or r.get("area") or "", lat, lon,
                   None, polis, r)
        )

    for i, r in enumerate(_rows(ch, "SELECT * FROM silver.ent_souvenir")):
        lat, lon = _koordinat(r, "lat", "lng")
        baris.append(
            _baris("souvenir", i, r.get("id") or "", r.get("name") or "", r.get("category") or "",
                   r.get("city") or "", r.get("address") or "", lat, lon,
                   _angka(r.get("rating")), polis, r)
        )

    for i, r in enumerate(_rows(ch, "SELECT * FROM silver.ent_seni_venue")):
        lat, lon = _koordinat(r, "lat", "lon")
        # `budaya-<i>` = id titik yang dipakai peta `/spatial` (statis.ts).
        baris.append(
            _baris("seni", i, f"budaya-{i}", r.get("venue") or "", "budaya",
                   r.get("wilayah") or "", r.get("address") or "", lat, lon,
                   None, polis, r)
        )

    for i, r in enumerate(_rows(ch, "SELECT * FROM silver.atlas")):
        lat = lon = None
        koord = r.get("koordinat")
        if koord:
            bagian = str(koord).replace(" ", "").split(",")
            if len(bagian) == 2:
                lat, lon = _koordinat({"lat": bagian[0], "lon": bagian[1]}, "lat", "lon")
        baris.append(
            _baris("poi", i, f"poi-{i}", r.get("nama") or "", r.get("kategori") or "",
                   r.get("wilayah") or "", r.get("alamat") or "", lat, lon,
                   _angka(r.get("rating")), polis, r)
        )

    return baris


def bangun(ch) -> str:
    """Bangun `_staging.mart_atlas_spasial` lalu tukar atomik ke `gold`."""
    polis = _baca_kecamatan()
    baris = _kumpulkan(ch, polis)
    ch.command(ddl_staging(MART, kolom=KOLOM, order_by="cakupan, urut"))
    ch.insert(MART, baris, database=STAGING_DB, column_names=KOLOM_NAMA)
    return tukar_ke_gold(ch, MART)


__all__ = ["KOLOM", "MART", "bangun", "kecamatan_titik"]
