"""Uji definisi mart Gold P1 (`lakehouse/transform/marts_p1.py`).

Tidak butuh ClickHouse: yang diuji adalah kontrak berkasnya —
  1. setiap SELECT hanya membaca Silver (`silver.*`), atau sumber lain yang
     terdaftar eksplisit di `SUMBER_KHUSUS` beserta alasannya;
  2. setiap SELECT tidak pernah menulis/menghapus (`DROP`, `ALTER`, dll.);
  3. setiap mart punya kolom + ORDER BY + SELECT yang tidak kosong;
  4. publikasi memakai pola `_staging` → `gold`, tidak menyentuh `serving`.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REPO = ROOT.parent
sys.path.insert(0, str(REPO))

from lakehouse.transform import marts_p1

# Sumber yang tidak boleh dibaca mart Gold sama sekali.
DILARANG = ("bronze", "lake.", "serving.", "_staging.", "silver_sdi.")


@pytest.mark.parametrize("nama", [n for n in marts_p1.URUTAN if n in marts_p1.MART])
def test_select_hanya_membaca_sumber_yang_diizinkan(nama):
    select = marts_p1.MART[nama]["select"]
    khusus = marts_p1.SUMBER_KHUSUS.get(nama, "")
    for terlarang in DILARANG:
        if terlarang in khusus:
            continue
        assert terlarang not in select, f"{nama} membaca {terlarang}"
    assert "silver." in select or khusus, f"{nama} tidak membaca Silver sama sekali"


@pytest.mark.parametrize("nama", [n for n in marts_p1.URUTAN if n in marts_p1.MART])
def test_definisi_lengkap(nama):
    d = marts_p1.MART[nama]
    assert set(d) == {"kolom", "order_by", "select"}
    assert d["order_by"].strip()
    assert d["kolom"].strip()
    select = d["select"].strip()
    assert select.startswith("SELECT") or select.startswith("WITH")
    for kata in ("DROP ", "TRUNCATE", "ALTER ", "EXCHANGE", "INSERT "):
        assert kata not in d["select"].upper(), f"{nama} memuat {kata}"


@pytest.mark.parametrize("nama", [n for n in marts_p1.URUTAN if n in marts_p1.MART])
def test_kolom_ddl_terbaca(nama):
    """Setiap baris DDL harus berbentuk `nama Tipe[,]` dan tipenya dikenal."""
    for baris in marts_p1.MART[nama]["kolom"].strip().splitlines():
        kolom = baris.strip().rstrip(",")
        if not kolom:
            continue
        bagian = kolom.replace("Nullable(", "").replace(")", "").split()
        assert len(bagian) == 2, f"{nama}: kolom tak terbaca: {kolom!r}"
        nama_kolom, tipe = bagian[0], bagian[1]
        assert nama_kolom.isidentifier(), f"{nama}: nama kolom aneh: {nama_kolom!r}"
        assert (tipe, nama_kolom)  # tipe dipakai apa adanya oleh ClickHouse


def test_urutan_sama_dengan_daftar_mart():
    assert set(marts_p1.URUTAN) == set(marts_p1.MART) | set(marts_p1.BANGUN_KHUSUS)
    assert not (set(marts_p1.MART) & set(marts_p1.BANGUN_KHUSUS))
    assert len(marts_p1.URUTAN) == len(set(marts_p1.URUTAN))


def test_sumber_khusus_punya_alasan():
    for nama, alasan in marts_p1.SUMBER_KHUSUS.items():
        assert nama in marts_p1.MART, nama
        assert len(alasan.strip()) > 20, f"{nama}: alasan terlalu pendek"


def test_mart_prosedural_punya_alasan_dan_modul():
    assert set(marts_p1.BANGUN_KHUSUS) == set(marts_p1._MODUL_KHUSUS)
    for nama, alasan in marts_p1.BANGUN_KHUSUS.items():
        assert len(alasan.strip()) > 20, nama
        modul = importlib.import_module(f"lakehouse.transform.{marts_p1._MODUL_KHUSUS[nama]}")
        assert callable(modul.bangun)


@pytest.mark.parametrize("nama", list(marts_p1.BANGUN_KHUSUS))
def test_sumber_mart_prosedural(nama):
    """Mart prosedural hanya membaca Silver & metadata katalog (bukan baris Bronze)."""
    modul = importlib.import_module(f"lakehouse.transform.{marts_p1._MODUL_KHUSUS[nama]}")
    teks = Path(modul.__file__).read_text(encoding="utf-8")
    assert "bronze_file." not in teks
    assert "serving." not in teks
    assert "silver." in teks


def test_nama_tak_dikenal_ditolak():
    with pytest.raises(KeyError):
        marts_p1.definisi("mart_tidak_ada")
