"""Publikasi mart Gold secara atomik: bangun di `_staging`, tukar ke `gold`.

Helper ini menggantikan pola lama `serving.<mart>_baru` yang membangun tabel
bayangan di database yang sama dengan tabel hidup. Dengan staging terpisah,
`gold.mart_*` hanya berubah pada satu pernyataan atomik:

    CREATE OR REPLACE TABLE _staging.mart_x (...) ENGINE = MergeTree ORDER BY (...);
    INSERT INTO _staging.mart_x SELECT ...;
    EXCHANGE TABLES gold.mart_x AND _staging.mart_x;   -- bila gold.mart_x ada
    RENAME TABLE _staging.mart_x TO gold.mart_x;       -- bila belum ada

Modul ini tidak menyentuh `serving.*`. Mart lama tetap dibangun berkas SQL
`clickhouse/sql/30-gold.sql` & `31-gold-more.sql` sampai Fase 1 memindahkannya.
Klien ClickHouse cukup punya `command()` dan `query()` (clickhouse-connect atau
palsu untuk uji).
"""

from __future__ import annotations

import re
from typing import Any

STAGING_DB = "_staging"
GOLD_DB = "gold"

# Nama mart/kolom tidak boleh membawa tanda kutip atau titik: semuanya masuk SQL
# tanpa parameter, jadi divalidasi ketat di sini.
_NAMA_RE = re.compile(r"^[a-z][a-z0-9_]*$")


class MartError(ValueError):
    """Argumen helper tidak sah; tidak ada perintah yang dikirim ke ClickHouse."""


def _cek_nama(nama: str, apa: str) -> str:
    if not isinstance(nama, str) or not _NAMA_RE.match(nama):
        raise MartError(f"{apa} {nama!r} harus [a-z][a-z0-9_]*")
    return nama


def _cek_fragmen(sql: str, apa: str) -> str:
    if not isinstance(sql, str) or not sql.strip():
        raise MartError(f"{apa} tidak boleh kosong")
    return sql.strip()


def ddl_staging(
    mart: str,
    *,
    kolom: str,
    order_by: str,
    engine: str = "MergeTree",
) -> str:
    """DDL `CREATE OR REPLACE TABLE _staging.<mart>` dari daftar kolom.

    `kolom` adalah isi tanda kurung, mis. "tahun UInt16, jumlah Float64".
    `CREATE OR REPLACE` membuat run ulang aman tanpa DROP manual.
    """
    _cek_nama(mart, "nama mart")
    _cek_fragmen(kolom, "daftar kolom")
    _cek_fragmen(order_by, "order_by")
    _cek_fragmen(engine, "engine")
    return (
        f"CREATE OR REPLACE TABLE {STAGING_DB}.{mart} (\n{kolom.strip()}\n)"
        f" ENGINE = {engine.strip()} ORDER BY ({order_by.strip()})"
    )


def sql_isi(mart: str, select: str) -> str:
    """Pernyataan isi staging dari query SELECT yang sudah teruji."""
    _cek_nama(mart, "nama mart")
    return f"INSERT INTO {STAGING_DB}.{mart}\n{_cek_fragmen(select, 'SELECT pengisi')}"


def ada_tabel(ch: Any, database: str, tabel: str) -> bool:
    """True bila tabel ada. Memakai `EXISTS TABLE`, bukan `system.*`."""
    _cek_nama(database, "nama database")
    _cek_nama(tabel, "nama tabel")
    return bool(ch.query(f"EXISTS TABLE {database}.{tabel}").result_rows[0][0])


def tukar_ke_gold(ch: Any, mart: str) -> str:
    """Tukar staging ke gold. Kembalikan "exchange" atau "rename"."""
    _cek_nama(mart, "nama mart")
    if ada_tabel(ch, GOLD_DB, mart):
        # Kedua tabel harus ada; EXCHANGE menukar nama & data secara atomik.
        ch.command(f"EXCHANGE TABLES {GOLD_DB}.{mart} AND {STAGING_DB}.{mart}")
        return "exchange"
    # Belum ada mart publikasi: pindahkan staging menjadi gold.
    ch.command(f"RENAME TABLE {STAGING_DB}.{mart} TO {GOLD_DB}.{mart}")
    return "rename"


def bangun_dan_tukar(
    ch: Any,
    mart: str,
    *,
    kolom: str,
    select: str,
    order_by: str,
    engine: str = "MergeTree",
) -> str:
    """Bangun `_staging.<mart>` lalu publikasikan ke `gold.<mart>`.

    Urutan: DDL → isi → tukar. Bila pengisian gagal, `gold.<mart>` tidak
    tersentuh sama sekali. Kembalikan mode tukar ("exchange" | "rename").
    """
    ch.command(ddl_staging(mart, kolom=kolom, order_by=order_by, engine=engine))
    ch.command(sql_isi(mart, select))
    return tukar_ke_gold(ch, mart)


__all__ = [
    "GOLD_DB",
    "STAGING_DB",
    "MartError",
    "ada_tabel",
    "bangun_dan_tukar",
    "ddl_staging",
    "sql_isi",
    "tukar_ke_gold",
]
