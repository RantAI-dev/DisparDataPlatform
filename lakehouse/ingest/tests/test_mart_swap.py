"""Uji helper publikasi mart atomik (lakehouse/transform/mart.py).

Tidak butuh ClickHouse: klien palsu mencatat perintah dan menjawab `EXISTS TABLE`.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("mart_transform", ROOT / "transform/mart.py")
mart = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(mart)


class Client:
    def __init__(self, gold_ada: bool = False) -> None:
        self.commands: list[str] = []
        self.gold_ada = gold_ada

    def query(self, sql: str):
        if sql == "EXISTS TABLE gold.mart_uji":
            return SimpleNamespace(result_rows=[(1 if self.gold_ada else 0,)])
        raise AssertionError(f"query tak terduga: {sql}")

    def command(self, sql: str, **kwargs) -> None:
        self.commands.append(sql)
        if sql.startswith("RENAME TABLE _staging.mart_uji TO gold.mart_uji"):
            self.gold_ada = True


def _bangun(ch: Client) -> str:
    return mart.bangun_dan_tukar(
        ch,
        "mart_uji",
        kolom="tahun UInt16, jumlah Float64",
        select="SELECT tahun, jumlah FROM silver.fct_uji",
        order_by="tahun",
    )


def test_gold_belum_ada_dipindah_dengan_rename():
    ch = Client(gold_ada=False)
    assert _bangun(ch) == "rename"
    assert ch.commands[0].startswith("CREATE OR REPLACE TABLE _staging.mart_uji (")
    assert ch.commands[1] == "INSERT INTO _staging.mart_uji\nSELECT tahun, jumlah FROM silver.fct_uji"
    assert ch.commands[2] == "RENAME TABLE _staging.mart_uji TO gold.mart_uji"
    assert not any("serving" in sql or "DROP" in sql.upper() for sql in ch.commands)


def test_gold_sudah_ada_ditukar_atomik():
    ch = Client(gold_ada=True)
    assert _bangun(ch) == "exchange"
    assert ch.commands[-1] == "EXCHANGE TABLES gold.mart_uji AND _staging.mart_uji"
    assert sum(sql.startswith("EXCHANGE TABLES") for sql in ch.commands) == 1


def test_run_ulang_memakai_exchange_setelah_rename():
    ch = Client(gold_ada=False)
    assert _bangun(ch) == "rename"
    assert _bangun(ch) == "exchange"
    assert ch.commands[-1] == "EXCHANGE TABLES gold.mart_uji AND _staging.mart_uji"


@pytest.mark.parametrize("nama", ["Mart_Uji", "mart-uji", "", "gold.mart_uji", "mart`x"])
def test_nama_mart_tidak_aman_ditolak_tanpa_perintah(nama):
    ch = Client()
    with pytest.raises(mart.MartError):
        mart.bangun_dan_tukar(
            ch,
            nama,
            kolom="tahun UInt16",
            select="SELECT 1",
            order_by="tahun",
        )
    assert ch.commands == []


def test_select_dan_kolom_kosong_ditolak():
    ch = Client()
    with pytest.raises(mart.MartError):
        mart.bangun_dan_tukar(ch, "mart_uji", kolom="", select="SELECT 1", order_by="tahun")
    assert ch.commands == []

    # DDL staging boleh jalan, tetapi SELECT kosong tidak boleh mengisi/menukar.
    with pytest.raises(mart.MartError):
        mart.bangun_dan_tukar(ch, "mart_uji", kolom="tahun UInt16", select="  ", order_by="tahun")
    assert not any(sql.startswith("INSERT") for sql in ch.commands)
    assert not any("gold.mart_uji" in sql for sql in ch.commands)


def test_berkas_schema_hanya_membuat_database():
    """Fase 0 di produksi: berkas schema tidak boleh berisi DROP/ALTER/EXCHANGE."""
    teks = (ROOT / "clickhouse/sql/05-schema-target.sql").read_text(encoding="utf-8")
    perintah = [
        baris.strip()
        for baris in teks.splitlines()
        if baris.strip() and not baris.lstrip().startswith("--")
    ]
    assert perintah, "berkas schema tidak boleh kosong"
    for sql in perintah:
        assert sql.startswith("CREATE DATABASE IF NOT EXISTS "), sql
        assert sql.endswith(";"), sql
    database = {sql.split()[-1].rstrip(";") for sql in perintah}
    assert database == {"_staging", "_meta", "silver_sdi", "gold"}
