"""Katalog medallion: satu mart Gold yang menjawab "apa saja yang kita punya".

Fase 3 Medallion (`gold.mart_katalog_medallion`). Isinya satu baris per objek
data di lakehouse — Bronze, Silver SDI, Silver Core, dan Gold — lengkap dengan
domain bisnis, jumlah baris, kualitas, karantina, serta garis keturunan
(upstream/downstream) yang dihitung dari katalog ClickHouse dan definisi mart.

Kenapa dibangun pipeline, bukan dibaca aplikasi: akun `dispar_app` read-only dan
dilarang menyentuh `system.*`, jadi seluruh pembacaan `system.tables` /
`SHOW TABLES` dan `_silver_meta.*` terjadi di sini dengan akun `dispar`. App
hanya `SELECT` dari `gold.mart_katalog_medallion` (dan `_meta.v_katalog_medallion`).

Sumber tiap kolom:
  layer             bronze | silver_sdi | silver_core | gold
  namespace         bronze_sdi / bronze_file / bronze_sec / silver_sdi / silver / gold
  domain            `sources.toml` untuk tabel berkas & sekunder; kata kunci
                    nama/judul untuk tabel SDI & turunannya (lihat `domain_untuk`)
  jumlah_baris      riwayat `_silver_meta.rowcount_history` (Bronze), hitung
                    langsung untuk Gold, NULL bila tidak bermakna (view core)
  quality_*         vonis TERAKHIR per (tabel, cek) di `_silver_meta.quality`
  jumlah_karantina  `_silver_meta.karantina` (dihitung ulang tiap quality gate)
  upstream_tables   hasil parse SQL view (`create_table_query`) & SELECT mart
  downstream_marts  mart Gold yang (langsung) membaca objek tersebut
  dipakai_di_halaman halaman dispar.rantai.dev yang menyajikan mart itu

Publikasi memakai pola yang sama dengan mart lain: bangun `_staging`, lalu
`EXCHANGE`/`RENAME` ke `gold` (`transform/mart.py`), sehingga pembaca tidak
pernah melihat tabel setengah terisi.
"""

from __future__ import annotations

import os
import re
import sys
import tomllib
from typing import Any, Iterable

try:  # dimuat sebagai paket (Dagster: PYTHONPATH=/app)
    from .mart import ddl_staging, STAGING_DB, tukar_ke_gold
except ImportError:  # dimuat sebagai berkas lepas (uji / skrip manual)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from mart import STAGING_DB, ddl_staging, tukar_ke_gold  # type: ignore[no-redef]

__all__ = [
    "DOMAIN",
    "MART",
    "SUMBER_MART_KHUSUS",
    "bangun",
    "domain_untuk",
    "klien",
    "refs_sql",
    "siapkan_meta",
]

MART = "mart_katalog_medallion"
META_DB = "_meta"

# 11 domain baku — urutan & label sama dengan `dispar_ingest.sources.DOMAIN_BAKU`
# (Sheet 02_Domain_Map pada docs/medallion-blueprint-dispar.xlsx).
DOMAIN: tuple[str, ...] = (
    "01. Wisman (Mancanegara)",
    "02. Wisnus (Nusantara)",
    "03. DTW & Daya Tarik Wisata",
    "04. Akomodasi & Perhotelan",
    "05. Kuliner & F&B",
    "06. Event, MICE & Seni Pertunjukan",
    "07. Ekonomi Kreatif & PDRB",
    "08. SDM & Tenaga Kerja",
    "09. Wisata Ramah Muslim (GMTI)",
    "10. Indeks Global (GCI/GPCI) & Atlas",
    "11. Industri, Asosiasi & Tata Kelola",
)
DOMAIN_BAWAAN = DOMAIN[10]

# Kata kunci domain untuk objek yang tidak punya `domain` eksplisit di
# `sources.toml` (182 tabel SDI + turunannya). Diperiksa berurutan; yang pertama
# cocok menang. Ini pemetaan tampilan, bukan kebenaran substansi — kolom
# `domain_dasar` menandai baris mana yang berasal dari sumber eksplisit.
_KATA_KUNCI: tuple[tuple[str, tuple[str, ...]], ...] = (
    (DOMAIN[8], ("gmti", "ramah muslim", "halal", "masjid", "mushalla", "sertifikat halal")),
    (DOMAIN[9], ("gci", "gpci", "atlas", "indeks global", "kearney", "benchmark", "nightlife")),
    (DOMAIN[7], ("tenaga kerja", "sdm", "sertifikasi", "kompetensi", "peserta", "naker")),
    (DOMAIN[6], ("pdrb", "ekraf", "ekonomi kreatif", "subsektor", "hki", "usaha ekonomi")),
    (DOMAIN[5], ("event", "mice", "pertunjukan", "seni", "budaya", "festival", "konser")),
    (DOMAIN[4], ("restoran", "kuliner", "makanan", "minuman", "kafe", "kafe", "resto")),
    (DOMAIN[3], ("hotel", "akomodasi", "kamar", "bintang", "tamu", "menginap", "los")),
    (DOMAIN[2], ("dtw", "obyek wisata", "objek wisata", "destinasi", "ragunan", "kunjungan wisata")),
    (DOMAIN[1], ("wisnus", "nusantara", "perjalanan domestik")),
    (DOMAIN[0], ("wisman", "mancanegara", "pintu masuk", "kebangsaan", "bandara", "konektivitas")),
)

# Garis keturunan mart yang dibangun berkas Python (bukan dict MART), dibaca dari
# teks modulnya sendiri supaya tidak ada daftar manual yang cepat basi.
SUMBER_MART_KHUSUS: dict[str, str] = {
    "mart_atlas_spasial": "atlas_spasial.py",
    "mart_gci_gpci_readiness": "kesiapan.py",
}

# Halaman dispar.rantai.dev yang menyajikan tiap mart (dipakai UI Medallion).
HALAMAN: dict[str, tuple[str, ...]] = {
    "mart_wisman": ("/dashboard", "/dashboard/wisman"),
    "mart_wisman_pintu": ("/dashboard/wisman",),
    "mart_wisnus": ("/dashboard/wisnus",),
    "mart_kunjungan_dtw": ("/dashboard/kunjungan-dtw",),
    "mart_pdrb_ekraf": ("/dashboard/pdrb-ekraf",),
    "mart_target_rpjmd": ("/dashboard/pdrb-ekraf", "/pariwisata"),
    "mart_tenaga_kerja": ("/dashboard/tenaga-kerja",),
    "mart_sertifikasi_sdm": ("/dashboard/tenaga-kerja",),
    "mart_akomodasi": ("/katalog/hotel",),
    "mart_hotel_scraped": ("/scraped-hotels",),
    "mart_gmti": ("/gmti", "/spatial"),
    "mart_gmti_kecamatan": ("/gmti", "/spatial"),
    "mart_gmti_tipologi": ("/gmti",),
    "mart_gmti_capaian": ("/gmti",),
    "mart_kuliner": ("/gci/pariwisata/restoran-gci", "/direktori-restoran"),
    "mart_event_mice": ("/gci/pariwisata/pertunjukan-budaya", "/gci/pariwisata/seni-pertunjukan"),
    "mart_atlas_spasial": ("/gpci/lapangan-golf", "/gpci/toko-suvenir", "/spatial"),
    "mart_gci_gpci_readiness": ("/gci", "/gpci"),
    "mart_katalog_medallion": ("/medallion",),
}

_REF = re.compile(
    r"\b(?:FROM|JOIN)\s+(?:lake\.`([^`]+)`|`?([a-z_][a-z0-9_]*)`?\.`?([a-z0-9_]+)`?)",
    re.IGNORECASE,
)
_NAMA_SILVER = re.compile(r"\bsilver\.`?([a-z0-9_]+)`?", re.IGNORECASE)

KOLOM = """
    layer           LowCardinality(String),
    namespace       LowCardinality(String),
    nama_tabel      String,
    judul           String,
    domain          LowCardinality(String),
    domain_dasar    LowCardinality(String),
    jumlah_baris    Nullable(UInt64),
    terakhir_update Nullable(DateTime),
    quality_pass    UInt32,
    quality_warn    UInt32,
    quality_fail    UInt32,
    jumlah_karantina UInt64,
    upstream_tables  Array(String),
    downstream_marts Array(String),
    dipakai_di_halaman Array(String)"""

ORDER_BY = "layer, namespace, nama_tabel"


def klien():
    """Klien ClickHouse dari env CH_URL/CH_HOST (akun `dispar`, bukan `dispar_app`)."""
    from urllib.parse import urlparse

    import clickhouse_connect

    url = urlparse(os.environ.get("CH_URL", ""))
    host = url.hostname or os.environ.get("CH_HOST", "lake-clickhouse")
    port = url.port or int(os.environ.get("CH_PORT", "8123"))
    return clickhouse_connect.get_client(
        host=host,
        port=port,
        username=os.environ.get("CH_USER", "dispar"),
        password=os.environ.get("CH_PASSWORD", ""),
    )


# ── domain ───────────────────────────────────────────────────────────────────


def _sources_toml() -> dict[str, Any]:
    jalur = os.environ.get("SOURCES_TOML") or str(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sources.toml")
    )
    with open(jalur, "rb") as f:
        return tomllib.load(f)


def domain_tabel() -> dict[tuple[str, str], str]:
    """(namespace, tabel) → domain dari `sources.toml` (termasuk `tabel_lain`)."""
    out: dict[tuple[str, str], str] = {}
    for s in _sources_toml().get("sumber", []):
        ns = s.get("namespace")
        domain = s.get("domain")
        if not ns or domain not in DOMAIN:
            continue
        for t in [s["tabel"], *s.get("tabel_lain", [])] if s.get("tabel") else []:
            out[(ns, t)] = domain
    return out


def domain_untuk(nama: str, judul: str = "", eksplisit: str | None = None) -> tuple[str, str]:
    """(domain, dasar) untuk satu objek: eksplisit > kata kunci > bawaan."""
    if eksplisit in DOMAIN:
        return eksplisit, "sumber"
    teks = f"{nama} {judul}".lower().replace("_", " ")
    for domain, kunci in _KATA_KUNCI:
        if any(k in teks for k in kunci):
            return domain, "kata_kunci"
    return DOMAIN_BAWAAN, "bawaan"


# ── lineage ──────────────────────────────────────────────────────────────────


def refs_sql(sql: str) -> set[tuple[str, str]]:
    """Pasangan (database, tabel) yang dibaca satu pernyataan SQL.

    Cukup untuk SQL lakehouse (satu `FROM`/`JOIN` per tabel, tanpa CTE bernama
    yang menyerupai tabel). Subquery `FROM (` sengaja tidak cocok.
    """
    out: set[tuple[str, str]] = set()
    for m in _REF.finditer(sql or ""):
        if m.group(1):  # lake.`bronze_sdi.tabel`
            bagian = m.group(1).split(".", 1)
            if len(bagian) == 2:
                out.add((bagian[0], bagian[1]))
            continue
        out.add((m.group(2).lower(), m.group(3)))
    return out


def _polos(nama: str) -> str:
    """Nama tabel tanpa namespace: `bronze_file.golf` → `golf`."""
    return nama.rsplit(".", 1)[-1]


def _nama_ref(db: str, tabel: str) -> str:
    """Nama polos untuk katalog: tabel Bronze memakai `namespace.tabel`."""
    if db in ("lake", "bronze", ""):
        return tabel
    if db.startswith("bronze"):
        return f"{db}.{tabel}"
    return tabel


def _silver_refs(modul: str) -> set[str]:
    """Nama tabel `silver.*` yang disebut di berkas modul transform."""
    jalur = os.path.join(os.path.dirname(os.path.abspath(__file__)), modul)
    try:
        with open(jalur, encoding="utf-8") as f:
            return set(_NAMA_SILVER.findall(f.read()))
    except OSError:
        return set()


def lineage_mart() -> dict[str, set[str]]:
    """mart → nama objek hulu (polos), dari definisi mart di transform/."""
    try:
        from . import marts_p0, marts_p1
    except ImportError:  # pragma: no cover - jalur skrip lepas
        import marts_p0  # type: ignore[no-redef]
        import marts_p1  # type: ignore[no-redef]

    out: dict[str, set[str]] = {}
    for modul in (marts_p0, marts_p1):
        for nama, d in modul.MART.items():
            if not isinstance(d, dict):
                continue
            out[nama] = {_nama_ref(db, t) for db, t in refs_sql(d.get("select", ""))}
    for nama, berkas in SUMBER_MART_KHUSUS.items():
        out[nama] = _silver_refs(berkas)
    return out


# ── inventaris ───────────────────────────────────────────────────────────────


def _tabel(ch, db: str) -> list[str]:
    return [r[0] for r in ch.query(f"SHOW TABLES FROM {db}").result_rows]


def _view_sql(ch, db: str) -> dict[str, str]:
    rows = ch.query(
        f"SELECT name, create_table_query FROM system.tables WHERE database = {{db:String}}",
        {"db": db},
    ).result_rows
    return {r[0]: r[1] or "" for r in rows}


def _kualitas(ch) -> dict[str, dict[str, int]]:
    """Vonis terakhir per (tabel, cek) → {tabel: {pass, warn, fail}}."""
    rows = ch.query(
        """
        SELECT tabel, cek, argMax(verdict, dibuat_pada) AS verdict
        FROM _silver_meta.quality GROUP BY tabel, cek
        """
    ).result_rows
    out: dict[str, dict[str, int]] = {}
    for tabel, _cek, verdict in rows:
        hitung = out.setdefault(tabel, {"pass": 0, "warn": 0, "fail": 0})
        if verdict in hitung:
            hitung[verdict] += 1
    return out


def _karantina(ch) -> dict[str, int]:
    rows = ch.query(
        "SELECT tabel, sum(jumlah) FROM _silver_meta.karantina GROUP BY tabel"
    ).result_rows
    return {r[0]: int(r[1] or 0) for r in rows}


def _baris_terakhir(ch) -> dict[str, tuple[int, str]]:
    """tabel → (baris, terakhir_update) dari snapshot rowcount terakhir."""
    rows = ch.query(
        """
        SELECT tabel, argMax(baris, dibuat_pada) AS baris, max(dibuat_pada) AS terakhir
        FROM _silver_meta.rowcount_history GROUP BY tabel
        """
    ).result_rows
    return {r[0]: (int(r[1] or 0), r[2]) for r in rows}


def _katalog_judul(ch) -> dict[str, str]:
    """nama tabel → judul dataset dari katalog SDI (primer lalu sekunder)."""
    out: dict[str, str] = {}
    for sql in (
        "SELECT table_name, title FROM lake.`bronze_meta.dataset_catalog`",
        "SELECT table_name, title FROM lake.`bronze_meta_sec.dataset_catalog`",
    ):
        try:
            for tabel, judul in ch.query(sql).result_rows:
                if tabel and judul:
                    out.setdefault(tabel, judul)
        except Exception:  # noqa: BLE001 - katalog sekunder boleh belum ada
            continue
    return out


def _waktu(v: Any):
    """String/datetime → datetime (kolom `DateTime` ClickHouse), None bila kosong."""
    from datetime import datetime

    if v in (None, ""):
        return None
    if isinstance(v, datetime):
        return v
    try:
        return datetime.strptime(str(v)[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def _manusiawi(nama: str) -> str:
    return nama.replace("_", " ").strip().capitalize()


# ── penyusun baris ───────────────────────────────────────────────────────────


def susun(
    *,
    bronze: Iterable[str],
    silver_sdi: Iterable[str],
    silver: Iterable[str],
    gold: Iterable[str],
    view_sql: dict[str, dict[str, str]] | None = None,
    lineage: dict[str, set[str]] | None = None,
    domain_sumber: dict[tuple[str, str], str] | None = None,
    judul: dict[str, str] | None = None,
    kualitas: dict[str, dict[str, int]] | None = None,
    karantina: dict[str, int] | None = None,
    baris: dict[str, tuple[int, str]] | None = None,
    jumlah_gold: dict[str, int] | None = None,
    terakhir_gold: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Baris katalog dari inventaris yang sudah dikumpulkan (murni, tanpa I/O)."""
    view_sql = view_sql or {}
    lineage = lineage or {}
    domain_sumber = domain_sumber or {}
    judul = judul or {}
    kualitas = kualitas or {}
    karantina = karantina or {}
    baris = baris or {}
    jumlah_gold = jumlah_gold or {}
    terakhir_gold = terakhir_gold or {}

    silver_sdi = set(silver_sdi)
    silver_core = {t for t in silver if t not in silver_sdi}
    gold = list(gold)

    # sumber tiap objek Silver (dari definisi view). `hulu` memakai nama
    # berkualifikasi untuk ditampilkan; `hulu_polos` (tanpa namespace) dipakai
    # mencocokkan lintas lapis, karena nama tabel SDI sama di Bronze & Silver.
    hulu: dict[str, set[str]] = {}
    for db in ("silver_sdi", "silver"):
        for nama, sql in view_sql.get(db, {}).items():
            hulu[nama] = {_nama_ref(d, t) for d, t in refs_sql(sql)}
    hulu_polos = {k: {_polos(x) for x in v} for k, v in hulu.items()}

    # mart yang membaca tiap objek
    baca_mart: dict[str, list[str]] = {}
    for mart, refs in lineage.items():
        for ref in refs:
            baca_mart.setdefault(_polos(ref), []).append(mart)
    for daftar in baca_mart.values():
        daftar.sort()

    def _baris_hulu(nama: str) -> list[str]:
        return sorted(hulu.get(nama, set()))

    def _hilir(nama: str) -> list[str]:
        """Mart yang membaca objek ini, langsung maupun lewat satu view Silver."""
        out = set(baca_mart.get(nama, []))
        for perantara, refs in hulu_polos.items():
            if nama in refs:
                out.update(baca_mart.get(perantara, []))
        return sorted(out)

    hasil: list[dict[str, Any]] = []

    def _tambah(
        layer: str, namespace: str, nama: str, *, jml, akhir, hulu_nama, hilir, halaman,
        kunci_sumber: tuple[str, str] | None = None,
    ):
        eksplisit = domain_sumber.get(kunci_sumber or (namespace, nama))
        d, dasar = domain_untuk(nama, judul.get(nama, ""), eksplisit)
        q = kualitas.get(nama, {})
        hasil.append(
            {
                "layer": layer,
                "namespace": namespace,
                "nama_tabel": nama,
                "judul": judul.get(nama) or _manusiawi(nama),
                "domain": d,
                "domain_dasar": dasar,
                "jumlah_baris": jml,
                "terakhir_update": akhir,
                "quality_pass": int(q.get("pass", 0)),
                "quality_warn": int(q.get("warn", 0)),
                "quality_fail": int(q.get("fail", 0)),
                "jumlah_karantina": int(karantina.get(nama, 0)),
                "upstream_tables": hulu_nama,
                "downstream_marts": hilir,
                "dipakai_di_halaman": halaman,
            }
        )

    for ns_tbl in sorted(set(bronze)):
        ns, _, tbl = ns_tbl.partition(".")
        jml, akhir = baris.get(tbl, (None, None))
        _tambah(
            "bronze", ns or "bronze", ns_tbl,
            jml=jml, akhir=akhir, hulu_nama=[], hilir=_hilir(tbl), halaman=[],
            kunci_sumber=(ns, tbl),
        )

    for tbl in sorted(silver_sdi):
        jml, akhir = baris.get(tbl, (None, None))
        _tambah(
            "silver_sdi", "silver_sdi", tbl,
            jml=jml, akhir=akhir, hulu_nama=_baris_hulu(tbl), hilir=_hilir(tbl), halaman=[],
        )

    for tbl in sorted(silver_core):
        _tambah(
            "silver_core", "silver", tbl,
            jml=None, akhir=None, hulu_nama=_baris_hulu(tbl), hilir=_hilir(tbl), halaman=[],
        )

    for mart in sorted(gold):
        _tambah(
            "gold", "gold", mart,
            jml=jumlah_gold.get(mart), akhir=terakhir_gold.get(mart),
            hulu_nama=sorted(lineage.get(mart, set())), hilir=[],
            halaman=sorted(HALAMAN.get(mart, ())),
        )

    return hasil


def kumpulkan(ch) -> list[dict[str, Any]]:
    """Inventaris + metadata dari ClickHouse, lalu `susun`."""
    # `bronze_meta*` = tabel metadata pipeline (kolom Int64), bukan data.
    bronze = [
        n for n in _tabel(ch, "lake")
        if n.startswith("bronze_") and not n.startswith("bronze_meta")
    ]
    silver_sdi = _tabel(ch, "silver_sdi")
    silver = _tabel(ch, "silver")
    gold = _tabel(ch, "gold")

    view_sql = {"silver_sdi": _view_sql(ch, "silver_sdi"), "silver": _view_sql(ch, "silver")}

    jumlah_gold: dict[str, int] = {}
    terakhir_gold: dict[str, str] = {}
    for mart in gold:
        jumlah_gold[mart] = int(ch.query(f"SELECT count() FROM gold.`{mart}`").result_rows[0][0])
        r = ch.query(
            "SELECT toString(max(metadata_modification_time)) FROM system.tables "
            "WHERE database = 'gold' AND name = {nama:String}",
            {"nama": mart},
        ).result_rows
        terakhir_gold[mart] = (r[0][0] if r else "") or ""

    return susun(
        bronze=bronze,
        silver_sdi=silver_sdi,
        silver=silver,
        gold=gold,
        view_sql=view_sql,
        lineage=lineage_mart(),
        domain_sumber=domain_tabel(),
        judul=_katalog_judul(ch),
        kualitas=_kualitas(ch),
        karantina=_karantina(ch),
        baris=_baris_terakhir(ch),
        jumlah_gold=jumlah_gold,
        terakhir_gold=terakhir_gold,
    )


# ── publikasi ────────────────────────────────────────────────────────────────


def siapkan_meta(ch) -> str:
    """Buat `_meta` + view tata kelola (salinan baca dari `_silver_meta`).

    Data lama tidak dipindahkan: `_silver_meta` tetap rumah aslinya, `_meta.*`
    hanya pintu baca yang boleh diberikan ke akun aplikasi (RBAC Fase 3.4).
    """
    ch.command(f"CREATE DATABASE IF NOT EXISTS {META_DB}")
    for nama, sumber in (
        ("v_quality", "_silver_meta.quality"),
        ("v_karantina", "_silver_meta.karantina"),
        ("v_rowcount", "_silver_meta.rowcount_history"),
        ("v_kolom_tipe", "_silver_meta.kolom_tipe"),
    ):
        ch.command(f"CREATE OR REPLACE VIEW {META_DB}.{nama} AS SELECT * FROM {sumber}")
    return f"_{META_DB}: 4 view tata kelola"


def bangun(ch) -> str:
    """Bangun & publikasikan `gold.mart_katalog_medallion`; segarkan view `_meta`."""
    siapkan_meta(ch)
    rows = kumpulkan(ch)
    ch.command(ddl_staging(MART, kolom=KOLOM, order_by=ORDER_BY))
    kolom = [
        "layer", "namespace", "nama_tabel", "judul", "domain", "domain_dasar",
        "jumlah_baris", "terakhir_update", "quality_pass", "quality_warn", "quality_fail",
        "jumlah_karantina", "upstream_tables", "downstream_marts", "dipakai_di_halaman",
    ]
    data = [
        [
            r["layer"], r["namespace"], r["nama_tabel"], r["judul"], r["domain"], r["domain_dasar"],
            r["jumlah_baris"], _waktu(r["terakhir_update"]), r["quality_pass"], r["quality_warn"],
            r["quality_fail"], r["jumlah_karantina"], r["upstream_tables"], r["downstream_marts"],
            r["dipakai_di_halaman"],
        ]
        for r in rows
    ]
    if data:
        ch.insert(f"{STAGING_DB}.{MART}", data, column_names=kolom)
    mode = tukar_ke_gold(ch, MART)
    ch.command(
        f"CREATE OR REPLACE VIEW {META_DB}.v_katalog_medallion AS "
        f"SELECT * FROM gold.{MART}"
    )
    print(f"{MART}: {len(rows)} baris ({mode})", flush=True)
    return mode


def _main() -> int:
    bangun(klien())
    return 0


if __name__ == "__main__":
    sys.exit(_main())
