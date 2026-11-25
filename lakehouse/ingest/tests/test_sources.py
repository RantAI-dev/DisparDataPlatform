"""Uji pemuat dan validator registri sumber data mentah (lakehouse/sources.toml).

Semua uji lewat API publik `load(root)`. Penolakan diuji dengan membuat
registri TOML sementara di `tmp_path`; registri sungguhan diuji dari repo.
Tidak butuh jaringan atau ClickHouse.

    cd lakehouse/ingest && uv run --extra dev pytest -q
"""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import pytest

from dispar_ingest.files import discover
from dispar_ingest.lake import safe_name
from dispar_ingest.secondary_ingest import _load
from dispar_ingest.sources import (
    DOMAIN_BAKU,
    DOMAIN_VALID,
    Registry,
    RegistryError,
    load,
    semua_path,
)

# tests/test_sources.py -> tests -> ingest -> lakehouse -> root repo
REPO = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def registri() -> Registry:
    return load(root=REPO)


# ── Pembuat registri sementara ──────────────────────────────────────────────


def _tulis_repo(
    tmp_path: Path, toml: str, berkas: tuple[str, ...] = ("data/a.tsv",)
) -> Path:
    """Buat root palsu: lakehouse/sources.toml + berkas kosong yang disebut."""
    (tmp_path / "lakehouse").mkdir(parents=True, exist_ok=True)
    (tmp_path / "lakehouse" / "sources.toml").write_text(toml, encoding="utf-8")
    for rel in berkas:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("nama\tjumlah\nA\t1\n", encoding="utf-8")
    return tmp_path


def _nilai_toml(v) -> str:
    if isinstance(v, list):
        return "[" + ", ".join(f'"{x}"' for x in v) + "]"
    return f'"{v}"'


def _sumber(**kw) -> str:
    """Blok [[sumber]] berkas yang valid. Nilai None = kunci dihapus; list = array TOML."""
    base = {
        "id": "uji-berkas",
        "jenis": "berkas",
        "domain": "11. Industri, Asosiasi & Tata Kelola",
        "path": "data/a.tsv",
        "namespace": "bronze_file",
        "tabel": "uji_berkas",
        "kelas_refresh": "snapshot",
        "tanggal_ambil": "2026-08-13",
        "asal": "uji",
        "pembangun": "",
    }
    base.update(kw)
    baris = [f"{k} = {_nilai_toml(v)}" for k, v in base.items() if v is not None]
    return "[[sumber]]\n" + "\n".join(baris) + "\n"


def _muat(tmp_path: Path, toml: str, berkas=("data/a.tsv",)) -> Registry:
    return load(root=_tulis_repo(tmp_path, toml, berkas))


# ── Registri sungguhan ──────────────────────────────────────────────────────


def test_registri_repo_termuat(registri: Registry):
    # Plan 04: 1 SDI + 62 berkas (34 lama + 28 statis/ref/crawl) + 35 sekunder = 98 entri.
    # Tabel bronze_file ke-63 (wellness_jakarta) datang dari tabel_lain, bukan entri sendiri.
    # Batch 2a Plan 03: +2 ref wilayah, Plan 04: +2 ref negara, Plan 05: +1 ref pintu, +4 SDI lintas OPD, +2 penerbangan (internasional, domestik) = 105 entri
    # +2 sekunder hotel/hiburan per kota Disparekraf (katalog) = 110 entri
    # +3 sekunder fasilitasi HKI ekraf 2026 TW I-III, +1 sebaran pelaku ekraf (EKRAF Hub) = 114 entri
    # 3 TW HKI 2026 digabung dengan SDI 2023-2025 jadi satu dataset fasilitasi-hki-ekraf-2023-2026 = 112 entri
    # Fase 0 Medallion (2026-11-25): 27 entri ganda/pecahan/turunan pindah ke
    # [[abaikan]] (28 tabel; wellness-jakarta menulis bronze_file + bronze_sec).
    # 112 entri - 27 = 85 entri [[sumber]].
    assert len(registri.sumber) == 85


def test_jumlah_sesuai_bronze_hidup(registri: Registry):
    """Kriteria Plan 04 setelah dedup Fase 0: 1 SDI + 43 bronze_file + 41 bronze_sec.
    - bronze_sdi: 1 entri registri (181 tabel live)
    - bronze_file: 43 entri berkas (26 entri ganda/pecahan/turunan pindah ke [[abaikan]],
      termasuk 1 tabel_lain dari wellness-jakarta yang ikut hilang)
    - bronze_sec: 41 entri sekunder (wellness-jakarta pindah ke [[abaikan]])
    """
    by_ns: dict[str, int] = {}
    for s in registri.sumber:
        by_ns[s.namespace] = by_ns.get(s.namespace, 0) + 1
        for ns, _ in s.tabel_lain:
            by_ns[ns] = by_ns.get(ns, 0) + 1
    assert by_ns["bronze_sdi"] == 1, "bentuk registri (bukan lake): jumlah SDI"
    assert by_ns["bronze_file"] == 43, "bentuk registri: jumlah bronze_file"
    assert by_ns["bronze_sec"] == 41, "bentuk registri (bukan lake): jumlah bronze_sec"


def test_sumber_data_statis(registri: Registry):
    """Kriteria 2 Plan 04 setelah dedup Fase 0: 26 berkas statis tersisa.

    atlas-souvenir dan gmti-capaian pindah ke [[abaikan]] karena duplikat;
    kanoniknya berkas sekunder/atlas lain.
    """
    statis = [s for s in registri.sumber if s.pembangun == "scripts/ekspor_data_statis.ts"]
    assert len(statis) == 26, f"Harus ada 26 berkas statis/ref/crawl, ditemukan {len(statis)}"
    for s in statis:
        assert s.jenis == "berkas"
        assert s.namespace == "bronze_file"
        assert s.kelas_refresh == "snapshot"
        assert s.tanggal_ambil is not None
        assert (REPO / s.path).is_file(), f"Berkas tidak ada di disk: {s.path}"


def test_domain_setiap_sumber_sah(registri: Registry):
    """Setiap [[sumber]] wajib punya domain, dan domainnya salah satu dari 11 baku."""
    salah = [(s.id, s.domain) for s in registri.sumber if s.domain not in DOMAIN_VALID]
    assert salah == [], f"domain di luar daftar baku: {salah}"
    dipakai = {s.domain for s in registri.sumber}
    assert dipakai == set(DOMAIN_BAKU), (
        f"11 domain baku harus terpakai semua; belum dipakai: {sorted(set(DOMAIN_BAKU) - dipakai)}"
    )


def test_tidak_ada_abaikan_belum_dinilai(registri: Registry):
    """Kriteria 1 Plan 03: tidak ada lagi entri [[abaikan]] beralasan 'belum dinilai, lihat plan 03'."""
    belum = [a for a in registri.abaikan if "belum dinilai" in a.alasan.lower()]
    assert belum == [], f"Masih ada {len(belum)} entri abaikan belum dinilai: {[a.path for a in belum]}"


@pytest.mark.parametrize(
    "sumber_id",
    [s.id for s in load(REPO).sumber if s.jenis == "berkas"],
)
def test_sumber_berkas_terbaca_dan_tidak_kosong(sumber_id: str, registri: Registry):
    """Kriteria 3 Plan 03: setiap sumber jenis berkas terbaca oleh files.read_file dan menghasilkan >= 1 baris."""
    from dispar_ingest.files import read_file

    by_id = {s.id: s for s in registri.sumber}
    sumber = by_id[sumber_id]
    path = REPO / sumber.path
    assert path.is_file(), f"{sumber.id}: berkas tidak ada di {path}"
    rows = list(read_file(str(path)))
    assert len(rows) >= 1, f"{sumber.id}: berkas kosong (0 baris)"


def test_tidak_ada_berkas_tak_bertuan(registri: Registry):
    """Kriteria 2: setiap berkas yang discover() kenali, setiap data/sekunder/*.json,
    dan setiap *.tsv di root muncul TEPAT SATU kali di [[sumber]] atau [[abaikan]]."""
    semua = [os.path.relpath(p, REPO) for p in discover(str(REPO / "data"))]
    semua += [
        os.path.relpath(p, REPO) for p in (REPO / "data" / "sekunder").glob("*.json")
    ]
    semua += [p.name for p in REPO.glob("*.tsv")]
    semua = sorted(set(semua))

    tercakup = semua_path(registri)

    tak_bertuan = [p for p in semua if p not in tercakup]
    ganda = sorted({p for p in tercakup if tercakup.count(p) > 1})
    assert tak_bertuan == [], (
        f"{len(tak_bertuan)} berkas tak bertuan (tambah ke [[sumber]] atau [[abaikan]]):\n  "
        + "\n  ".join(tak_bertuan)
    )
    assert ganda == [], f"path muncul lebih dari sekali: {ganda}"


def test_tabel_sekunder_sama_safe_name_slug(registri: Registry):
    """`tabel` sekunder harus sama dengan safe_name(slug) dari loader ingest, supaya
    registri tidak bisa melenceng diam-diam dari secondary_ingest."""
    cek = [s for s in registri.sumber if s.jenis == "sekunder"]
    salah = []
    for s in cek:
        slug = _load(str(REPO / s.path))["slug"]
        if safe_name(slug) != s.tabel:
            salah.append(
                f"{s.id}: tabel={s.tabel!r} tapi safe_name(slug)={safe_name(slug)!r}"
            )
    assert salah == [], "\n".join(salah)


def test_tabel_ganda_pindah_ke_abaikan(registri: Registry):
    """Fase 0 Medallion: 28 tabel ganda/pecahan/turunan tidak lagi di [[sumber]].

    Rincian plan: 11 DEDUP + 15 pecahan tahunan satudata ekraf + 2 turunan
    GCI/GPCI = 28 tabel. `wellness-jakarta` adalah satu entri yang menulis dua
    tabel (bronze_file + bronze_sec), jadi jumlah entri yang pindah = 27.
    """
    sumber_path = {s.path for s in registri.sumber if s.path}
    abaikan = {a.path for a in registri.abaikan}

    satudata = sorted(
        p for p in abaikan if "/satudata-ekraf/" in p and p.endswith(".csv")
    )
    assert len(satudata) == 15, f"pecahan satudata ekraf harus 15, dapat {len(satudata)}"

    arsip = {
        "data/gci-gpci-pariwisata-DATA-ADA.tsv",
        "data/gci-gpci-pariwisata-DATA-GAADA.tsv",
    }
    dedup = {
        "data/atlas/atlas-souvenir.tsv",
        "data/mom-artis.json",
        "data/mom-tripadvisor.json",
        "data/water-attractions-jakarta.json",
        "data/202607 Jumlah Pengunjung Event.xlsx",
        "data/202607 Jumlah Pengunjung Event - GEOCODED.xlsx",
        "data/statis/souvenir.json",
        "data/statis/gmti-capaian.json",
        "data/gci-gpci-pariwisata-sheet.tsv",
        "data/sekunder/wellness-jakarta.json",
    }
    assert len(dedup) == 10

    for p in set(satudata) | arsip | dedup:
        assert p in abaikan, f"{p} belum masuk [[abaikan]]"
        assert p not in sumber_path, f"{p} masih dipakai [[sumber]]"

    assert not any(
        ("bronze_file", "wellness_jakarta") in s.tabel_lain for s in registri.sumber
    ), "wellness-jakarta tidak boleh lagi mengklaim bronze_file.wellness_jakarta"


def test_pembangun_hanya_yang_skripnya_ada(registri: Registry):
    for s in registri.sumber:
        if s.pembangun:
            assert (REPO / s.pembangun).is_file(), (
                f"{s.id}: pembangun {s.pembangun} tidak ada"
            )


def test_abaikan_path_masih_ada_di_disk(registri: Registry):
    """Setiap [[abaikan]] harus menunjuk berkas yang SUDAH ada di disk.

    Aturan ini hanya diuji, bukan dijadikan aturan loader. Alasannya: image
    container sengaja hanya mengirim [[sumber]] (lihat Dockerfile); kalau loader
    wajibkan setiap [[abaikan]] path ada, `load()` akan pecah di produksi saat
    ada [[abaikan]] lokal yang tak ikut terkirim. Uji ini cukup sebagai alarm
    bagi operator yang menambah entri di repo lokal: bila berkas dihapus atau
    di-rename, entri [[abaikan]] ikut stale dan harus diperbarui.
    """
    stale = [
        a.path for a in registri.abaikan if not (REPO / a.path).is_file()
    ]
    assert stale == [], (
        f"{len(stale)} [[abaikan]] menunjuk berkas yang tak ada di disk "
        f"(hapus entri atau perbarui path-nya):\n  "
        + "\n  ".join(stale)
    )


def test_saat_berubah_wajib_punya_pembangun(registri: Registry):
    """Invarian: entri saat_berubah harus punya pembangun (skrip yang menulis
    berkasnya). Keberadaan skrip itu diperiksa test_pembangun_hanya_yang_skripnya_ada."""
    tanpa = [s.id for s in registri.sumber if s.kelas_refresh == "saat_berubah" and not s.pembangun]
    assert tanpa == [], f"saat_berubah tanpa pembangun: {tanpa}"


# ── Penolakan: id ───────────────────────────────────────────────────────────


def test_id_ganda_ditolak(tmp_path):
    toml = _sumber(id="kembar", path="data/a.tsv", tabel="a_satu") + _sumber(
        id="kembar", path="data/b.tsv", tabel="b_dua"
    )
    with pytest.raises(RegistryError, match="ganda"):
        _muat(tmp_path, toml, berkas=("data/a.tsv", "data/b.tsv"))


def test_id_bukan_kebab_ditolak(tmp_path):
    with pytest.raises(RegistryError, match="kebab-case"):
        _muat(tmp_path, _sumber(id="Huruf_Besar"))


def test_id_kosong_ditolak(tmp_path):
    with pytest.raises(RegistryError, match="kosong|kebab-case"):
        _muat(tmp_path, _sumber(id=""))


# ── Penolakan: (namespace, tabel) ganda ─────────────────────────────────────


def test_pasangan_namespace_tabel_ganda_ditolak(tmp_path):
    toml = _sumber(id="satu", path="data/a.tsv", tabel="sama") + _sumber(
        id="dua", path="data/b.tsv", tabel="sama"
    )
    with pytest.raises(RegistryError, match="sudah dipakai"):
        _muat(tmp_path, toml, berkas=("data/a.tsv", "data/b.tsv"))


def test_tabel_lain_bentrok_dengan_tabel_lain_ditolak(tmp_path):
    toml = _sumber(id="satu", path="data/a.tsv", tabel="a_satu") + _sumber(
        id="dua",
        path="data/b.tsv",
        tabel="b_dua",
        tabel_lain=["bronze_file.a_satu"],
    )
    with pytest.raises(RegistryError, match="sudah dipakai"):
        _muat(tmp_path, toml, berkas=("data/a.tsv", "data/b.tsv"))


def test_tabel_lain_format_salah_ditolak(tmp_path):
    toml = _sumber(tabel_lain=["tanpa_titik"])
    with pytest.raises(RegistryError, match="namespace.tabel"):
        _muat(tmp_path, toml)


# ── Penolakan: kelas_refresh, jenis, namespace ──────────────────────────────


@pytest.mark.parametrize("kelas", ["harian", "manual", "Snapshot", "snapshottypo"])
def test_kelas_refresh_di_luar_tiga_nilai_ditolak(tmp_path, kelas):
    with pytest.raises(RegistryError, match="kelas_refresh"):
        _muat(tmp_path, _sumber(kelas_refresh=kelas))


@pytest.mark.parametrize("jenis", ["api", "SDI", "csv"])
def test_jenis_di_luar_daftar_ditolak(tmp_path, jenis):
    with pytest.raises(RegistryError, match="`jenis`"):
        _muat(tmp_path, _sumber(jenis=jenis))


def test_namespace_tidak_sesuai_jenis_ditolak(tmp_path):
    with pytest.raises(RegistryError, match="harus namespace"):
        _muat(tmp_path, _sumber(namespace="bronze_sec"))


# ── Penolakan: snapshot tanpa tanggal_ambil ─────────────────────────────────


def test_snapshot_tanpa_tanggal_ambil_ditolak(tmp_path):
    with pytest.raises(RegistryError, match="tanggal_ambil"):
        _muat(tmp_path, _sumber(kelas_refresh="snapshot", tanggal_ambil=None))


def test_saat_berubah_tanpa_tanggal_ambil_diterima(tmp_path):
    reg = _muat(
        tmp_path,
        _sumber(
            kelas_refresh="saat_berubah",
            tanggal_ambil=None,
            pembangun="scripts/bangun.py",
        ),
        berkas=("data/a.tsv", "scripts/bangun.py"),
    )
    assert reg.sumber[0].tanggal_ambil is None


def test_saat_berubah_tanpa_pembangun_ditolak(tmp_path):
    with pytest.raises(RegistryError, match="pembangun"):
        _muat(tmp_path, _sumber(kelas_refresh="saat_berubah", tanggal_ambil=None,
                                pembangun=""))


# ── Penolakan: path tidak ada di disk ───────────────────────────────────────


def test_path_tidak_ada_di_disk_ditolak(tmp_path):
    with pytest.raises(RegistryError, match="tidak ada di disk"):
        _muat(tmp_path, _sumber(path="data/tidak-ada.tsv"), berkas=("data/a.tsv",))


def test_path_wajib_untuk_berkas(tmp_path):
    with pytest.raises(RegistryError, match="`path` wajib"):
        _muat(tmp_path, _sumber(path=None))


def test_tabel_wajib_untuk_berkas(tmp_path):
    with pytest.raises(RegistryError, match="`tabel` wajib"):
        _muat(tmp_path, _sumber(tabel=None))


def test_tabel_bukan_identifier_aman_ditolak(tmp_path):
    with pytest.raises(RegistryError, match="a-z"):
        _muat(tmp_path, _sumber(tabel="Atas-Besar"))


# ── Penolakan: tanggal_ambil rusak ──────────────────────────────────────────


@pytest.mark.parametrize("rusak", ["2026-13-01", "abc", "2026/08/13", "2026-8-13"])
def test_tanggal_ambil_rusak_ditolak(tmp_path, rusak):
    with pytest.raises(RegistryError, match="tanggal_ambil"):
        _muat(tmp_path, _sumber(tanggal_ambil=rusak))


def test_tanggal_ambil_iso_diurai_jadi_date(tmp_path):
    reg = _muat(tmp_path, _sumber(tanggal_ambil="2026-08-13"))
    assert reg.sumber[0].tanggal_ambil == date(2026, 8, 13)


def test_tanggal_ambil_datetime_ditolak(tmp_path):
    """`tanggal_ambil` harus tanggal saja; datetime (hasil TOML dengan `T...`)
    tidak boleh lolos karena datetime adalah subclass dari date.
    """
    toml = (
        '[[sumber]]\nid = "uji-berkas"\njenis = "berkas"\n'
        'domain = "11. Industri, Asosiasi & Tata Kelola"\n'
        'kelas_refresh = "snapshot"\nnamespace = "bronze_file"\n'
        'tabel = "uji_berkas"\ntanggal_ambil = 2026-08-13T10:00:00\n'
        'asal = "uji"\npath = "data/a.tsv"\n'
    )
    with pytest.raises(RegistryError, match="tanggal_ambil"):
        _muat(tmp_path, toml)


# ── Penolakan: field wajib dan asing ────────────────────────────────────────


@pytest.mark.parametrize("kunci", ["asal", "domain", "kelas_refresh", "namespace"])
def test_field_wajib_hilang_ditolak(tmp_path, kunci):
    with pytest.raises(RegistryError, match=f"`{kunci}` wajib ada"):
        _muat(tmp_path, _sumber(**{kunci: None}))


@pytest.mark.parametrize(
    "domain",
    ["", "1. Wisman", "wisman", "12. Domain Lain", "11. industri, asosiasi & tata kelola"],
)
def test_domain_di_luar_11_baku_ditolak(tmp_path, domain):
    with pytest.raises(RegistryError, match="domain"):
        _muat(tmp_path, _sumber(domain=domain))


def test_domain_baku_diterima(tmp_path):
    reg = _muat(tmp_path, _sumber(domain=DOMAIN_BAKU[0]))
    assert reg.sumber[0].domain == "01. Wisman (Mancanegara)"


def test_asal_kosong_ditolak(tmp_path):
    with pytest.raises(RegistryError, match="asal"):
        _muat(tmp_path, _sumber(asal=""))


def test_field_tidak_dikenal_ditolak(tmp_path):
    toml = _sumber() + 'kunci_salah = "x"\n'
    with pytest.raises(RegistryError, match="tidak dikenal"):
        _muat(tmp_path, toml)


def test_sdi_tidak_boleh_punya_path(tmp_path):
    toml = (
        '[[sumber]]\nid = "sdi"\njenis = "sdi"\n'
        'domain = "11. Industri, Asosiasi & Tata Kelola"\n'
        'kelas_refresh = "terjadwal"\n'
        'namespace = "bronze_sdi"\nasal = "uji"\npath = "data/a.tsv"\n'
    )
    with pytest.raises(RegistryError, match="tidak berlaku"):
        _muat(tmp_path, toml)


# ── Penolakan: [[abaikan]] ──────────────────────────────────────────────────


def test_abaikan_alasan_kosong_ditolak(tmp_path):
    toml = '[[abaikan]]\npath = "data/a.tsv"\nalasan = ""\n'
    with pytest.raises(RegistryError, match="alasan"):
        _muat(tmp_path, toml)


def test_abaikan_path_ganda_ditolak(tmp_path):
    toml = (
        '[[abaikan]]\npath = "data/a.tsv"\nalasan = "satu"\n'
        '[[abaikan]]\npath = "data/a.tsv"\nalasan = "dua"\n'
    )
    with pytest.raises(RegistryError, match="dua kali"):
        _muat(tmp_path, toml)


def test_path_di_sumber_dan_abaikan_ditolak(tmp_path):
    toml = _sumber(path="data/a.tsv", tabel="a_tabel") + (
        '[[abaikan]]\npath = "data/a.tsv"\nalasan = "dobel"\n'
    )
    with pytest.raises(RegistryError, match="DAN \\[\\[abaikan\\]\\]"):
        _muat(tmp_path, toml)


def test_sumber_bukan_tabel_ditolak(tmp_path):
    """`sumber = [..]` (skalar/list di key `sumber`, bukan array-of-tables)
    harus ditolak sebagai RegistryError, bukan TypeError.
    """
    toml = "sumber = [1]\n"
    with pytest.raises(RegistryError, match="\\[\\[sumber\\]\\]"):
        _muat(tmp_path, toml)


def test_abaikan_bukan_tabel_ditolak(tmp_path):
    """`abaikan = [..]` juga harus jadi RegistryError, bukan TypeError."""
    toml = "abaikan = [1]\n"
    with pytest.raises(RegistryError, match="\\[\\[abaikan\\]\\]"):
        _muat(tmp_path, toml)


# ── Pencarian root ──────────────────────────────────────────────────────────


def test_env_data_root_dipakai_bila_root_tidak_diberikan(tmp_path, monkeypatch):
    _tulis_repo(tmp_path, _sumber(), berkas=("data/a.tsv",))
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    assert load().sumber[0].id == "uji-berkas"


def test_tanpa_toml_ditolak(tmp_path):
    with pytest.raises(RegistryError, match="tidak ditemukan"):
        load(root=tmp_path)
