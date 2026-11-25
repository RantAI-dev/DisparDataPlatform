"""Uji definisi mart Gold P0 (lakehouse/transform/marts_p0.py).

Tidak butuh ClickHouse: yang diuji adalah kontrak berkasnya —
  1. setiap SELECT hanya membaca Silver (`silver.*`), tidak pernah Bronze,
     `lake.*`, `serving.*`, atau `_staging`;
  2. setiap mart punya kolom + ORDER BY + SELECT yang tidak kosong dan
     jumlah kolom DDL-nya masuk akal;
  3. publikasi memakai pola `_staging` → `gold` (CREATE/INSERT/EXCHANGE/RENAME),
     tidak pernah menyentuh `serving` dan tidak pernah DROP;
  4. berkas SQL dimensi Fase 1 tidak menimpa dimensi lama yang masih dipakai.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REPO = ROOT.parent
sys.path.insert(0, str(REPO))

from lakehouse.transform import marts_p0  # noqa: E402

SQL_DIM = ROOT / "clickhouse/sql/25-dim-fase1.sql"
# Tabel yang tidak boleh dibaca mart Gold: Bronze mentah, katalog Iceberg, mart
# lama, dan staging. Mart dibangun dari Silver supaya bisa dibangun ulang penuh.
DILARANG = ("bronze", "lake.", "serving.", "_staging.", "silver_sdi.")


@pytest.mark.parametrize("nama", marts_p0.URUTAN)
def test_select_hanya_membaca_silver(nama):
    select = marts_p0.MART[nama]["select"]
    for terlarang in DILARANG:
        assert terlarang not in select, f"{nama} membaca {terlarang}"
    assert "silver." in select, f"{nama} tidak membaca Silver sama sekali"


@pytest.mark.parametrize("nama", marts_p0.URUTAN)
def test_definisi_lengkap(nama):
    d = marts_p0.MART[nama]
    assert set(d) == {"kolom", "order_by", "select"}
    assert d["order_by"].strip()
    assert d["select"].strip().startswith("SELECT") or d["select"].strip().startswith("WITH")
    # Tidak boleh ada pernyataan destruktif di teks SELECT.
    for kata in ("DROP ", "TRUNCATE", "ALTER ", "EXCHANGE"):
        assert kata not in d["select"].upper()


TIPE_SAH = ("String", "UInt8", "UInt16", "UInt32", "Float64", "Date", "Nullable(")


def test_tipe_kolom_dikenal():
    for nama, d in marts_p0.MART.items():
        for baris in d["kolom"].strip().splitlines():
            kolom = baris.strip().rstrip(",")
            if not kolom:
                continue
            bagian = kolom.split(None, 1)
            assert len(bagian) == 2, (nama, kolom)
            assert bagian[1].startswith(TIPE_SAH), (nama, kolom)


def test_urutan_sama_dengan_daftar_mart():
    assert set(marts_p0.URUTAN) == set(marts_p0.MART)
    assert len(marts_p0.URUTAN) == len(set(marts_p0.URUTAN))


def test_nama_mart_dan_kolom_valid():
    for nama, d in marts_p0.MART.items():
        assert re.fullmatch(r"[a-z][a-z0-9_]*", nama)
        for baris in d["kolom"].strip().splitlines():
            kolom = baris.strip()
            if not kolom or kolom.endswith(","):
                pass
            # setiap baris berisi "<nama> <tipe>"
            nama_kolom = kolom.split()[0].rstrip(",")
            assert re.fullmatch(r"[a-z][a-z0-9_]*", nama_kolom), (nama, kolom)


class Client:
    """Klien palsu: mencatat perintah, menjawab EXISTS TABLE sesuai isi gold."""

    def __init__(self, gold_ada: set[str] | None = None) -> None:
        self.commands: list[str] = []
        self.gold = set(gold_ada or ())

    def query(self, sql: str):
        m = re.fullmatch(r"EXISTS TABLE gold\.([a-z0-9_]+)", sql)
        assert m, f"query tak terduga: {sql}"
        return type("Hasil", (), {"result_rows": [(1 if m.group(1) in self.gold else 0,)]})()

    def command(self, sql: str, **kwargs) -> None:
        self.commands.append(sql)
        m = re.match(r"RENAME TABLE _staging\.([a-z0-9_]+) TO gold\.", sql)
        if m:
            self.gold.add(m.group(1))


def test_publikasi_lewat_staging_dan_tanpa_drop():
    ch = Client()
    hasil = marts_p0.bangun_semua(ch)
    assert set(hasil) == set(marts_p0.URUTAN)
    assert all(mode == "rename" for mode in hasil.values())
    teks = "\n".join(ch.commands)
    assert "serving." not in teks
    assert "DROP" not in teks.upper()
    for nama in marts_p0.URUTAN:
        assert f"CREATE OR REPLACE TABLE _staging.{nama} (" in teks
        assert f"INSERT INTO _staging.{nama}" in teks
        assert f"RENAME TABLE _staging.{nama} TO gold.{nama}" in teks


def test_run_ulang_memakai_exchange():
    ch = Client(gold_ada=set(marts_p0.URUTAN))
    hasil = marts_p0.bangun_semua(ch)
    assert all(mode == "exchange" for mode in hasil.values())
    for nama in marts_p0.URUTAN:
        assert f"EXCHANGE TABLES gold.{nama} AND _staging.{nama}" in ch.commands


def test_nama_tak_dikenal_ditolak_tanpa_perintah():
    ch = Client()
    with pytest.raises(KeyError):
        marts_p0.bangun(ch, "mart_tidak_ada")
    assert ch.commands == []


# ── Berkas SQL dimensi Fase 1 ──────────────────────────────────────────────


def test_dimensi_fase1_hanya_objek_baru():
    """Fase 1 tidak boleh menimpa dimensi lama yang masih dibaca kode tayang."""
    teks = SQL_DIM.read_text(encoding="utf-8")
    lama = ("dim_negara", "dim_wilayah", "dim_periode", "dim_bulan")
    for perintah in re.findall(r"CREATE OR REPLACE TABLE\s+(\S+)", teks):
        assert perintah.startswith("silver.dim_"), perintah
        assert perintah.split(".")[1] not in lama, f"menimpa {perintah}"
    for perintah in re.findall(r"INSERT INTO\s+(\S+)", teks):
        assert perintah.startswith("silver.dim_"), perintah
        assert perintah.split(".")[1] not in lama, f"mengisi {perintah}"
    assert "DROP" not in teks.upper()
    assert "serving." not in teks
    assert "bronze" not in teks.lower()
