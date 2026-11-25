"""Uji skrip cutover dimensi (`lakehouse/scripts/cutover_dimensi.py`) tanpa ClickHouse.

Yang diuji adalah aturan keputusan: cutover hanya boleh jalan bila dimensi
`_v2` ada, terisi, dan cakupan pencocokan nilai mentahnya tidak turun.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO = ROOT.parent

spec = importlib.util.spec_from_file_location(
    "cutover_dimensi", REPO / "lakehouse" / "scripts" / "cutover_dimensi.py"
)
cutover = importlib.util.module_from_spec(spec)
sys.modules["cutover_dimensi"] = cutover
spec.loader.exec_module(cutover)


def _p(**isi):
    dasar = {
        "nama": "dim_negara",
        "ada": True,
        "ada_v2": True,
        "baris": 61,
        "baris_v2": 721,
        "cakupan": 100.0,
        "cakupan_v2": 100.0,
    }
    return cutover.Pemeriksaan(**{**dasar, **isi})


def test_layak_bila_cakupan_sama_atau_lebih_baik():
    assert _p().layak
    assert _p(cakupan_v2=99.99).layak is False
    assert _p(cakupan_v2=100.0, cakupan=99.0).layak


def test_tidak_layak_bila_v2_belum_ada_atau_kosong():
    assert _p(ada_v2=False).layak is False
    assert _p(baris_v2=0).layak is False
    assert _p(ada=False, baris=0).layak is True  # dimensi baru: tidak ada pembaca lama


def test_dimensi_tanpa_pembaca_cukup_terisi():
    assert _p(nama="dim_periode", cakupan=None, cakupan_v2=None, baris=7670, baris_v2=16801).layak
    assert _p(nama="dim_periode", cakupan=None, cakupan_v2=None, baris=0, baris_v2=1).layak


def test_dimensi_baru_tanpa_tabel_lama_tetap_layak():
    # pintu masuk: `silver.dim_pintu_masuk` belum pernah ada.
    h = _p(nama="dim_pintu_masuk", ada=False, baris=0, baris_v2=32, cakupan=None, cakupan_v2=None)
    assert h.layak and "dimensi baru" in h.alasan
    assert cutover.sql_pasang("dim_pintu_masuk") == "RENAME TABLE silver.dim_pintu_masuk_v2 TO silver.dim_pintu_masuk"


def test_boleh_terapkan_butuh_semua_layak():
    assert cutover.boleh_terapkan([_p(), _p(nama="dim_wilayah")])
    assert not cutover.boleh_terapkan([_p(), _p(nama="dim_wilayah", ada_v2=False)])
    assert not cutover.boleh_terapkan([])


def test_sql_tukar_dan_balik_simetris():
    tukar = cutover.sql_tukar("dim_negara")
    assert tukar == (
        "RENAME TABLE silver.dim_negara TO silver.dim_negara_lama, "
        "silver.dim_negara_v2 TO silver.dim_negara"
    )
    balik = cutover.sql_balik("dim_negara")
    assert balik == (
        "RENAME TABLE silver.dim_negara TO silver.dim_negara_v2, "
        "silver.dim_negara_lama TO silver.dim_negara"
    )


def test_dimensi_wajib_punya_uji_cakupan_bila_ada_pembaca():
    for d in cutover.DIMENSI:
        if d.ada_pembaca:
            assert d.uji, f"{d.nama} punya pembaca tetapi tanpa uji cakupan"
