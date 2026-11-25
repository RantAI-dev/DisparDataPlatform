"""Bacaan baris Gold (`gold.mart_*`) untuk Data API.

Data API tidak boleh lagi membaca Bronze: seluruh endpoint mengambil baris dari
mart Gold. Bentuk respons REST dikunci `openapi.yaml` (termasuk `meta.source`
berisi `lake.bronze_file.*`), jadi modul ini menjadi satu-satunya tempat yang
menerjemahkan kolom mart Gold → nama kolom lama yang dipakai `logika.py`/
`service.py`. Logika fitur tidak berubah; yang berubah hanya sumber baris.

Kunci `MART` = nama tabel Bronze yang dulu dibaca (`lake.baris_bronze(k, nama)`),
sehingga pemanggil lama cukup berganti nama fungsi. Kolom hasil mengikuti tipe
mart (teks, angka, atau `None`) dan urutannya `urut` — urutan baris sumber, bukan
urutan acak MergeTree.

Teks SQL-nya ada di `shared/queries.py` (aturan SPEC §3.2: SQL hanya di sana).
"""

from __future__ import annotations

from dataclasses import dataclass

from . import queries
from .konteks import Konteks


@dataclass(frozen=True)
class Mart:
    """Satu tabel Gold yang menyajikan bentuk baris lama."""

    tabel: str
    # (kolom mart, nama kolom lama)
    kolom: tuple[tuple[str, str], ...]
    saring: str = ""
    urut: str = "urut"


MART: dict[str, Mart] = {
    # ── GMTI (2.1.5) ────────────────────────────────────────────────────────
    "gmti_ibadah": Mart(
        "mart_gmti",
        (
            ("id", "id"),
            ("nama", "name"),
            ("jenis", "jenis"),
            ("tipologi", "tipologi"),
            ("kota", "kota"),
            ("kecamatan", "kecamatan"),
            ("alamat", "address"),
            ("lat", "lat"),
            ("lon", "lon"),
        ),
        saring="kategori = 'ibadah'",
    ),
    "gmti_tempat": Mart(
        "mart_gmti",
        (
            ("id", "id"),
            ("nama", "name"),
            ("pilar", "pillar"),
            ("jenis", "kind"),
            ("dataset", "dataset"),
            ("href", "href"),
            ("alamat", "address"),
            ("kota", "city"),
            ("kecamatan", "district"),
            ("lat", "lat"),
            ("lon", "lon"),
            ("sertifikat", "cert"),
            ("catatan", "note"),
        ),
        saring="kategori = 'tempat'",
    ),
    "gmti_kecamatan": Mart(
        "mart_gmti_kecamatan",
        (
            ("kecamatan", "kecamatan"),
            ("kota", "kota"),
            ("geo_key", "geokey"),
            ("masjid", "masjid"),
            ("mushalla", "mushalla"),
            ("total", "total"),
        ),
    ),
    "gmti_tipologi": Mart(
        "mart_gmti_tipologi",
        (
            ("tipologi", "tipologi"),
            ("jenis", "jenis"),
            ("jumlah", "count"),
        ),
    ),
    "gmti_capaian": Mart(
        "mart_gmti_capaian",
        (
            ("nama", "nama"),
            ("pemberi", "pemberi"),
            ("tahun", "tahun"),
            ("tingkat", "tingkat"),
            ("deskripsi", "deskripsi"),
        ),
    ),
}

__all__ = ["MART", "Mart", "baris", "jumlah"]


def _mart(nama: str) -> Mart:
    if nama not in MART:
        raise KeyError(f"tabel tanpa mart Gold: {nama!r}")
    return MART[nama]


def baris(k: Konteks, nama: str) -> list[dict]:
    """Seluruh baris satu mart dalam bentuk kolom lama (urutan sumber)."""
    m = _mart(nama)
    return k.q(queries.baris_mart(m.tabel, m.kolom, m.saring, m.urut))


def jumlah(k: Konteks, nama: str) -> int:
    """Jumlah baris satu mart (pengganti `count()` Bronze untuk katalog)."""
    m = _mart(nama)
    return int(k.q(queries.jumlah_mart(m.tabel, m.saring))[0]["c"])
