"""Uji katalog medallion (`lakehouse/transform/katalog.py`) tanpa ClickHouse.

Yang diuji adalah kontrak penyusun katalog:
  1. lineage SQL/definisi mart terbaca benar (upstream & downstream);
  2. domain diambil dari `sources.toml` bila ada, sisanya kata kunci/bawaan;
  3. empat lapis (bronze, silver_sdi, silver_core, gold) menghasilkan satu
     baris per objek, dengan kualitas/karantina per tabel;
  4. katalog selalu dibangun lewat `_staging` lalu ditukar (tidak menulis gold
     secara langsung).
"""

from __future__ import annotations

import inspect
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO = ROOT.parent
sys.path.insert(0, str(REPO))

from lakehouse.transform import katalog  # noqa: E402


def test_refs_sql_membaca_from_join_dan_kualifikasi():
    sql = """
    SELECT a.x FROM silver.wisman AS a
    LEFT JOIN silver.dim_negara AS d ON d.kode = a.kode
    INNER JOIN lake.`bronze_sdi.data_wisman` AS b ON b.k = a.k
    """
    assert katalog.refs_sql(sql) == {
        ("silver", "wisman"),
        ("silver", "dim_negara"),
        ("bronze_sdi", "data_wisman"),
    }


def test_refs_sql_mengabaikan_subquery():
    assert katalog.refs_sql("SELECT * FROM (SELECT 1) AS x") == set()


def test_nama_ref_bronze_memakai_namespace():
    assert katalog._nama_ref("lake", "bronze_file.golf") == "bronze_file.golf"
    assert katalog._nama_ref("silver", "wisman") == "wisman"
    assert katalog._nama_ref("bronze_sec", "foo") == "bronze_sec.foo"


def test_domain_eksplisit_menang():
    domain, dasar = katalog.domain_untuk("golf", "Lapangan Golf", katalog.DOMAIN[5])
    assert (domain, dasar) == (katalog.DOMAIN[5], "sumber")


def test_domain_kata_kunci():
    assert katalog.domain_untuk("data_hotel_dan_kamar")[0] == katalog.DOMAIN[3]
    assert katalog.domain_untuk("jumlah_restoran_per_kelurahan")[0] == katalog.DOMAIN[4]
    assert katalog.domain_untuk("tenaga_kerja_ekraf")[0] == katalog.DOMAIN[7]
    assert katalog.domain_untuk("kunjungan_31_dtw")[0] == katalog.DOMAIN[2]
    assert katalog.domain_untuk("bandara_ramah_muslim")[0] == katalog.DOMAIN[8]


def test_domain_bawaan_bila_tidak_cocok():
    assert katalog.domain_untuk("tabel_tanpa_petunjuk") == (katalog.DOMAIN[10], "bawaan")


def test_lineage_mart_dari_definisi():
    lineage = katalog.lineage_mart()
    assert "wisman" in lineage["mart_wisman"]
    assert "dim_subsektor_ekraf" in lineage["mart_pdrb_ekraf"]
    # mart yang dibangun berkas khusus memakai sumber dari teks berkasnya
    assert "ent_golf" in lineage["mart_atlas_spasial"]
    assert "gci_gpci_indicators" in lineage["mart_gci_gpci_readiness"]


def test_susun_menghasilkan_empat_lapis_dan_hilir():
    rows = katalog.susun(
        bronze=["bronze_file.golf", "bronze_sdi.data_hotel"],
        silver_sdi=["data_hotel", "golf"],
        silver=["data_hotel", "golf", "ent_golf", "dim_bulan", "wisman"],
        gold=["mart_atlas_spasial", "mart_wisman"],
        view_sql={
            "silver_sdi": {
                "data_hotel": "CREATE VIEW x AS SELECT * FROM lake.`bronze_sdi.data_hotel`",
                "golf": "CREATE VIEW y AS SELECT * FROM lake.`bronze_file.golf`",
            },
            "silver": {
                "ent_golf": "CREATE VIEW z AS SELECT * FROM silver.golf",
                "wisman": "CREATE VIEW w AS SELECT * FROM lake.`bronze_sdi.data_hotel`",
            },
        },
        lineage={
            "mart_atlas_spasial": {"ent_golf"},
            "mart_wisman": {"wisman"},
        },
        domain_sumber={("bronze_file", "golf"): katalog.DOMAIN[9]},
        judul={"golf": "Lapangan Golf"},
        kualitas={"golf": {"pass": 2, "warn": 1, "fail": 0}},
        karantina={"golf": 7},
        baris={"data_hotel": (10, "2026-11-25 02:00:00"), "golf": (14, "2026-11-25 02:00:00")},
        jumlah_gold={"mart_wisman": 100, "mart_atlas_spasial": 20},
        terakhir_gold={"mart_wisman": "2026-11-25 06:00:00", "mart_atlas_spasial": "2026-11-25 06:00:00"},
    )

    per = {(r["layer"], r["nama_tabel"]): r for r in rows}
    assert len(rows) == 2 + 2 + 3 + 2

    # Bronze: domain eksplisit dari sources.toml, hilir lewat view Silver.
    golf_bronze = per[("bronze", "bronze_file.golf")]
    assert golf_bronze["domain"] == katalog.DOMAIN[9]
    assert golf_bronze["domain_dasar"] == "sumber"
    assert golf_bronze["downstream_marts"] == ["mart_atlas_spasial"]
    assert golf_bronze["jumlah_baris"] == 14

    # Silver SDI: kualitas/karantina & hulu Bronze terbaca.
    golf_sdi = per[("silver_sdi", "golf")]
    assert golf_sdi["upstream_tables"] == ["bronze_file.golf"]
    assert (golf_sdi["quality_pass"], golf_sdi["quality_warn"], golf_sdi["quality_fail"]) == (2, 1, 0)
    assert golf_sdi["jumlah_karantina"] == 7
    assert golf_sdi["judul"] == "Lapangan Golf"

    # Silver Core: hanya objek silver yang tidak ada di silver_sdi.
    assert ("silver_core", "ent_golf") in per
    assert ("silver_core", "data_hotel") not in per
    assert per[("silver_core", "dim_bulan")]["downstream_marts"] == []

    # Gold: hulu + halaman.
    wisman = per[("gold", "mart_wisman")]
    assert wisman["upstream_tables"] == ["wisman"]
    assert wisman["dipakai_di_halaman"] == ["/dashboard", "/dashboard/wisman"]
    assert wisman["jumlah_baris"] == 100


def test_bangun_memakai_staging_dan_tukar():
    """Katalog tidak boleh menulis `gold` langsung: harus ddl staging + tukar."""
    sumber = inspect.getsource(katalog.bangun)
    assert "ddl_staging(" in sumber
    assert "tukar_ke_gold(" in sumber
    assert "INSERT INTO gold." not in sumber
