"""Paritas Fase 2: setiap mart P1 vs sumber/fungsi yang tayang sekarang.

Sama seperti `paritas_fase1.py`: setiap pemeriksaan mengambil dua himpunan baris
yang BENTUKNYA SAMA — satu dari sumber lama (Silver/Bronze/berkas TS statis),
satu dari mart baru — lalu membandingkannya sebagai multiset. Selisih harus 0;
perbedaan yang memang perbaikan harus dilaporkan terpisah, bukan disembunyikan.

Kolom angka dinormalkan (`9`, `9.0` dianggap sama). Kredensial dibaca dari env
CH_URL/CH_USER/CH_PASSWORD (akun `dispar`) dan TIDAK pernah dicetak.

    python lakehouse/scripts/paritas_fase2.py [--detail]

Kode keluar 0 = semua selisih 0.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from paritas_fase1 import (  # noqa: E402  (skrip sebelah)
    ROOT,
    _json_dari_ts,
    _ts_stat,
    bandingkan,
    baris,
    klien,
)

# ── Pemeriksaan ─────────────────────────────────────────────────────────────
# (nama, keterangan sumber lama, SQL lama, SQL baru, indeks kolom angka)

PEMERIKSAAN: list[tuple[str, str, str, str, tuple[int, ...]]] = [
    # 2.1.2 Tenaga kerja — dibaca `getTenagaKerjaEkraf` & `getSebaranPelakuEkrafDki`
    # sebelum Fase 2 (silver.tenaga_kerja_ekraf_per_provinsi dst).
    (
        "mart_tenaga_kerja/dki",
        "silver.tenaga_kerja_ekraf_per_provinsi (getTenagaKerjaEkraf().dki)",
        """SELECT toString(toUInt16(tahun)),
                  toString(sumIf(jumlah_tenaga_kerja, kode_wilayah = 31 AND jenis_kelamin = 'Total')),
                  toString(sumIf(jumlah_tenaga_kerja, kode_wilayah = 31 AND jenis_kelamin = 'Laki-laki')),
                  toString(sumIf(jumlah_tenaga_kerja, kode_wilayah = 31 AND jenis_kelamin = 'Perempuan')),
                  toString(sumIf(jumlah_tenaga_kerja, jenis_kelamin = 'Total'))
           FROM silver.tenaga_kerja_ekraf_per_provinsi
           WHERE tahun IS NOT NULL
           GROUP BY tahun""",
        """SELECT tahun, toString(total), toString(laki), toString(perempuan), toString(nasional)
           FROM gold.mart_tenaga_kerja WHERE cakupan = 'dki'""",
        (0, 1, 2, 3, 4),
    ),
    (
        "mart_tenaga_kerja/subsektor_nasional",
        "silver.tenaga_kerja_ekraf_per_subsektor_nasional (getTenagaKerjaEkraf().subsektorNasional)",
        """SELECT toString(toUInt16(tahun)), subsektor, toString(sum(jumlah_tenaga_kerja))
           FROM silver.tenaga_kerja_ekraf_per_subsektor_nasional
           WHERE tahun IS NOT NULL AND subsektor IS NOT NULL
           GROUP BY tahun, subsektor""",
        """SELECT tahun, subsektor, toString(jumlah)
           FROM gold.mart_tenaga_kerja WHERE cakupan = 'subsektor_nasional'""",
        (0, 2),
    ),
    (
        "mart_tenaga_kerja/pelaku",
        "silver.sebaran_pelaku_ekraf_jakarta (getSebaranPelakuEkrafDki)",
        """SELECT subsektor, toString(count())
           FROM silver.sebaran_pelaku_ekraf_jakarta
           WHERE subsektor IS NOT NULL
           GROUP BY subsektor""",
        """SELECT subsektor, toString(jumlah)
           FROM gold.mart_tenaga_kerja WHERE cakupan = 'pelaku'""",
        (1,),
    ),
    # 2.1.2 Sertifikasi SDM — dulu UNION ALL + regex `AMP → DAN` di data.ts.
    (
        "mart_sertifikasi_sdm",
        "silver.tenaga_kerja_*_tersertifikasi + regex data.ts (getSertifikasi)",
        """SELECT toString(periode_data),
                  trimBoth(replaceRegexpAll(replaceRegexpAll(upper(bidang), '\\\\s+AMP\\\\s+', ' DAN '), '\\\\s+', ' ')),
                  toString(sum(jumlah_peserta))
           FROM (
             SELECT periode_data, bidang, jumlah_peserta FROM silver.jumlah_tenaga_kerja_pariwisata_dan_ekonomi_kreatif_yang_tersertifikasi
             UNION ALL
             SELECT periode_data, bidang, jumlah_peserta FROM silver.jumlah_tenaga_kerja_pariwisata_dan_ekonomi_kreatif_yang_tersertifikasi_tahun_2023_dan_2024
           )
           WHERE bidang IS NOT NULL
           GROUP BY 1, 2""",
        """SELECT tahun, bidang, toString(jumlah) FROM gold.mart_sertifikasi_sdm""",
        (0, 2),
    ),
    # 2.1.1 Akomodasi — `/v1/hotel-scraped` dulu membaca snapshot Bronze.
    (
        "mart_hotel_scraped",
        "lake.bronze_file.booking_hotel_2026_09_15 (/v1/hotel-scraped)",
        """SELECT hotel_id, toString(checkin), toString(scraped_at), toString(price_idr),
                  toString(toFloat32OrNull(review_score))
           FROM lake.`bronze_file.booking_hotel_2026_09_15`""",
        """SELECT hotel_id, checkin, scraped_at, toString(price_idr), toString(review_score)
           FROM gold.mart_hotel_scraped""",
        (2, 3, 4),
    ),
    # 2.1.5 GMTI — `/v1/gmti/*` & `/v1/spasial` dulu membaca `lake.bronze_file.gmti_*`.
    (
        "mart_gmti/ibadah",
        "lake.bronze_file.gmti_ibadah (GMTI + titik spasial ibadah)",
        """SELECT id, name, jenis, tipologi, kota, kecamatan, address, lat, lon
           FROM lake.`bronze_file.gmti_ibadah`""",
        """SELECT id, nama, jenis, tipologi, kota, kecamatan, alamat, lat, lon
           FROM gold.mart_gmti WHERE kategori = 'ibadah'""",
        (7, 8),
    ),
    (
        "mart_gmti/tempat",
        "lake.bronze_file.gmti_tempat (GMTI pilar halal + titik spasial)",
        """SELECT id, name, pillar, kind, dataset, href, address, city, district, lat, lon, cert, note
           FROM lake.`bronze_file.gmti_tempat`""",
        """SELECT id, nama, pilar, jenis, dataset, href, alamat, kota, kecamatan, lat, lon, sertifikat, catatan
           FROM gold.mart_gmti WHERE kategori = 'tempat'""",
        (9, 10),
    ),
    (
        "mart_gmti_kecamatan",
        "lake.bronze_file.gmti_kecamatan (ringkasan per kecamatan)",
        """SELECT kecamatan, kota, geokey, toString(masjid), toString(mushalla), toString(total)
           FROM lake.`bronze_file.gmti_kecamatan`""",
        """SELECT kecamatan, kota, geo_key, toString(masjid), toString(mushalla), toString(total)
           FROM gold.mart_gmti_kecamatan""",
        (3, 4, 5),
    ),
    (
        "mart_gmti_tipologi",
        "lake.bronze_file.gmti_tipologi (ringkasan tipologi)",
        """SELECT tipologi, jenis, toString(count) FROM lake.`bronze_file.gmti_tipologi`""",
        """SELECT tipologi, jenis, toString(jumlah) FROM gold.mart_gmti_tipologi""",
        (2,),
    ),
    (
        "mart_gmti_capaian",
        "lake.bronze_file.gmti_capaian (teks capaian yang dikunci kontrak)",
        """SELECT nama, pemberi, tahun, tingkat, deskripsi FROM lake.`bronze_file.gmti_capaian`""",
        """SELECT nama, pemberi, tahun, tingkat, deskripsi FROM gold.mart_gmti_capaian""",
        (),
    ),
    # 2.1.3 Kuliner — 8 tabel sumber halaman restoran (`/v1/atlas/*`, dua halaman GCI).
    (
        "mart_kuliner/gci_kurasi",
        "lake.bronze_file.gci_venue_kurasi (GCI_RESTAURANTS kurasi)",
        """SELECT id, name, cuisine, area, city, address, hotel, tier, toString(rating),
                  toString(reviewcount), ratingsource, placeid, pricelevel, pricesource, needsverify
           FROM lake.`bronze_file.gci_venue_kurasi`""",
        """SELECT id, name, cuisine, area, city, address, hotel, tier, toString(rating),
                  toString(review_count), rating_source, place_id, price_level, price_source, needs_verify
           FROM gold.mart_kuliner WHERE cakupan = 'gci_kurasi'""",
        (8, 9),
    ),
    (
        "mart_kuliner/gci_osm",
        "lake.bronze_file.gci_venue_osm (GCI_OSM: restoran/cafe + hotel ★3/★4)",
        """SELECT id, name, cuisine, area, city, address, hotel, tier, toString(lat), toString(lng), osmid
           FROM lake.`bronze_file.gci_venue_osm`""",
        """SELECT id, name, cuisine, area, city, address, hotel, tier, toString(lat), toString(lng), osm_id
           FROM gold.mart_kuliner WHERE cakupan = 'gci_osm'""",
        (8, 9),
    ),
    (
        "mart_kuliner/gci_rating",
        "lake.bronze_file.gci_venue_rating (rating Google hasil enrich)",
        """SELECT id, found, placeid, toString(rating), toString(reviewcount), source
           FROM lake.`bronze_file.gci_venue_rating`""",
        """SELECT id, found, place_id, toString(rating), toString(review_count), source
           FROM gold.mart_kuliner WHERE cakupan = 'gci_rating'""",
        (3, 4),
    ),
    (
        "mart_kuliner/gci_alamat",
        "lake.bronze_file.gci_venue_alamat (alamat Google Places)",
        """SELECT id, address, found FROM lake.`bronze_file.gci_venue_alamat`""",
        """SELECT id, address, found FROM gold.mart_kuliner WHERE cakupan = 'gci_alamat'""",
        (),
    ),
    (
        "mart_kuliner/gci_harga",
        "lake.bronze_file.gci_venue_harga (price level)",
        """SELECT id, pricelevel, source, found FROM lake.`bronze_file.gci_venue_harga`""",
        """SELECT id, price_level, source, found FROM gold.mart_kuliner WHERE cakupan = 'gci_harga'""",
        (),
    ),
    (
        "mart_kuliner/gci_resto_hotel",
        "lake.bronze_file.gci_resto_hotel (nama restoran di dalam hotel)",
        """SELECT id, name, source FROM lake.`bronze_file.gci_resto_hotel`""",
        """SELECT id, name, source FROM gold.mart_kuliner WHERE cakupan = 'gci_resto_hotel'""",
        (),
    ),
    (
        "mart_kuliner/direktori_kurasi",
        "lake.bronze_file.restoran_kurasi (RESTAURANTS kurasi)",
        """SELECT id, name, cuisine, category, area, city, address, pricerange, pricenote,
                  toString(rating), toString(reviewcount), ratingsource, highlights, description,
                  sources, source, toString(lat), toString(lng)
           FROM lake.`bronze_file.restoran_kurasi`""",
        """SELECT id, name, cuisine, category, area, city, address, price_range, price_note,
                  toString(rating), toString(review_count), rating_source, highlights, description,
                  sources, source, toString(lat), toString(lng)
           FROM gold.mart_kuliner WHERE cakupan = 'direktori_kurasi'""",
        (9, 10, 16, 17),
    ),
    (
        "mart_kuliner/direktori_osm",
        "lake.bronze_file.restoran_osm (OSM_RESTAURANTS)",
        """SELECT id, name, cuisine, category, area, city, address, toString(lat), toString(lng),
                  osmid, phone, website
           FROM lake.`bronze_file.restoran_osm`""",
        """SELECT id, name, cuisine, category, area, city, address, toString(lat), toString(lng),
                  osm_id, phone, website
           FROM gold.mart_kuliner WHERE cakupan = 'direktori_osm'""",
        (7, 8),
    ),
    # 2.1.4 Event, MICE & Seni.
    (
        "mart_event_mice/pertunjukan",
        "lake.bronze_file.event_pertunjukan (GCI_EVENTS 2025–2026)",
        """SELECT id, name, category, date, venue, organizer, type, visitors, note, source
           FROM lake.`bronze_file.event_pertunjukan`""",
        """SELECT id, nama, kategori, tanggal, venue, penyelenggara, jenis, pengunjung, catatan, sumber
           FROM gold.mart_event_mice WHERE cakupan = 'pertunjukan'""",
        (),
    ),
    (
        "mart_event_mice/seni_venue",
        "lake.bronze_file.seni_venue (seni-venues.json)",
        """SELECT venue, wilayah, address, toString(lat), toString(lon), events, artists,
                  toString(eventcount), gold
           FROM lake.`bronze_file.seni_venue`""",
        """SELECT venue, kota, alamat, toString(lat), toString(lon), events, artists,
                  toString(event_count), gold
           FROM gold.mart_event_mice WHERE cakupan = 'seni_venue'""",
        (3, 4, 7),
    ),
    (
        "mart_event_mice/artis_tampil",
        "lake.bronze_file.artis_tampil_jakarta (JAKARTA_APPEARANCES)",
        """SELECT artist, years, venue, source FROM lake.`bronze_file.artis_tampil_jakarta`""",
        """SELECT nama, years, venue, sumber FROM gold.mart_event_mice WHERE cakupan = 'artis_tampil'""",
        (),
    ),
    (
        "mart_event_mice/artis_chart",
        "lake.bronze_sec.artis_top_global_chart (artis-top-global-chart.json)",
        """SELECT artis, toString(tahun), chart, toString(peringkat), negara_asal, sumber
           FROM lake.`bronze_sec.artis_top_global_chart`""",
        """SELECT nama, tahun, chart, toString(peringkat), negara, sumber
           FROM gold.mart_event_mice WHERE cakupan = 'artis_chart'""",
        (1, 3),
    ),
    # 2.1.6 Atlas & spasial — lapisan titik yang dulu dibundel `lib/spatial.ts`.
    (
        "mart_atlas_spasial/golf",
        "lake.bronze_file.golf (GOLF_COURSES)",
        """SELECT id, name, kind, city, coalesce(address, area), toString(lat), toString(lng)
           FROM lake.`bronze_file.golf`""",
        """SELECT id, nama, kategori, kota, alamat, toString(lat), toString(lon)
           FROM gold.mart_atlas_spasial WHERE cakupan = 'golf'""",
        (5, 6),
    ),
    (
        "mart_atlas_spasial/souvenir",
        "lake.bronze_file.souvenir (SOUVENIR_SHOPS)",
        """SELECT id, name, category, city, address, toString(lat), toString(lng), toString(rating)
           FROM lake.`bronze_file.souvenir`""",
        """SELECT id, nama, kategori, kota, alamat, toString(lat), toString(lon), toString(rating)
           FROM gold.mart_atlas_spasial WHERE cakupan = 'souvenir'""",
        (5, 6, 7),
    ),
    (
        "mart_atlas_spasial/seni",
        "lake.bronze_file.seni_venue (nama/wilayah/alamat/koordinat venue)",
        """SELECT venue, wilayah, address, toString(lat), toString(lon)
           FROM lake.`bronze_file.seni_venue`""",
        """SELECT nama, kota, alamat, toString(lat), toString(lon)
           FROM gold.mart_atlas_spasial WHERE cakupan = 'seni'""",
        (3, 4),
    ),
    (
        "mart_atlas_spasial/seni-id",
        "id titik `budaya-<i>` dari urutan sumber (0..n-1, unik)",
        """SELECT '0', toString(count() - 1), toString(count())
           FROM lake.`bronze_file.seni_venue`""",
        """SELECT toString(min(toUInt32(arrayElement(splitByChar('-', id), 2)))),
                  toString(max(toUInt32(arrayElement(splitByChar('-', id), 2)))),
                  toString(count(DISTINCT id))
           FROM gold.mart_atlas_spasial WHERE cakupan = 'seni'""",
        (0, 1, 2),
    ),
    (
        "mart_atlas_spasial/poi",
        "silver.atlas (POI gabungan Restoran/Souvenir/Nightlife/Pertunjukan)",
        """SELECT kategori, nama, wilayah, alamat, toString(rating)
           FROM silver.atlas""",
        """SELECT kategori, nama, kota, alamat, toString(rating)
           FROM gold.mart_atlas_spasial WHERE cakupan = 'poi'""",
        (4,),
    ),
]


def _payload(ch, cakupan: str) -> list[tuple[str, dict]]:
    rows = ch.query(
        f"SELECT kode, payload FROM gold.mart_gci_gpci_readiness WHERE cakupan = '{cakupan}' ORDER BY urut"
    ).result_rows
    return [(kode, json.loads(payload)) for kode, payload in rows]


def paritas_readiness(ch, detail: bool) -> list[dict]:
    """Kesiapan 28 indikator: metadata, benchmark, dan angka resmi Kearney.

    Sumber lama: `platform-v2/data/gci-gpci-indicators.json` (katalog indikator
    yang tayang) serta `lake.bronze_file.gci_gpci_benchmark` dan
    `lake.bronze_file.gci_kearney_resmi` yang dibaca Data API sebelum Fase 2.
    Kolom hasil hitung (`status`, `dataset`, `terbaru`) dibandingkan terpisah di
    `paritas_readiness_hitung` karena membutuhkan algoritma pemilihan dataset.
    """
    hasil: list[dict] = []
    berkas = ROOT / "platform-v2/data/gci-gpci-indicators.json"
    if not berkas.is_file():
        hasil.append(
            {
                "nama": "mart_gci_gpci_readiness/indikator",
                "sumber": str(berkas),
                "baris_lama": 0,
                "baris_baru": 0,
                "selisih": -1,
                "contoh": ["berkas indikator tidak ditemukan"],
            }
        )
    else:
        ind = json.loads(berkas.read_text(encoding="utf-8"))
        kiri = [
            (
                r["code"],
                r["framework"],
                r["name"],
                "true" if r["dataAvailable"] else "false",
                r["draftReadiness"],
                json.dumps(r["match"]),
                r.get("measure") or "",
                r.get("note") or "",
                "" if r.get("officialNo") is None else str(r["officialNo"]),
            )
            for r in ind
        ]
        kanan = baris(
            ch,
            """SELECT kode, framework, nama, if(data_tersedia = 1, 'true', 'false'),
                      draft_readiness, match, measure, catatan,
                      if(official_no IS NULL, '', toString(official_no))
               FROM gold.mart_gci_gpci_readiness WHERE cakupan = 'indikator' ORDER BY urut""",
        )
        hasil.append(
            bandingkan("mart_gci_gpci_readiness/indikator", "platform-v2/data/gci-gpci-indicators.json", kiri, kanan, (), detail)
        )

    # Benchmark: payload JSON vs baris Bronze yang dulu dibaca `_benchmark`.
    kiri = []
    for r in baris(
        ch,
        """SELECT metric_id, index_metric, index_source, unit, frontier_city, frontier_value,
                  coalesce(jakarta_value, ''), coalesce(jakarta_note, ''), target, data_needed
           FROM lake.`bronze_file.gci_gpci_benchmark`""",
    ):
        kiri.append((r[0],) + r[1:9] + (json.dumps(json.loads(r[9] or "[]"), sort_keys=True),))
    kanan = [
        (
            kode,
            p["indexMetric"],
            p["indexSource"],
            p["unit"],
            p["frontier"]["city"],
            p["frontier"]["value"],
            p["jakarta"]["value"] or "",
            p["jakarta"]["note"] or "",
            p["target"],
            json.dumps(p["dataNeeded"], sort_keys=True),
        )
        for kode, p in _payload(ch, "benchmark")
    ]
    hasil.append(
        bandingkan("mart_gci_gpci_readiness/benchmark", "lake.bronze_file.gci_gpci_benchmark", kiri, kanan, (), detail)
    )

    # Angka resmi Kearney: payload JSON vs baris Bronze.
    kiri = baris(
        ch,
        """SELECT indikator, coalesce(kategori, ''), toString(nilai), coalesce(satuan, ''),
                  toString(tahun), coalesce(sumber, ''), coalesce(pj, ''), coalesce(catatan, '')
           FROM lake.`bronze_file.gci_kearney_resmi`""",
    )
    kanan = [
        (
            p["indikator"],
            p["kategori"] or "",
            p["nilai"] or "",
            p["satuan"] or "",
            p["tahun"] or "",
            p["sumber"] or "",
            p["pj"] or "",
            p["catatan"] or "",
        )
        for kode, p in _payload(ch, "kearney")
    ]
    hasil.append(
        bandingkan("mart_gci_gpci_readiness/kearney", "lake.bronze_file.gci_kearney_resmi", kiri, kanan, (), detail)
    )
    return hasil


def paritas_ts(ch, detail: bool) -> list[dict]:
    """Bandingkan mart P1 dengan berkas TS statis yang dipensiunkan Fase 2.

    `lib/hotel.ts` (~61 KB) dihapus setelah `/gpci/hotel` membaca
    `gold.mart_akomodasi`; pembandingnya dibaca dari revisi git terakhir yang
    masih memuat berkas itu (`_ts_stat` → worktree/HEAD/origin/main).
    """
    hasil: list[dict] = []
    TS_HOTEL = "platform-v2/lib/hotel.ts"
    teks = _ts_stat(TS_HOTEL, wajib="HOTEL_REGISTRY")
    if teks is None:
        hasil.append(
            {
                "nama": "hotel.ts statis",
                "sumber": "berkas tidak ditemukan",
                "baris_lama": 0,
                "baris_baru": 0,
                "selisih": -1,
                "contoh": ["tidak dapat membaca berkas TS"],
            }
        )
        return hasil

    reg = _json_dari_ts(teks, "HOTEL_REGISTRY") or []
    kiri = [
        (
            r["nama"],
            r["jenis_usaha"],
            r["golongan"],
            str(r["kamar"]),
            r["alamat"],
            r["wilayah"],
            r["periode"],
        )
        for r in reg
    ]
    kanan = baris(
        ch,
        """SELECT nama, jenis_usaha, golongan, toString(kamar), alamat, wilayah, periode
           FROM gold.mart_akomodasi WHERE cakupan = 'registri'""",
    )
    hasil.append(bandingkan("HOTEL_REGISTRY (TS) vs mart", TS_HOTEL, kiri, kanan, (3,), detail))

    tpk = _json_dari_ts(teks, "HOTEL_TPK") or []
    kiri = [(r["periode"], r["bintang"], str(r["nilai"])) for r in tpk]
    kanan = baris(
        ch,
        """SELECT periode, bintang, toString(nilai)
           FROM gold.mart_akomodasi WHERE cakupan = 'tpk'""",
    )
    hasil.append(bandingkan("HOTEL_TPK (TS) vs mart", TS_HOTEL, kiri, kanan, (2,), detail))

    los = _json_dari_ts(teks, "HOTEL_LOS") or []
    kiri = [(r["periode"], r["bintang"], r["tamu"], str(r["nilai"])) for r in los]
    kanan = baris(
        ch,
        """SELECT periode, bintang, tamu, toString(nilai)
           FROM gold.mart_akomodasi WHERE cakupan = 'los'""",
    )
    hasil.append(bandingkan("HOTEL_LOS (TS) vs mart", TS_HOTEL, kiri, kanan, (3,), detail))
    return hasil


def main() -> int:
    detail = "--detail" in sys.argv
    ch = klien()
    hasil = [
        bandingkan(n, s, baris(ch, lama), baris(ch, baru), angka, detail)
        for n, s, lama, baru, angka in PEMERIKSAAN
    ]
    hasil += paritas_ts(ch, detail)
    hasil += paritas_readiness(ch, detail)

    gagal = 0
    lebar = max(len(h["nama"]) for h in hasil)
    print(f"{'mart'.ljust(lebar)}  {'lama':>8}  {'baru':>8}  {'selisih':>8}")
    for h in hasil:
        tanda = "OK  " if h["selisih"] == 0 else "BEDA"
        print(f"{h['nama'].ljust(lebar)}  {h['baris_lama']:>8}  {h['baris_baru']:>8}  {h['selisih']:>8}  {tanda}")
        for c in h["contoh"]:
            print(f"    {c}")
        if h["selisih"] != 0:
            gagal += 1
    print()
    print(f"{len(hasil)} pemeriksaan, {gagal} selisih bukan nol")
    return 0 if gagal == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
