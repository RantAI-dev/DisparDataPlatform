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
    urut: tuple[str, ...] = ("urut",)


MART: dict[str, Mart] = {
    # ── Akomodasi (2.1.1) ───────────────────────────────────────────────────
    "hotel_registri": Mart(
        "mart_akomodasi",
        (
            ("nama", "nama"),
            ("jenis_usaha", "jenis_usaha"),
            ("golongan", "golongan"),
            ("kamar", "kamar"),
            ("alamat", "alamat"),
            ("wilayah", "wilayah"),
            ("periode", "periode"),
        ),
        saring="cakupan = 'registri'",
    ),
    "hotel_tpk": Mart(
        "mart_akomodasi",
        (
            ("periode", "periode"),
            ("bintang", "bintang"),
            ("nilai", "nilai"),
        ),
        saring="cakupan = 'tpk'",
    ),
    "hotel_los": Mart(
        "mart_akomodasi",
        (
            ("periode", "periode"),
            ("bintang", "bintang"),
            ("tamu", "tamu"),
            ("nilai", "nilai"),
        ),
        saring="cakupan = 'los'",
    ),
    "booking_hotel_2026_09_15": Mart(
        "mart_hotel_scraped",
        (
            ("hotel_id", "hotel_id"),
            ("hotel_name", "hotel_name"),
            ("hotel_url", "hotel_url"),
            ("address", "address"),
            ("city", "city"),
            ("country", "country"),
            ("latitude", "latitude"),
            ("longitude", "longitude"),
            ("distance_km", "distance_km"),
            ("star_rating", "star_rating"),
            ("review_score", "review_score"),
            ("review_label", "review_label"),
            ("review_count", "review_count"),
            ("price_idr", "price_idr"),
            ("price_currency", "price_currency"),
            ("price_raw", "price_raw"),
            ("rooms_left", "rooms_left"),
            ("total_room_types", "total_room_types"),
            ("is_available", "is_available"),
            ("room_types_json", "room_types_json"),
            ("checkin", "checkin"),
            ("checkout", "checkout"),
            ("adults", "adults"),
            ("scraped_at", "scraped_at"),
            ("source", "source"),
        ),
    ),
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
    # ── Target RPJMD (Fase 1.4) ─────────────────────────────────────────────
    # Dipakai halaman pariwisata (`target tahunan wisman`) dan indikator; dulu
    # dibaca langsung dari `bronze_file.target_wisman`.
    "target_wisman": Mart(
        "mart_target_rpjmd",
        (
            ("tahun", "tahun"),
            ("target", "target_wisman"),
        ),
        saring="indikator = 'wisman'",
        urut=("tahun",),
    ),
    # ── Event & seni (Fase 2.1.4) ───────────────────────────────────────────
    # `seni-venues.json` & `JAKARTA_APPEARANCES` dibaca halaman indikator seni.
    "seni_venue": Mart(
        "mart_event_mice",
        (
            ("nama", "venue"),
            ("kota", "wilayah"),
            ("alamat", "address"),
            ("lat", "lat"),
            ("lon", "lon"),
            ("events", "events"),
            ("artists", "artists"),
            ("event_count", "eventcount"),
            ("gold", "gold"),
        ),
        saring="cakupan = 'seni_venue'",
    ),
    "artis_tampil_jakarta": Mart(
        "mart_event_mice",
        (
            ("nama", "artist"),
            ("years", "years"),
            ("venue", "venue"),
            ("sumber", "source"),
        ),
        saring="cakupan = 'artis_tampil'",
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
