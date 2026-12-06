"""Uji parser dan ingest otomatis WebAPI BPS — tanpa jaringan."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from dispar_ingest.bps import (
    BpsClient,
    BpsError,
    ingest_bps,
    merge_wisman_pintu,
    merge_wisnus_kota,
    parse_hotel_tpk,
    parse_wisman_pintu_dki,
    parse_wisman_soetta_nasional,
    parse_wisnus_dki_nasional,
    parse_wisnus_kota_tujuan,
    parse_years,
)


def test_parse_years_filter_dan_urut():
    payload = {
        "status": "OK",
        "data": [
            {"page": 1},
            [{"th_id": 126, "th": "2026"}, {"th_id": 119, "th": "2019"}, {"th_id": 115, "th": "2015"}],
        ],
    }
    assert parse_years(payload, min_year=2019) == [(119, 2019), (126, 2026)]


def test_parse_years_error_status():
    with pytest.raises(BpsError):
        parse_years({"status": "Error", "message": "Invalid key"})


def test_parse_wisnus_kota_tujuan_valid_dan_skip_agregat():
    payload = {
        "status": "OK",
        "data-availability": "available",
        "var": [{"val": 1330}],
        "turvar": [{"val": 0}],
        "tahun": [{"val": 126, "label": "2026"}],
        "turtahun": [
            {"val": 1, "label": "Januari"},
            {"val": 13, "label": "Tahunan"},
        ],
        "vervar": [
            {"val": 1, "label": "Kepulauan Seribu"},
            {"val": 2, "label": "Jakarta Selatan"},
            {"val": 7, "label": "DKI Jakarta"},
        ],
        "datacontent": {
            "1133001261": 100,
            "2133001261": 400,
            "7133001261": 500,
            "71330012613": 500,
        },
    }
    rows = parse_wisnus_kota_tujuan(payload)
    assert rows == [
        {"tahun": "2026", "bulan": "1", "periode": "2026-01", "kota_tujuan": "Jakarta Selatan", "jumlah_perjalanan": 400},
        {"tahun": "2026", "bulan": "1", "periode": "2026-01", "kota_tujuan": "Kepulauan Seribu", "jumlah_perjalanan": 100},
    ]


def test_parse_wisnus_kota_tujuan_tolak_total_tak_cocok():
    payload = {
        "status": "OK",
        "data-availability": "available",
        "var": [{"val": 1330}],
        "turvar": [{"val": 0}],
        "tahun": [{"val": 126, "label": "2026"}],
        "turtahun": [{"val": 1, "label": "Januari"}],
        "vervar": [
            {"val": 1, "label": "Jakarta Pusat"},
            {"val": 7, "label": "DKI Jakarta"},
        ],
        "datacontent": {"1133001261": 100, "7133001261": 999},
    }
    with pytest.raises(BpsError, match="Konsistensi wisnus"):
        parse_wisnus_kota_tujuan(payload)


def test_parse_wisnus_dki_nasional_dan_merge():
    dki_rows = [
        {"tahun": "2026", "bulan": "8", "periode": "2026-08", "kota_tujuan": "Jakarta Pusat", "jumlah_perjalanan": 2005010},
    ]
    nas_payload = {
        "status": "OK",
        "data-availability": "available",
        "var": [{"val": 2201}],
        "turvar": [{"val": 0}],
        "tahun": [{"val": 126, "label": "2026"}],
        "turtahun": [
            {"val": 8, "label": "Agustus"},
            {"val": 9, "label": "September"},
            {"val": 10, "label": "Oktober"},
        ],
        "vervar": [
            {"val": 3100, "label": "DKI JAKARTA"},
            {"val": 3200, "label": "JAWA BARAT"},
        ],
        "datacontent": {
            "3100220101268": 9139186,
            "3100220101269": 8575371,
            "31002201012610": 8697586,
            "3200220101269": 12345678,
        },
    }
    nas_rows = parse_wisnus_dki_nasional(nas_payload)
    assert len(nas_rows) == 3
    merged = merge_wisnus_kota(dki_rows, nas_rows)
    # 2026-08 tetap pakai rincian kota DKI (tidak didobel); 2026-09 & 2026-10 masuk dari BPS Pusat.
    assert [r["periode"] for r in merged] == ["2026-08", "2026-09", "2026-10"]
    assert merged[-1] == {
        "tahun": "2026",
        "bulan": "10",
        "periode": "2026-10",
        "kota_tujuan": "DKI Jakarta",
        "jumlah_perjalanan": 8697586,
    }


def test_parse_wisman_pintu_dki_dan_merge_nasional():
    dki_payload = {
        "status": "OK",
        "data-availability": "available",
        "var": [{"val": 238}],
        "tahun": [{"val": 124, "label": "2024"}],
        "turtahun": [{"val": 81, "label": "Keterangan"}],
        "vervar": [{"val": 1, "label": "Januari"}, {"val": 13, "label": " Jumlah"}],
        "turvar": [
            {"val": 273, "label": "Bandara Soekarno-Hatta "},
            {"val": 274, "label": "Bandara Halim Perdana Kusuma"},
            {"val": 276, "label": "Jumlah"},
        ],
        "datacontent": {
            "123827312481": 157979,
            "123827412481": 63,
            "123827612481": 158042,
        },
    }
    nas_payload = {
        "status": "OK",
        "data-availability": "available",
        "var": [{"val": 1150}],
        "turvar": [{"val": 0}],
        "tahun": [{"val": 124, "label": "2024"}, {"val": 126, "label": "2026"}],
        "turtahun": [{"val": 1, "label": "Januari"}],
        "vervar": [{"val": 3, "label": "Soekarno-Hatta"}],
        "datacontent": {
            "3115001241": 157979,
            "3115001261": 212826,
        },
    }
    dki = parse_wisman_pintu_dki(dki_payload)
    nas = parse_wisman_soetta_nasional(nas_payload)
    merged = merge_wisman_pintu(dki, nas)

    # 2024-01 tetap pakai 2 pintu DKI (tidak didobel oleh nasional); 2026-01 masuk dari nasional.
    assert len(merged) == 3
    assert merged[-1] == {
        "tahun": "2026",
        "bulan": "1",
        "periode": "2026-01",
        "pintu_masuk": "Bandara Soekarno-Hatta",
        "jumlah_kunjungan": 212826,
    }


def test_parse_hotel_tpk_ejaan_pebruari_nopember_dan_skip_rata_rata():
    payload = {
        "status": "OK",
        "data-availability": "available",
        "var": [{"val": 1186}],
        "tahun": [{"val": 126, "label": "2026"}],
        "turtahun": [{"val": 0, "label": "Tahunan"}],
        "vervar": [
            {"val": 2, "label": "Pebruari"},
            {"val": 11, "label": "Nopember "},
        ],
        "turvar": [
            {"val": 1816, "label": "Bintang 1"},
            {"val": 1821, "label": "Rata-rata"},
        ],
        "datacontent": {
            "2118618161260": 56.5,
            "2118618211260": 52.5,
            "11118618161260": 61.25,
        },
    }
    rows = parse_hotel_tpk(payload)
    assert rows == [
        {"bintang": "BINTANG 1", "nilai": 56.5, "periode": "202602"},
        {"bintang": "BINTANG 1", "nilai": 61.25, "periode": "202611"},
    ]


def test_ingest_bps_dilewati_tanpa_api_key(monkeypatch):
    monkeypatch.delenv("BPS_API_KEY", raising=False)
    res = ingest_bps()
    assert res["status"] == "dilewati"
    assert res["diperbarui"] == 0
    assert res["gagal"] == []


def test_ingest_bps_tulis_dan_dedup_sha256():
    class FakeClient(BpsClient):
        def __init__(self):
            super().__init__(api_key="rahasia-uji")

        def fetch_wisnus_kota_tujuan(self, min_year=2019):
            return [{"tahun": "2026", "bulan": "8", "periode": "2026-08", "kota_tujuan": "Jakarta Pusat", "jumlah_perjalanan": 2005010}]

        def fetch_wisman_pintu_masuk(self, min_year=2019):
            return [{"tahun": "2026", "bulan": "10", "periode": "2026-10", "pintu_masuk": "Bandara Soekarno-Hatta", "jumlah_kunjungan": 256392}]

        def fetch_hotel_tpk(self, min_year=2021):
            return [{"bintang": "BINTANG 5", "nilai": 55.5, "periode": "202608"}]

    saved_hashes: dict[str, str] = {}
    written: list[tuple[str, str, int]] = []

    def fake_write(catalog, ns, tabel, data):
        written.append((ns, tabel, data.num_rows))
        return data.num_rows

    def fake_log(catalog, **kwargs):
        if kwargs.get("status") == "masuk":
            saved_hashes[kwargs["sumber_id"]] = kwargs["sha256"]

    client = FakeClient()
    with (
        patch("dispar_ingest.lake.write_bronze", side_effect=fake_write),
        patch("dispar_ingest.meta.append_ingest_log", side_effect=fake_log),
        patch("dispar_ingest.meta.get_last_success_hashes", side_effect=lambda _c: dict(saved_hashes)),
    ):
        r1 = ingest_bps(client=client, catalog=object(), tenant="dispar-dki")
        assert r1["status"] == "ok"
        assert r1["diperbarui"] == 3
        assert r1["dilewati"] == 0
        assert len(written) == 3

        # Run kedua dengan data identik → semua dilewati lewat sha256.
        r2 = ingest_bps(client=client, catalog=object(), tenant="dispar-dki")
        assert r2["status"] == "ok"
        assert r2["diperbarui"] == 0
        assert r2["dilewati"] == 3
        assert len(written) == 3


def test_dagster_bronze_bps_terhubung_ke_refresh_job():
    from dispar_orchestrate.definitions import bronze_bps, bronze_sekunder, defs, lake_db, refresh_job

    selected = refresh_job.selection.resolve(defs.resolve_asset_graph())
    assert bronze_bps.key in selected
    assert bronze_sekunder.key in bronze_bps.asset_deps[bronze_bps.key]
    assert bronze_bps.key in lake_db.asset_deps[lake_db.key]
