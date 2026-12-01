"""Peta data AI (plan A3): hasil `search_data`/`describe_table` sama dengan v2 untuk data yang sama.

Golden `tests/golden/ai.v2.json` dibangkitkan `tests/fixtures/ai/golden_v2.ts` dengan kode v2 asli
terhadap ClickHouse palsu yang menjawab dari `lake.json`, sama dengan `tests/palsu_ai.py`.
"""

import json
import re
from dataclasses import asdict
from pathlib import Path

import pytest

from data_api.features.ai import peta_data
from data_api.shared.cache import Cache
from data_api.shared.konfigurasi import muat
from data_api.shared.konteks import Konteks
from tests.palsu_ai import ChPalsuAi

GOLDEN = json.loads((Path(__file__).resolve().parents[2] / "golden" / "ai.v2.json").read_text())


def tanpa_null(o):
    if isinstance(o, dict):
        return {k: tanpa_null(v) for k, v in o.items() if v is not None}
    if isinstance(o, list):
        return [tanpa_null(v) for v in o]
    return o


@pytest.fixture
def ch() -> ChPalsuAi:
    return ChPalsuAi()


@pytest.fixture
def k(ch) -> Konteks:
    return Konteks(ch, Cache(), muat({"DATA_API_TOKENS": "a:" + "0" * 64}), "uji")  # type: ignore[arg-type]


@pytest.fixture
def peta(k) -> peta_data.PetaData:
    return peta_data.bangun(k)


def test_tabel_sama_dengan_v2(peta):
    v2 = {t["fq"]: t for t in GOLDEN["peta"]["tables"]}
    py = {t.fq: tanpa_null(asdict(t)) for t in peta.tables}
    assert list(py) == list(v2)
    for fq, t in py.items():
        harapan = tanpa_null(v2[fq])
        if fq == "silver.rusak":
            # Pesan galat ClickHouse bergantung klien (v2: @clickhouse/client memotong awalan `Code: …`).
            assert harapan.pop("error").strip() in t.pop("error")
        assert t == harapan, fq


def test_render_sama_dengan_v2(peta):
    assert peta_data.bagian_katalog(peta) == GOLDEN["bagian_katalog"]
    for t in peta.tables:
        assert peta_data.baris_ringkas(t) == GOLDEN["ringkas"][t.fq], t.fq
        if t.fq != "silver.rusak":
            assert peta_data.blok_detail(t) == GOLDEN["detail"][t.fq], t.fq


@pytest.mark.parametrize("kasus", GOLDEN["cari"], ids=lambda c: c["query"] or "kosong")
def test_cari_sama_dengan_v2(peta, kasus):
    hasil = peta_data.cari_tabel(peta, kasus["query"], *([kasus["k"]] if "k" in kasus else []))
    assert [t.fq for t in hasil] == kasus["hasil"]


@pytest.mark.parametrize("kasus", GOLDEN["temukan"], ids=lambda c: c["ref"])
def test_temukan_sama_dengan_v2(peta, kasus):
    t = peta_data.temukan_tabel(peta, kasus["ref"])
    assert (t.fq if t else None) == kasus["hasil"]


def test_statistik_kolom(peta):
    t = {t.fq: t for t in peta.tables}
    ev = t["silver.event_2025"]
    nama = next(c for c in ev.cols if c.name == "nama_event")
    assert nama.uniq == 90 and nama.samples is None  # > 80 nilai unik: bukan kategori
    assert ev.grain == ["periode_data", "lokasi", "tgl_mulai", "status"] and ev.measures == ["harga"]
    lebar = t["silver.lebar"]
    assert [c.uniq for c in lebar.cols[29:]] == [2, None, None]  # hanya 30 kolom pertama yang dihitung
    tpk = t["silver.hotel_tpk"]
    ket = next(c for c in tpk.cols if c.name == "keterangan")
    assert "Sumber: BPS Provinsi DKI Jakarta, Survei Hotel Bintang (VHTS) bulanan"[:48] in ket.samples
    assert (
        tpk.title == "Tingkat Penghunian Kamar Hotel Bintang"
        and tpk.description == "TPK hotel bintang per bulan dan kelas."
    )
    assert [c.name for c in t["serving.mart_wisman"].cols] == ["tahun", "bulan", "negara", "jumlah"]


def test_hanya_mart_dan_silver(peta):
    fq = [t.fq for t in peta.tables]
    assert "serving.mart_lama_baru" not in fq and "serving.ringkasan_lain" not in fq


def test_katalog_opsional_dan_tabel_rusak_tidak_menggagalkan(ch, k):
    ch.lake = {**ch.lake, "katalog": {"bronze_meta": None, "bronze_meta_sec": None}}
    peta = peta_data.bangun(k)
    assert all(t.title is None for t in peta.tables)
    assert next(t for t in peta.tables if t.fq == "silver.rusak").error.startswith("Code: 60.")


def test_cache_30_menit(ch):
    jam = [0.0]
    k = Konteks(ch, Cache(jam=lambda: jam[0]), muat({"DATA_API_TOKENS": "a:" + "0" * 64}), "uji")  # type: ignore[arg-type]
    pertama = peta_data.ambil(k)
    n = len(ch.log)
    jam[0] = peta_data.TTL - 1
    assert peta_data.ambil(k) is pertama and len(ch.log) == n
    jam[0] = peta_data.TTL + 1
    assert peta_data.ambil(k) is not pertama and len(ch.log) > n


DATA_MAP_TS = Path(__file__).resolve().parents[5] / "platform-v2" / "lib" / "ai" / "data-map.ts"


@pytest.mark.skipif(not DATA_MAP_TS.exists(), reason=f"{DATA_MAP_TS} tidak ada (bukan checkout repo lengkap)")
def test_konstanta_identik_dengan_v2():
    ts = DATA_MAP_TS.read_text(encoding="utf-8")
    angka = {n: int(re.search(rf"const {n} = (\d+);", ts)[1]) for n in ("CONCURRENCY", "MAX_STATS_COLS", "SAMPLE_N")}
    assert angka == {
        "CONCURRENCY": peta_data.KONKURENSI,
        "MAX_STATS_COLS": peta_data.MAKS_KOLOM_STATISTIK,
        "SAMPLE_N": peta_data.SAMPEL_N,
    }
    assert int(re.search(r"const CATEGORICAL_MAX = (\d+);", ts)[1]) == peta_data.MAKS_KATEGORI
    assert "const TTL_MS = 30 * 60 * 1000;" in ts and peta_data.TTL == 30 * 60
    assert re.search(r"const KEY_LIKE = /(.*)/i;", ts)[1] == peta_data.KEY_LIKE.pattern
    stop = re.search(r'const STOP = new Set\(\s*"([^"]*)"\.split', ts)[1]
    assert frozenset(stop.split(" ")) == peta_data.STOP
