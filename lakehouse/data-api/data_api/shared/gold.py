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

import json
import re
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
    # True = baris diambil dari kolom `detail` (JSON baris sumber apa adanya)
    # untuk mart gabungan yang konsumennya butuh seluruh kolom asli.
    detail: bool = False


MART: dict[str, Mart] = {
    # ── Kuliner (2.1.3) ─────────────────────────────────────────────────────
    # Delapan tabel sumber halaman restoran. Nama kunci = nama tabel Bronze lama
    # supaya `atlas_gabungan` (port `lib/gci.ts` & `lib/restaurants.ts`) tidak
    # berubah; `urut` = urutan berkas sumber (dibutuhkan dedup stabil).
    "gci_venue_kurasi": Mart(
        "mart_kuliner",
        (
            ("id", "id"),
            ("name", "name"),
            ("cuisine", "cuisine"),
            ("area", "area"),
            ("address", "address"),
            ("city", "city"),
            ("hotel", "hotel"),
            ("tier", "tier"),
            ("rating", "rating"),
            ("review_count", "reviewcount"),
            ("rating_source", "ratingsource"),
            ("place_id", "placeid"),
            ("price_level", "pricelevel"),
            ("price_source", "pricesource"),
            ("needs_verify", "needsverify"),
        ),
        saring="cakupan = 'gci_kurasi'",
    ),
    "gci_venue_osm": Mart(
        "mart_kuliner",
        (
            ("id", "id"),
            ("name", "name"),
            ("cuisine", "cuisine"),
            ("area", "area"),
            ("address", "address"),
            ("city", "city"),
            ("hotel", "hotel"),
            ("tier", "tier"),
            ("lat", "lat"),
            ("lng", "lng"),
            ("osm_id", "osmid"),
        ),
        saring="cakupan = 'gci_osm'",
    ),
    "gci_venue_rating": Mart(
        "mart_kuliner",
        (
            ("id", "id"),
            ("found", "found"),
            ("place_id", "placeid"),
            ("rating", "rating"),
            ("review_count", "reviewcount"),
            ("source", "source"),
        ),
        saring="cakupan = 'gci_rating'",
    ),
    "gci_venue_alamat": Mart(
        "mart_kuliner",
        (
            ("id", "id"),
            ("address", "address"),
            ("found", "found"),
        ),
        saring="cakupan = 'gci_alamat'",
    ),
    "gci_venue_harga": Mart(
        "mart_kuliner",
        (
            ("id", "id"),
            ("price_level", "pricelevel"),
            ("source", "source"),
            ("found", "found"),
        ),
        saring="cakupan = 'gci_harga'",
    ),
    "gci_resto_hotel": Mart(
        "mart_kuliner",
        (
            ("id", "id"),
            ("name", "name"),
            ("source", "source"),
        ),
        saring="cakupan = 'gci_resto_hotel'",
    ),
    "restoran_kurasi": Mart(
        "mart_kuliner",
        (
            ("id", "id"),
            ("name", "name"),
            ("cuisine", "cuisine"),
            ("category", "category"),
            ("area", "area"),
            ("city", "city"),
            ("address", "address"),
            ("price_range", "pricerange"),
            ("price_note", "pricenote"),
            ("rating", "rating"),
            ("review_count", "reviewcount"),
            ("rating_source", "ratingsource"),
            ("highlights", "highlights"),
            ("description", "description"),
            ("sources", "sources"),
            ("source", "source"),
            ("lat", "lat"),
            ("lng", "lng"),
        ),
        saring="cakupan = 'direktori_kurasi'",
    ),
    "restoran_osm": Mart(
        "mart_kuliner",
        (
            ("id", "id"),
            ("name", "name"),
            ("cuisine", "cuisine"),
            ("category", "category"),
            ("area", "area"),
            ("city", "city"),
            ("address", "address"),
            ("lat", "lat"),
            ("lng", "lng"),
            ("osm_id", "osmid"),
            ("phone", "phone"),
            ("website", "website"),
        ),
        saring="cakupan = 'direktori_osm'",
    ),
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
    # ── Event & seni (2.1.4) ────────────────────────────────────────────────
    "event_pertunjukan": Mart(
        "mart_event_mice",
        (
            ("id", "id"),
            ("nama", "name"),
            ("kategori", "category"),
            ("tanggal", "date"),
            ("venue", "venue"),
            ("penyelenggara", "organizer"),
            ("jenis", "type"),
            ("pengunjung", "visitors"),
            ("catatan", "note"),
            ("sumber", "source"),
        ),
        saring="cakupan = 'pertunjukan'",
    ),
    # ── Atlas & spasial (2.1.6) ─────────────────────────────────────────────
    # `area` dan `address` sama-sama dipetakan ke `alamat` karena pemanggil
    # memakai `address ?? area` (kolom area terpisah tidak disimpan).
    "golf": Mart("mart_atlas_spasial", (), saring="cakupan = 'golf'", detail=True),
    "souvenir": Mart("mart_atlas_spasial", (), saring="cakupan = 'souvenir'", detail=True),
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
    if m.detail:
        return [json.loads(r["detail"]) for r in k.q(queries.detail_mart(m.tabel, m.saring, m.urut))]
    return k.q(queries.baris_mart(m.tabel, m.kolom, m.saring, m.urut))


def jumlah(k: Konteks, nama: str, cakupan: str | None = None) -> int:
    """Jumlah baris satu mart (pengganti `count()` Bronze untuk katalog).

    `cakupan` menambahkan saringan `cakupan = '<nilai>'` untuk mart gabungan
    (mis. `mart_event_mice/pertunjukan`).
    """
    if nama.startswith("mart_"):
        if cakupan is not None and not re.fullmatch(r"[a-z_]+", cakupan):
            raise ValueError(f"cakupan tidak sah: {cakupan!r}")
        tabel = nama
        saring = f"cakupan = '{cakupan}'" if cakupan else ""
    else:
        m = _mart(nama)
        tabel, saring = m.tabel, (f"cakupan = '{cakupan}'" if cakupan else m.saring)
    return int(k.q(queries.jumlah_mart(tabel, saring))[0]["c"])
