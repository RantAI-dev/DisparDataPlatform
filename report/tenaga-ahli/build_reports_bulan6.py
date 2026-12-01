# -*- coding: utf-8 -*-
"""
Generator laporan bulan ke-6 November 2026 — laporan KUMULATIF (fokus: porting dan migrasi ke GitLab Disparekraf).

Setiap laporan tenaga ahli memuat dalam satu berkas:
  - rekapitulasi pelaksanaan bulan ke-1 s.d. ke-5 (diambil langsung dari
    MEMBERS di build_reports*.py bulan itu, termasuk bukti gambar dan tabelnya),
  - pelaksanaan dan bukti bulan ke-6 (November 2026).

Periode pekerjaan bulan ke-6: 1–30 November. Verifikasi: 2 Desember 2026 WIB.
Angka dan SQL sumber bulan ke-6 disimpan dalam verifikasi-bulan6.json.
Nomor "Gambar N" dihitung ulang otomatis per dokumen.
"""
import os
import re
import json
import importlib.util
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from PIL import Image

BASE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(BASE, "assets-bulan6")
OUTDIR = os.path.join(BASE, "bulan-6")


def _load(name, alias):
    spec = importlib.util.spec_from_file_location(alias, os.path.join(BASE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# Bulan sebelumnya — sumber rekapitulasi. Helper tampilan dipakai dari bulan 5.
B1 = _load("build_reports", "bulan1")
B2 = _load("build_reports_bulan2", "bulan2")
B3 = _load("build_reports_bulan3", "bulan3")
B4 = _load("build_reports_bulan4", "bulan4")
B5 = _load("build_reports_bulan5", "bulan5")

INK, GREY = B5.INK, B5.GREY
set_cell_bg, set_table_borders, cell_text = B5.set_cell_bg, B5.set_table_borders, B5.cell_text
para, heading, bullets, data_table, kop = B5.para, B5.heading, B5.bullets, B5.data_table, B5.kop

BULAN_LALU = [
    (1, "Juni 2026", B1),
    (2, "Juli 2026", B2),
    (3, "Agustus 2026", B3),
    (4, "September 2026", B4),
    (5, "Oktober 2026", B5),
]
SUB = "ABCDEF"

# Tabel bukti bulan 1–2 tidak memakai TABLES; catatan sumbernya disalin dari build() bulan itu.
TABEL_LAMA = {
    1: {
        "rest": (B1.REST_HEADER, B1.REST_ROWS, B1.REST_WIDTHS,
                 "Sumber: berkas deliverable data-restoran-GCI-jakarta.tsv (84 baris kurasi)."),
        "evt": (B1.EVT_HEADER, B1.EVT_ROWS, B1.EVT_WIDTHS,
                "Sumber: berkas deliverable data-pertunjukan-GCI-jakarta-2025.tsv (170 baris, 2025)."),
    },
    2: {
        "hal": (B2.HAL_HEADER, B2.HAL_ROWS, B2.HAL_WIDTHS,
                "Sumber: dataset Restoran & Zona KHAS Tersertifikasi Halal Jakarta (134 baris; crawl BPJPH/LPPOM MUI + geocode OSM/Nominatim)."),
        "evt": (B2.EVT_HEADER, B2.EVT_ROWS, B2.EVT_WIDTHS,
                "Sumber: dataset Jumlah Pengunjung Event Jakarta 2026 (804 baris); kolom lokasi diperkuat menjadi alamat, koordinat, dan sumber via geocoding + penelusuran web."),
        "wis": (B2.WIS_HEADER, B2.WIS_ROWS, B2.WIS_WIDTHS,
                "Sumber: dataset Wisatawan Mancanegara per Negara Asal (agregat Semester I 2026)."),
    },
}


def tabel_bulan(n, mod, kind):
    if n in TABEL_LAMA:
        return TABEL_LAMA[n][kind]
    return mod.TABLES[kind]


# ---------- helper tampilan khusus laporan kumulatif ----------

class Gambar:
    """Penomoran gambar berurutan untuk satu dokumen."""
    def __init__(self):
        self.n = 0

    def label(self, text):
        self.n += 1
        text = text.strip()
        if re.match(r"^Gambar\s+\d+\.", text):
            return re.sub(r"^Gambar\s+\d+\.", f"Gambar {self.n}.", text, count=1)
        return f"Gambar {self.n}. {text}"


def add_image(doc, path, caption, width_cm=15.5, max_h_cm=19.0):
    w_px, h_px = Image.open(path).size
    w = width_cm
    h = width_cm * h_px / w_px
    if h > max_h_cm:
        h = max_h_cm; w = max_h_cm * w_px / h_px
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6); p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(path, width=Cm(w), height=Cm(h))
    cap = doc.add_paragraph(); cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(10)
    r = cap.add_run(caption); r.italic = True; r.font.size = Pt(9)
    r.font.name = "Arial"; r.font.color.rgb = GREY


def realisasi_table(doc, rows, judul_kolom):
    t = doc.add_table(rows=1, cols=2); t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    set_table_borders(t)
    hdr = t.rows[0].cells
    cell_text(hdr[0], "Uraian Tugas (KAK)", bold=True, size=10, align=WD_ALIGN_PARAGRAPH.LEFT)
    cell_text(hdr[1], judul_kolom, bold=True, size=10, align=WD_ALIGN_PARAGRAPH.LEFT)
    for c in hdr: set_cell_bg(c, "d9d9d9")
    for tugas, real in rows:
        r = t.add_row().cells
        cell_text(r[0], tugas, size=9.5, align=WD_ALIGN_PARAGRAPH.LEFT)
        cell_text(r[1], real, size=9.5, align=WD_ALIGN_PARAGRAPH.LEFT)
    for row in t.rows:
        row.cells[0].width = Cm(6.6); row.cells[1].width = Cm(9.0)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def tabel_bukti(doc, judul, spec):
    para(doc, judul, bold=True, size=10.5, space_before=4, space_after=3, align=WD_ALIGN_PARAGRAPH.LEFT)
    data_table(doc, spec[0], spec[1], spec[2])
    para(doc, spec[3], size=8.5, italic=True, color=GREY, align=WD_ALIGN_PARAGRAPH.LEFT, space_after=8)


def subjudul(doc, text):
    p = heading(doc, text, size=11)
    p.paragraph_format.space_before = Pt(10)
    return p


def prepare_layout(doc):
    for i, table in enumerate(doc.tables):
        for row in table.rows:
            row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        if i < len(doc.tables) - 1 and table.rows:
            table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    signature = doc.tables[-1]
    paragraphs = [p for row in signature.rows for cell in row.cells for p in cell.paragraphs]
    for p in paragraphs[:-1]:
        p.paragraph_format.keep_with_next = True


def new_doc():
    doc = Document()
    st = doc.styles['Normal']; st.font.name = "Arial"; st.font.size = Pt(11)
    for section in doc.sections:
        section.top_margin = Cm(2.2); section.bottom_margin = Cm(2.0)
        section.left_margin = Cm(2.5); section.right_margin = Cm(2.2)
    return doc


def identitas(doc, rows):
    t = doc.add_table(rows=0, cols=2); set_table_borders(t, color="bfbfbf")
    for k, v in rows:
        row = t.add_row().cells
        cell_text(row[0], k, bold=True, size=10, align=WD_ALIGN_PARAGRAPH.LEFT); set_cell_bg(row[0], "eeeeee")
        cell_text(row[1], v, size=10, align=WD_ALIGN_PARAGRAPH.LEFT)
        row[0].width = Cm(4.8); row[1].width = Cm(10.8)
    doc.add_paragraph().paragraph_format.space_after = Pt(4)


def tanda_tangan(doc, kanan_atas, kanan_nama, kanan_jabatan):
    doc.add_paragraph().paragraph_format.space_after = Pt(6)
    sig = doc.add_table(rows=0, cols=2)
    r = sig.add_row().cells
    cell_text(r[0], "Mengetahui,\nPejabat Pembuat Komitmen", size=10.5, align=WD_ALIGN_PARAGRAPH.CENTER)
    cell_text(r[1], kanan_atas, size=10.5, align=WD_ALIGN_PARAGRAPH.CENTER)
    for _ in range(4): sig.add_row()
    r = sig.add_row().cells
    cell_text(r[0], "(  Bima Agung  )", bold=True, size=10.5, align=WD_ALIGN_PARAGRAPH.CENTER)
    cell_text(r[1], kanan_nama, bold=True, size=10.5, align=WD_ALIGN_PARAGRAPH.CENTER)
    r = sig.add_row().cells
    cell_text(r[0], "NIP. 197907162011011008", size=9.5, align=WD_ALIGN_PARAGRAPH.CENTER, color=GREY)
    cell_text(r[1], kanan_jabatan, size=9.5, align=WD_ALIGN_PARAGRAPH.CENTER, color=GREY)


# ---------- bukti terverifikasi bulan ke-6 ----------
with open(os.path.join(BASE, "verifikasi-bulan6.json"), encoding="utf-8") as f:
    EVIDENCE = json.load(f)
INV = EVIDENCE["inventory"]
GOLD = EVIDENCE["gold_marts"]["results"]
KMED = EVIDENCE["katalog_medallion"]
QUAL = EVIDENCE["quality_november"]
HIST = EVIDENCE["rowcount_history"]
KAR = EVIDENCE["quarantine"]
DAG = EVIDENCE["dagster"]
BARU = EVIDENCE["new_datasets_november"]
IND = EVIDENCE["indicators"]
PAR = EVIDENCE["parity"]
KONF = EVIDENCE["konform"]


def angka(value):
    return f"{value:,}".replace(",", ".")


LAKE_HEADER = ["Lapisan", "Bentuk penyimpanan", "Isi", "Jumlah"]
LAKE_ROWS = [
    ["Data mentah", "Format terbuka Apache Iceberg", "Tabel data primer, berkas, dan sekunder; tidak termasuk metadata", f'{INV["bronze_data_tables"]} tabel data'],
    ["Metadata mentah", "Tabel pendukung", "Metadata sumber; dihitung terpisah", f'{INV["bronze_meta_objects"]} tabel'],
    ["Data bersih (lama)", "Tampilan dan tabel bertipe", "Lapisan bersih yang dibaca aplikasi saat ini", f'{INV["silver_views"]} tampilan + {INV["silver_tables"]} tabel'],
    ["Data bersih SDI (baru)", "Tampilan bertipe", "Rumah baru data Satu Data Jakarta pada susunan medallion", f'{INV["silver_sdi_views"]} tampilan'],
    ["Data induk", "Dimensi dan fakta konform", "Kode baku wilayah, negara, periode, pintu masuk", f'{INV["konform_objects"]} objek'],
    ["Mart penyaji (lama)", "Tabel agregat", "Mart yang dibaca dashboard saat ini; tabel _baru tidak dihitung", f'{INV["serving_operational_marts"]} mart'],
    ["Mart penyaji medallion (baru)", "Tabel agregat", "Dibangun 25 November; belum dibaca aplikasi produksi", f'{INV["gold_marts"]} mart'],
]
LAKE_WIDTHS = [3.4, 3.3, 6.0, 2.9]

GOLD_DESC = {
    "mart_wisman": "Wisman per negara dan bulan", "mart_wisman_pintu": "Wisman per pintu masuk",
    "mart_wisnus": "Perjalanan wisnus", "mart_kunjungan_dtw": "Kunjungan daya tarik wisata",
    "mart_pdrb_ekraf": "PDRB ekonomi kreatif", "mart_target_rpjmd": "Target RPJMD",
    "mart_tenaga_kerja": "Tenaga kerja ekonomi kreatif", "mart_sertifikasi_sdm": "Sertifikasi SDM",
    "mart_akomodasi": "Akomodasi/hotel", "mart_hotel_scraped": "Uji pengumpulan data hotel",
    "mart_gmti": "Titik GMTI", "mart_gmti_capaian": "Capaian GMTI", "mart_gmti_kecamatan": "GMTI per kecamatan",
    "mart_gmti_tipologi": "Tipologi GMTI", "mart_kuliner": "Kuliner", "mart_event_mice": "Event dan MICE",
    "mart_atlas_spasial": "Atlas spasial", "mart_gci_gpci_readiness": "Kesiapan indikator GCI/GPCI",
    "mart_katalog_medallion": "Katalog lintas lapisan (lineage, mutu, domain)",
}
GOLD_HEADER = ["Mart penyaji medallion", "Isi", "Baris"]
GOLD_ROWS = [[n, GOLD_DESC[n], angka(v)] for n, v in sorted(GOLD.items())]
GOLD_WIDTHS = [5.2, 8.0, 2.4]

KMED_HEADER = ["Lapisan pada katalog medallion", "Jumlah objek"]
KMED_ROWS = [
    ["Data mentah (bronze)", angka(KMED["results"]["bronze"])],
    ["Data bersih SDI (silver_sdi)", angka(KMED["results"]["silver_sdi"])],
    ["Data bersih inti (silver_core)", angka(KMED["results"]["silver_core"])],
    ["Mart penyaji (gold)", angka(KMED["results"]["gold"])],
    ["Total entri katalog; domain baku", f'{angka(sum(KMED["results"].values()))} entri; {KMED["domain"]} domain'],
]
KMED_WIDTHS = [9.6, 6.0]

QUAL_HEADER = ["Pemeriksaan / riwayat", "Hasil dan periode"]
_lf = QUAL["last_full_day"]; _cu = QUAL["cumulative"]
QUAL_ROWS = [
    ["Lolos", angka(_lf["pass"]) + " pemeriksaan; 29 November 2026"],
    ["Peringatan", angka(_lf["warn"]) + " pemeriksaan; 29 November 2026"],
    ["Gagal", angka(_lf["fail"]) + " pemeriksaan; 29 November 2026"],
    ["Akumulasi 1–30 November", f'{angka(_cu["pass"])} lolos, {angka(_cu["warn"])} peringatan, {angka(_cu["fail"])} gagal'],
    ["Hari dengan catatan gerbang mutu", f'{QUAL["days_with_records"]} hari; tanpa catatan 23, 28, dan 30 November'],
    ["Catatan jumlah baris selama November", f'{angka(HIST["n"])} catatan pada {HIST["tabel"]} tabel, {HIST["hari"]} hari'],
    ["Karantina konversi tipe (run 1 Desember)", f'{KAR["groups"]} kelompok temuan, {KAR["rows"]} baris; tanpa catatan ganda'],
]
QUAL_WIDTHS = [7.0, 8.6]

DAGSTER_HEADER = ["Job penjadwal", "Hasil run 1–30 November", "Hari berhasil"]
_r, _b = DAG["refresh_lakehouse"], DAG["ops_backup_maintenance"]
DAGSTER_ROWS = [
    ["Pembaruan lake house (refresh_lakehouse)", f'{_r["SUCCESS"]} berhasil, {_r["FAILURE"]} gagal (23, 28, 30 November)', f'{_r["success_days"]} dari 30 hari'],
    ["Pencadangan dan pemeliharaan (ops_backup_maintenance)", f'{_b["SUCCESS"]} berhasil, {_b["FAILURE"]} gagal (2, 16, 17, 18, 30 November)', f'{_b["success_days"]} dari 30 hari'],
]
DAGSTER_WIDTHS = [5.6, 7.0, 3.0]

BARU_HEADER = ["Dataset", "Tabel bersih", "Baris"]
BARU_ROWS = [
    ["Fasilitasi HKI pelaku ekraf 2023–2026 (gabungan SDI 2023–2025 + nota monev TW I–III 2026)", "silver.fasilitasi_hki_ekraf_2023_2026", angka(BARU["results"]["fasilitasi_hki_ekraf_2023_2026"])],
    ["Sebaran pelaku ekonomi kreatif DKI Jakarta (EKRAF Hub)", "silver.sebaran_pelaku_ekraf_jakarta", angka(BARU["results"]["sebaran_pelaku_ekraf_jakarta"])],
]
BARU_WIDTHS = [7.2, 6.4, 2.0]

PARITAS_HEADER = ["Kelompok uji paritas", "Lulus", "Gagal", "Dilewati / catatan"]
PARITAS_ROWS = [
    ["Halaman (26 rute × 2 lebar layar)", str(PAR["halaman"]["lulus"]), str(PAR["halaman"]["gagal"]), f'{PAR["halaman"]["dilewati"]} (pengecualian P3)'],
    ["Interaksi (filter, tab, perbesar grafik)", str(PAR["interaksi"]["lulus"]), str(PAR["interaksi"]["gagal"]), str(PAR["interaksi"]["dilewati"])],
    ["Pengalihan alamat", str(PAR["redirect"]["lulus"]), str(PAR["redirect"]["gagal"]), "—"],
    ["Isi berkas ekspor CSV/XLSX", str(PAR["ekspor"]["lulus"]), str(PAR["ekspor"]["gagal"]), "EK-P14 diterima 3 Nov: isi identik, urutan baris berbeda"],
]
PARITAS_WIDTHS = [5.8, 1.6, 1.6, 6.6]

_wm, _wn, _ds, _tk = IND["wisman_mart"], IND["wisnus_kota"], IND["destinasi"], IND["tenaga_kerja"]
WIS_HEADER = ["Indikator", "Periode data", "Jumlah"]
WIS_ROWS = [
    ["Wisman Jakarta", "Januari–Desember 2025", angka(_wm["results"]["2025"]) + " kunjungan"],
    ["Wisman Jakarta", "Januari–Agustus 2026", angka(_wm["results"]["2026"]) + " kunjungan"],
    ["Perjalanan wisnus ke kota tujuan DKI", "Januari–Desember 2025", angka(_wn["results"]["2025"]) + " perjalanan"],
    ["Perjalanan wisnus ke kota tujuan DKI", "Januari–Mei 2026", angka(_wn["results"]["2026"]) + " perjalanan"],
    ["Kunjungan wisnus ke destinasi wisata", "Januari–Desember 2025", angka(_ds["wisnus_2025"]) + " kunjungan"],
    ["Kunjungan wisnus ke destinasi wisata", "Januari–September 2026", angka(_ds["wisnus_2026"]) + " kunjungan"],
    ["Tenaga kerja ekonomi kreatif DKI", f'{_tk["tahun"]}; kategori Total', angka(_tk["jumlah"]) + " orang"],
]
WIS_WIDTHS = [5.5, 5.0, 5.1]

DIM_HEADER = ["Dimensi induk", "Isi konform (2 Des)", "Dimensi _v2 untuk peralihan"]
_v2 = KONF["dim_v2_from_commit_9b37939"]
DIM_ROWS = [
    ["Negara", f'{angka(KONF["dim_negara"])} entri; {angka(KONF["dim_negara_kunci"])} kunci ejaan', f'{angka(_v2["negara"])} baris'],
    ["Wilayah", f'{angka(KONF["dim_wilayah"])} entri; {angka(KONF["dim_wilayah_kunci"])} kunci ejaan', f'{angka(_v2["wilayah"])} baris'],
    ["Pintu masuk", f'{KONF["dim_pintu_masuk"]} entri; {KONF["dim_pintu_masuk_kunci"]} kunci ejaan', f'{_v2["pintu"]} baris'],
    ["Periode", f'{angka(KONF["dim_periode"])} entri', f'{angka(_v2["periode"])} baris'],
    ["Nilai sumber tak cocok", f'{KONF["tak_cocok"]} baris', f'cakupan pencocokan {_v2["cakupan"]}'],
]
DIM_WIDTHS = [3.4, 6.6, 5.6]

PORT = EVIDENCE["porting"]
SYARAT_HEADER = ["Syarat Disparekraf", "Dipenuhi oleh", "Status"]
SYARAT_ROWS = [
    ["Backend Laravel 10, frontend Nuxt", f'{len(PORT["modul_backend"])} modul fitur Laravel ({", ".join(PORT["modul_backend"])}); {len(PORT["layer_frontend"])} layer Nuxt', "Selesai"],
    ["Arsitektur microservice; frontend hanya mengonsumsi API", "Nuxt → API Laravel → Data API; token layanan tidak pernah sampai ke browser", "Selesai"],
    ["Aturan API seragam: autentikasi dan log history di tiap modul", "Envelope respons seragam, token per klien, log history setiap request; 53 endpoint terdokumentasi", "Selesai"],
    ["Oracle 19c; instalasi dari dump SQL", "Oracle hanya untuk data milik aplikasi; dump DDL + seed dari migration; diuji di Oracle XE 18 dan 21", "Selesai"],
    ["CRON untuk mengambil data sendiri", "Job portal:sinkron harian 11.00 WIB (61 target) dan snapshot cadangan bila Data API mati", "Selesai"],
    ["Tidak boleh memakai metode PATCH", "Dijaga uji arsitektur otomatis", "Selesai"],
    ["Data diagram, flowchart, unit test semua skenario, manual book, dokumentasi API", "Dokumen serah terima dibangun satu perintah; ekspor PDF/DOCX", "Selesai"],
    ["Repositori pindah ke GitLab Disparekraf", "Dipecah menjadi dua repositori sesuai GitLab klien, masing-masing dengan pipeline CI", "Didorong ke GitLab"],
]
SYARAT_WIDTHS = [5.0, 7.8, 2.8]

KODE_HEADER = ["Repositori GitLab", "Isi", "Ukuran dan pengujian"]
_f, _t = PORT["files"], PORT["tests_final"]
KODE_ROWS = [
    ["kskpsi/service-data-statistik", "Backend Laravel, rekaman respons Data API untuk tes, dokumen serah terima, paket deploy; CI 6 job", f'{_f["php_backend"]} berkas PHP; {_t["pest"]} tes Pest'],
    ["kskpsi/front-end-data-statistik", "Frontend Nuxt; CI 4 job termasuk uji e2e lintas repositori", f'{_f["vue_ts_frontend"]} berkas Vue/TS; {_t["vitest"]} tes Vitest'],
    ["Keduanya", "Uji ujung ke ujung backend + frontend + Oracle", f'{_t["e2e_lintas_repo"]} skenario e2e; total {_f["total"]} berkas, ±{angka(_f["baris_kode_php_vue_ts_mjs"])} baris kode'],
]
KODE_WIDTHS = [4.6, 6.8, 4.2]

SRC = "Dibaca 2 Desember 2026 (00.30–01.30 WIB); kueri lengkap di verifikasi-bulan6.json."
TABLES = {
    "lake": (LAKE_HEADER, LAKE_ROWS, LAKE_WIDTHS, "Sumber Q1: SHOW TABLES FROM lake; SELECT database, engine, count() FROM system.tables. " + SRC + " Pembanding bulan 5 (30 Oktober): 293 tabel data mentah, 298 tampilan bersih, 0 mart medallion."),
    "gold": (GOLD_HEADER, GOLD_ROWS, GOLD_WIDTHS, "Sumber Q2: system.tables database gold; mart_katalog_medallion dihitung dengan count(). Mart dibangun 25 November oleh skrip medallion fase 0–3 pada cabang yang belum digabung; aplikasi produksi masih membaca mart penyaji lama. " + SRC),
    "kmed": (KMED_HEADER, KMED_ROWS, KMED_WIDTHS, "Sumber Q3: SELECT layer, count() FROM gold.mart_katalog_medallion GROUP BY layer; pembaruan terakhir 25 November 2026. " + SRC),
    "qual": (QUAL_HEADER, QUAL_ROWS, QUAL_WIDTHS, "Sumber Q4: _silver_meta.quality, hari penuh terakhir 29 November WIB dan akumulasi 1–30 November (2 dan 9 November memuat run ulang); Q5: _silver_meta.rowcount_history; Q6: _silver_meta.karantina (hanya menyimpan run terakhir). " + SRC),
    "dagster": (DAGSTER_HEADER, DAGSTER_ROWS, DAGSTER_WIDTHS, "Sumber Q7: GraphQL Dagster :13030 runsOrError, dihitung per tanggal mulai WIB 1–30 November. Hari tanpa run berhasil disebut eksplisit; keberhasilan pencadangan bukan bukti kemampuan pemulihan."),
    "baru": (BARU_HEADER, BARU_ROWS, BARU_WIDTHS, "Sumber Q8: SELECT count() FROM silver.<tabel>. Dataset ditambahkan pada commit 43dec61 (2 November) dan 864325d (8 November). " + SRC),
    "paritas": (PARITAS_HEADER, PARITAS_ROWS, PARITAS_WIDTHS, "Sumber Q9: docs/paritas/laporan-2026-11-02.md, run penuh 2 November 23.11 WIB, portal dibandingkan dengan https://dispar.rantai.dev; ambang lulus beda piksel ≤ 2% per halaman dan angka identik."),
    "wis": (WIS_HEADER, WIS_ROWS, WIS_WIDTHS, "Sumber Q10: serving.mart_wisman (sumber dashboard wisman); silver.wisnus_perjalanan_per_kota_tujuan; silver.jumlah_kunjungan_wisatawan_ke_obyek_wisata_menurut_lokasi_di_provinsi_dki_jakarta; silver.tenaga_kerja_ekraf_per_provinsi kode_wilayah 31. " + SRC + " Angka bukan realisasi bulan November 2026; perjalanan dan kunjungan bukan jumlah orang unik."),
    "syarat": (SYARAT_HEADER, SYARAT_ROWS, SYARAT_WIDTHS, "Sumber Q12: plans/2026-10-21-portal-SPEC.md §1 (syarat dari brief Disparekraf) dan tabel status plans/2026-10-21-portal-00-handoff.md; jumlah endpoint dari halaman /docs portal uji coba, 2 Desember 2026."),
    "kode": (KODE_HEADER, KODE_ROWS, KODE_WIDTHS, "Sumber Q13: git ls-files pada port/service-data-statistik dan port/front-end-data-statistik (isi sama dengan repositori GitLab), 2 Desember 2026; jumlah tes dari verifikasi commit 4e359f4 (1 Desember 2026); daftar job dari docs/ci-gitlab.md."),
    "dim": (DIM_HEADER, DIM_ROWS, DIM_WIDTHS, "Sumber Q11: system.tables database konform; SELECT count() FROM konform.tak_cocok. Kolom _v2 dari pesan commit 9b37939 (25 November) saat dibangun di server 148. " + SRC),
}

PERIODE = "Bulan ke-6 (Laporan Bulanan Keenam) — November 2026; memuat rekapitulasi bulan ke-1 s.d. ke-5"

PENDAHULUAN_UMUM = (
    "Laporan bulanan keenam ini memuat pelaksanaan kegiatan Penyediaan dan Pengelolaan Data Statistik "
    "Pariwisata Jakarta Tahun Anggaran 2026 untuk periode 1–30 November, sekaligus merangkum laporan "
    "bulan pertama sampai kelima dalam satu berkas sehingga perjalanan pekerjaan sejak Juni 2026 dapat "
    "dibaca utuh. Bulan keenam didominasi pekerjaan porting dan migrasi: seluruh kode platform data "
    "diporting ke susunan yang disyaratkan Disparekraf untuk integrasi di server Kominfo — backend "
    "Laravel 10, frontend Nuxt, basis data Oracle, aturan API seragam, dan dokumen serah terima — lalu "
    "dibuktikan menghasilkan angka yang sama dengan dashboard yang berjalan dan didorong ke repositori "
    "GitLab Disparekraf. Angka bulan keenam diperiksa pada 2 Desember 2026; tahun data indikator "
    "dibedakan dari periode pekerjaan."
)
REKAP_PENGANTAR = (
    "Bagian ini menyalin isi pokok laporan bulan ke-1 sampai ke-5 yang telah disampaikan: peran pada bulan "
    "itu, realisasi terhadap uraian tugas, bukti pelaksanaan, dan rencana tindak lanjut yang ditetapkan saat "
    "itu. Angka di dalamnya adalah angka pada tanggal verifikasi bulan bersangkutan dan tidak diperbarui; "
    "keadaan terkini dilaporkan pada bagian bulan ke-6. Nomor gambar disusun ulang berurutan untuk seluruh berkas."
)
RTL_UMUM = (
    "Rencana Desember adalah mendampingi tim Disparekraf memasang portal dari repositori GitLab ke server "
    "Kominfo, menjalankan pipeline CI di runner GitLab mereka dan uji penerimaan bersama Dinas, "
    "menggabungkan dan menerapkan susunan medallion setelah uji paritas, menerapkan pembatasan hak akses "
    "akun aplikasi, serta menutup celah bukti yang masih terbuka: uji pemulihan cadangan, uji terukur "
    "asisten Jakpar AI, dan penyelarasan sumber wisman. Pengembangan platform AI-Data diteruskan dengan "
    "menjaga keterlacakan angka sampai ke sumbernya."
)

CAPTION_URLS = {
    "01-portal-beranda.jpg": "http://192.168.18.148:13041/ (portal uji coba)",
    "02-portal-katalog.jpg": "http://192.168.18.148:13041/katalog (portal uji coba)",
    "03-portal-tenaga-kerja.jpg": "http://192.168.18.148:13041/dashboard/tenaga-kerja (portal uji coba)",
    "04-sebaran-pelaku-dashboard.jpg": "https://dispar.rantai.dev/dashboard/tenaga-kerja",
    "05-sebaran-pelaku-dataset.jpg": "https://dispar.rantai.dev/sdi/sebaran-pelaku-ekraf-jakarta",
    "06-hki-gabungan.jpg": "https://dispar.rantai.dev/sdi/fasilitasi-hki-ekraf-2023-2026",
    "07-spatial.jpg": "https://dispar.rantai.dev/spatial",
    "08-jakpar-ai.jpg": "https://dispar.rantai.dev/ai",
    "09-dagster-runs.jpg": "http://192.168.18.148:13030/runs (jaringan internal)",
    "10-portal-api-docs.jpg": "http://192.168.18.148:13041/docs (portal uji coba)",
    "11-portal-dataset.jpg": "http://192.168.18.148:13041/sdi/fasilitasi-hki-ekraf-2023-2026 (portal uji coba)",
}


def caption6(filename, text):
    return text + " Sumber: " + CAPTION_URLS[filename] + "; tangkapan layar 2 Desember 2026."


def render_bukti(doc, items, gbr, cap_fn, asset_dir, table_fn):
    for item in items:
        if item[0] == "img":
            fname = item[1]
            add_image(doc, os.path.join(asset_dir, fname), cap_fn(fname, gbr.label(item[2])))
        else:
            tabel_bukti(doc, item[1], table_fn(item[0]))


def rekap_bulan_lalu(doc, idx, gbr):
    for i, (n, nama_bulan, mod) in enumerate(BULAN_LALU):
        m = mod.MEMBERS[idx]
        subjudul(doc, f"{SUB[i]}.  Bulan ke-{n} — {nama_bulan}")
        para(doc, m["pendahuluan_peran"])
        para(doc, m["pelaksanaan_intro"])
        realisasi_table(doc, m["realisasi"], f"Realisasi Bulan ke-{n}")
        if m.get("bukti"):
            para(doc, "Bukti pelaksanaan bulan ke-%d. %s" % (n, m["bukti_intro"]), space_after=6)
            cap_fn = mod.caption if hasattr(mod, "caption") else (lambda f, t: t)
            render_bukti(doc, m["bukti"], gbr, cap_fn, mod.ASSETS, lambda k, n=n, mod=mod: tabel_bulan(n, mod, k))
        para(doc, "Rencana tindak lanjut yang ditetapkan pada bulan ke-%d: %s" % (n, m["rtl_peran"]),
             italic=True, size=10, color=GREY)


def build(meta, idx):
    doc = new_doc()
    gbr = Gambar()
    kop(doc, "LAPORAN PELAKSANAAN TUGAS TENAGA AHLI",
        "Kegiatan Penyediaan dan Pengelolaan Data Statistik Pariwisata Jakarta — Tahun Anggaran 2026")
    identitas(doc, [
        ("Nama Tenaga Ahli", "[Nama Tenaga Ahli]"),
        ("NIK / No. Kontrak", "[NIK / No. Kontrak]"),
        ("Jabatan / Posisi", meta["jabatan"]),
        ("Kualifikasi", meta["kualifikasi"]),
        ("Periode Laporan", PERIODE),
        ("Sub Kegiatan", "Perencanaan Daya Tarik Wisata Provinsi"),
        ("Lokasi", "Provinsi DKI Jakarta"),
    ])

    heading(doc, "I.  PENDAHULUAN")
    para(doc, PENDAHULUAN_UMUM)
    para(doc, meta["pendahuluan_peran"])

    heading(doc, "II.  URAIAN TUGAS")
    para(doc, "Sesuai Kerangka Acuan Kerja (KAK) kegiatan, uraian tugas untuk posisi ini adalah sebagai berikut:",
         space_after=4)
    bullets(doc, meta["uraian_tugas"], letters=True)

    heading(doc, "III.  REKAPITULASI PELAKSANAAN BULAN KE-1 SAMPAI KE-5")
    para(doc, REKAP_PENGANTAR)
    rekap_bulan_lalu(doc, idx, gbr)

    heading(doc, "IV.  PELAKSANAAN PEKERJAAN BULAN KE-6 (NOVEMBER 2026)")
    para(doc, meta["pelaksanaan_intro"])
    realisasi_table(doc, meta["realisasi"], "Realisasi Bulan ke-6")

    heading(doc, "V.  BUKTI PELAKSANAAN BULAN KE-6")
    para(doc, meta["bukti_intro"], space_after=6)
    render_bukti(doc, meta["bukti"], gbr, caption6, ASSETS, lambda k: TABLES[k])

    heading(doc, "VI.  RENCANA TINDAK LANJUT — PENGEMBANGAN PLATFORM AI-DATA")
    para(doc, RTL_UMUM)
    para(doc, meta["rtl_peran"])

    heading(doc, "VII.  PENUTUP")
    para(doc, meta["penutup"])

    tanda_tangan(doc, "Jakarta, ......................... 2026\nTenaga Ahli yang bersangkutan",
                 "(  [Nama Tenaga Ahli]  )", meta["jabatan"])

    os.makedirs(OUTDIR, exist_ok=True)
    out = os.path.join(OUTDIR, meta["filename"] + ".docx")
    prepare_layout(doc)
    doc.save(out)
    print("wrote", out, "-", gbr.n, "gambar")


# Identitas tetap (jabatan, kualifikasi, uraian tugas) dibawa apa adanya dari bulan 5.
_TETAP = {m["filename"]: m for m in B5.MEMBERS}


def _m(filename, **isi):
    t = _TETAP[filename]
    return dict(filename=filename, jabatan=t["jabatan"], kualifikasi=t["kualifikasi"],
                uraian_tugas=t["uraian_tugas"], **isi)


MEMBERS = [
    _m("01-PM-Analisis-Data-Dashboard",
       pendahuluan_peran="Pada bulan keenam, Project Manager memimpin porting dan migrasi platform data ke susunan yang disyaratkan Disparekraf untuk integrasi di server Kominfo. Pekerjaan dipecah menjadi rencana kerja Data API (01–06) dan portal (10–19), dikendalikan dengan uji kesamaan angka terhadap dashboard yang berjalan, lalu kodenya diserahkan ke repositori GitLab Disparekraf.",
       pelaksanaan_intro="Realisasi November ditelusuri dari riwayat Git (27 commit dan delapan pull request yang digabung pada 1–30 November, ditambah penyesuaian akhir untuk GitLab pada 1 Desember), tabel status rencana kerja porting, dan pemeriksaan sistem pada 2 Desember 2026.",
       realisasi=[
           ["Perencanaan dan pembagian pekerjaan", "Memetakan delapan syarat Disparekraf (Laravel 10, Nuxt, microservice, aturan API, Oracle 19c, CRON, larangan PATCH, dokumen, GitLab) ke rencana kerja 01–06 dan 10–19; seluruh rencana porting selesai dan digabung (PR #37 dan #51, 3 November)."],
           ["Pelaporan progres dan pembaruan", "Menjalankan revisi Dinas November (8 November) pada aplikasi berjalan dan portal hasil porting sekaligus, sehingga kedua versi tetap sama saat serah terima."],
           ["Pengendalian mutu keluaran", "Menetapkan uji paritas sebagai syarat serah terima; keputusan 3 November: seluruh halaman, interaksi, dan pengalihan lulus, satu ekspor diterima karena isinya identik dan hanya urutan barisnya berbeda."],
           ["Pengelolaan risiko dan eskalasi", "Karena server Kominfo belum siap, portal hasil porting dipasang di server uji 148 (16 November) agar Dinas dapat mencoba lebih awal. Kode dipecah menjadi dua repositori sesuai GitLab Disparekraf dan pipeline CI disesuaikan dengan runner GitLab sebelum didorong."],
       ],
       bukti_intro="Bukti berikut menunjukkan pemenuhan syarat integrasi Disparekraf, isi repositori yang diserahkan, hasil uji paritas, dan portal hasil porting yang berjalan di server uji.",
       bukti=[
           ("syarat", "Pemenuhan syarat integrasi Disparekraf:"),
           ("kode", "Repositori GitLab yang diserahkan:"),
           ("paritas", "Hasil uji paritas portal hasil porting terhadap dashboard yang berjalan:"),
           ("img", "01-portal-beranda.jpg", "Gambar 1. Beranda portal hasil porting (Laravel + Nuxt) di server uji 148."),
       ],
       rtl_peran="Pada Desember, Project Manager perlu mendampingi tim Disparekraf memasang portal dari GitLab ke server Kominfo, memastikan pipeline CI berjalan di runner mereka, menyusun jadwal uji penerimaan bersama Dinas, serta menjadwalkan penerapan susunan medallion setelah migrasi stabil.",
       penutup="Pekerjaan November menuntaskan porting platform ke susunan yang disyaratkan Disparekraf dan menyerahkannya ke GitLab mereka, dengan bukti bahwa angkanya sama dengan dashboard yang dipakai Dinas. Pemasangan di server Kominfo dan uji penerimaan menjadi pekerjaan Desember."),
    _m("02-Database-Administrator",
       pendahuluan_peran="Database Administrator pada bulan keenam menyiapkan sisi basis data migrasi: skema Oracle untuk data milik aplikasi portal, dump SQL agar dapat dipasang di Oracle 19c Kominfo, jalur deploy yang dapat dibalik, serta tetap menjaga operasi harian lake house yang menjadi sumber data portal.",
       pelaksanaan_intro="Realisasi ditelusuri dari migration dan skrip dump di repositori service-data-statistik, skrip deploy dan runbook pada riwayat Git November, catatan run penjadwal Dagster 1–30 November, dan pemeriksaan gudang data pada 2 Desember 2026.",
       realisasi=[
           ["Struktur basis data statistik", "Merancang skema Oracle khusus data milik aplikasi (pengguna layanan, token akses, log history, catatan job, snapshot, cache); data pariwisata tetap di lake house dan tidak disalin ke server Kominfo."],
           ["Skema, indeks, dan constraint", "Menyesuaikan skema dengan batasan Oracle: kunci memakai sequence + trigger, nama objek maksimal 30 karakter, tes backend berjalan di Oracle XE sungguhan; migrasi diuji naik–turun–naik di Oracle XE 21."],
           ["Loading dan instalasi", "Menyediakan dump DDL + seed yang dihasilkan dari migration agar tim Disparekraf dapat memasang basis data dari berkas SQL; pipeline GitLab memeriksa dump ke skema kosong."],
           ["Tata kelola akses dan keamanan", "Token per klien (frontend, admin, layanan); token tidak pernah dikirim ke browser; log history mencatat setiap request dengan retensi 180 hari. Akses portal ke data hanya melalui Data API yang hanya-baca."],
           ["Backup, recovery, dan operasi", "Snapshot cadangan respons membuat portal tetap menampilkan data saat Data API mati (diuji per halaman). Skrip deploy Data API, Dagster, dan portal punya mode cek dan pembalikan otomatis. Pembaruan lake house berhasil 27 dari 30 hari; pencadangan 25 hari."],
           ["Dokumentasi basis data", "Diagram data portal dibangkitkan dari DDL dump dan dicocokkan dengan migration; panduan operasi mencakup pemulihan saat Data API mati dan rotasi token. Uji pemulihan cadangan lake house belum tercatat pada November."],
       ],
       bukti_intro="Bukti berikut berasal dari repositori yang diserahkan dan dari riwayat penjadwal yang dibaca 2 Desember 2026.",
       bukti=[
           ("kode", "Repositori GitLab beserta pengujiannya:"),
           ("dagster", "Catatan run penjadwal lake house selama November:"),
           ("img", "09-dagster-runs.jpg", "Gambar 1. Riwayat run penjadwal akhir November: pembaruan lake house pukul 09.00 dan pencadangan pukul 11.00 WIB, termasuk run gagal 28 dan 30 November."),
       ],
       rtl_peran="DBA perlu mendampingi pemasangan dump SQL di Oracle 19c Kominfo dan memeriksa hasil migrasinya, menelusuri kegagalan run 16–18, 23, 28, dan 30 November, serta melaksanakan uji pemulihan cadangan lake house yang terdokumentasi.",
       penutup="Sisi basis data migrasi siap dipasang: skema Oracle sesuai batasan server tujuan, dump SQL tersedia, dan deploy dapat dibalik. Kegagalan run yang masih terjadi dicatat terbuka dan menjadi prioritas Desember."),
    _m("03-MDM-Specialist",
       pendahuluan_peran="MDM Specialist pada bulan keenam memastikan aturan data induk dan metadata ikut terporting utuh ke portal Disparekraf: rujukan wilayah, sumber per baris, dan katalog harus menghasilkan hasil yang sama di aplikasi lama dan portal baru. Bersamaan, data induk disiapkan untuk susunan medallion.",
       pelaksanaan_intro="Pelaksanaan ditelusuri dari registri sumber, kontrak Data API, kode portal, dan pemeriksaan isi gudang data pada 2 Desember 2026.",
       realisasi=[
           ["Kebijakan dan standar master data", "Menetapkan 11 domain baku untuk setiap sumber pada registri; entri ganda dan turunan dipindahkan ke daftar abaikan dengan alasan tertulis (112 sumber, 26 abaikan)."],
           ["Konsolidasi dan verifikasi", "Menerapkan satu aturan penentuan wilayah titik peta dari koordinat (poligon kecamatan) di tiga tempat sekaligus — aplikasi berjalan, Data API, dan portal Nuxt — sehingga hasil porting tidak menyimpang; koordinat empat lokasi dikoreksi."],
           ["Metadata bagi dashboard", "Memindahkan metadata sumber spesifik per baris ke kontrak Data API (sumber_detail, sumber_label) sehingga portal menampilkan asal data yang sama; entri SDI kosong diberi label \"Belum ada data di SDI\"."],
           ["Pemeliharaan master data", "Menyiapkan dimensi pengganti negara, wilayah, pintu masuk, dan periode untuk medallion dengan cakupan pencocokan 100% dan katalog lintas lapisan 644 entri."],
           ["Kualitas dan tata kelola", "Catatan karantina tidak lagi berlipat saat run ulang: run 1 Desember berisi 177 baris untuk 177 kelompok temuan (bulan 5: 672 baris untuk 175 kelompok)."],
       ],
       bukti_intro="Bukti berikut berasal dari lapisan konform dan katalog medallion yang dibaca 2 Desember 2026, serta peta Spatial setelah aturan wilayah diseragamkan.",
       bukti=[
           ("dim", "Data induk dan dimensi pengganti:"),
           ("kmed", "Isi katalog lintas lapisan (medallion):"),
           ("img", "07-spatial.jpg", "Gambar 1. Peta Spatial setelah wilayah titik dihitung dari koordinat; aturan yang sama dipakai portal hasil porting."),
       ],
       rtl_peran="MDM Specialist perlu memeriksa bahwa metadata dan katalog tampil sama setelah portal terpasang di server Kominfo, menjalankan peralihan dimensi medallion, dan menyimpan riwayat karantina per tanggal.",
       penutup="Aturan data induk dan metadata terporting utuh sehingga portal Disparekraf menampilkan rujukan wilayah dan asal data yang sama dengan aplikasi berjalan. Data induk untuk susunan medallion juga telah disiapkan."),
    _m("04-BI-Developer-1",
       pendahuluan_peran="BI Developer pada bulan keenam memporting seluruh tampilan dashboard dari Next.js ke Nuxt sesuai syarat Disparekraf, dengan target tata letak, warna, teks, angka, dan perilaku interaksi yang sama persis, lalu menerapkan revisi Dinas pada kedua versi.",
       pelaksanaan_intro="Realisasi diperiksa pada portal hasil porting di server uji 148 dan dispar.rantai.dev pada 2 Desember 2026, serta pada laporan uji paritas 2 November.",
       realisasi=[
           ["Koneksi dashboard ke basis data", "Frontend Nuxt hanya mengonsumsi API Laravel melalui proxy server; Laravel membaca Data API. Tidak ada koneksi langsung dari browser ke basis data maupun ke Data API."],
           ["Dashboard interaktif", "Memporting 26 halaman (dataset, dashboard statistik, indikator GCI/GPCI, atlas, GMTI, spasial) ke 9 layer Nuxt, termasuk grafik, perbesar grafik, filter, dan ekspor; asisten Jakpar AI ikut diporting awal Desember."],
           ["Visualisasi konsisten dengan metadata", "Kesamaan tampilan diuji otomatis pada lebar 1440 dan 390 piksel dengan ambang beda ≤ 2% per halaman dan angka identik; 111 uji halaman lulus. Kolom Sumber Data dan grafik sebaran pelaku ekraf diterapkan di kedua versi."],
           ["Pemeliharaan dashboard", "Memperbaiki peta Spatial setelah pemeriksaan 4–6 November dan menyaring tautan berbahaya yang berasal dari data pada portal sebelum diserahkan."],
           ["Panduan pemanfaatan dashboard", "Menyusun manual pengguna 26 halaman dengan tangkapan layar yang dibangkitkan otomatis dari portal."],
       ],
       bukti_intro="Tangkapan layar berikut diambil dari portal hasil porting dan sistem publik pada 2 Desember 2026.",
       bukti=[
           ("img", "03-portal-tenaga-kerja.jpg", "Gambar 1. Dashboard tenaga kerja pada portal hasil porting (Nuxt); angka sama dengan dashboard yang berjalan."),
           ("img", "11-portal-dataset.jpg", "Gambar 2. Halaman detail dataset pada portal hasil porting, lengkap dengan pembuat grafik, filter, dan ekspor."),
           ("img", "02-portal-katalog.jpg", "Gambar 3. Katalog Data pada portal hasil porting."),
           ("img", "04-sebaran-pelaku-dashboard.jpg", "Gambar 4. Revisi Dinas pada dashboard berjalan: grafik sebaran pelaku ekraf DKI dari EKRAF Hub."),
       ],
       rtl_peran="BI Developer perlu memeriksa tampilan portal setelah terpasang di server Kominfo, menindaklanjuti masukan Dinas dari portal uji coba, dan mengulang uji paritas setelah dashboard dialihkan ke susunan medallion.",
       penutup="Seluruh tampilan dashboard telah diporting ke Nuxt dan terbukti sama dengan versi yang berjalan. Revisi Dinas diterapkan pada keduanya sebelum kode diserahkan ke GitLab."),
    _m("05-Data-Engineer-2",
       pendahuluan_peran="Data Engineer pada bulan keenam menyiapkan jalur data untuk portal hasil porting: Data API menjadi satu-satunya pintu dari server Kominfo ke lake house, dengan kontrak tertulis dan rekaman respons untuk pengujian. Bersamaan, data baru sesuai permintaan Dinas dimuat dan susunan medallion dibangun di server.",
       pelaksanaan_intro="Pelaksanaan ditelusuri dari riwayat perubahan Data API, pipeline, dan dataset November, catatan run penjadwal Dagster, serta jumlah baris tabel yang dibaca 2 Desember 2026.",
       realisasi=[
           ["Pipeline integrasi (ETL/ELT)", "Menyelesaikan Data API (FastAPI, hanya-baca) untuk seluruh fitur portal — dataset, dashboard, indikator, atlas, GMTI, spasial — dan menambahkan pengosongan cache Data API di akhir pembaruan harian lake house. Pembaruan harian berhasil 27 dari 30 hari."],
           ["Pembersihan dan standardisasi", "Memperbaiki pembacaan angka berformat Indonesia (titik ribuan, koma desimal) di portal dan aplikasi berjalan sekaligus agar hasil porting tidak membawa kesalahan lama."],
           ["Integrasi multi-sumber", "Memuat dua dataset permintaan Dinas: fasilitasi HKI 2023–2026 (993 baris, gabungan SDI dan nota monev TW I–III 2026) dan sebaran pelaku ekraf DKI dari EKRAF Hub (2.016 baris)."],
           ["Standar metadata dan ketertelusuran", "Kontrak OpenAPI Data API dibekukan untuk portal; respons nyata direkam sebagai bahan uji sehingga pipeline GitLab tidak memerlukan akses ke lake house maupun token."],
           ["Keamanan dan tata kelola", "Data API memakai akun gudang data hanya-baca dan token terpisah per klien; halaman dokumentasi interaktif dimatikan di produksi. Susunan medallion (296 tampilan silver_sdi, 19 mart gold) dibangun di server 25 November dan belum dibaca aplikasi."],
       ],
       bukti_intro="Tabel jumlah baris diambil pada 2 Desember 2026. Tangkapan layar menunjukkan dataset baru pada portal hasil porting dan aplikasi publik.",
       bukti=[
           ("baru", "Dataset baru November dan jumlah baris tabel bersih:"),
           ("qual", "Catatan pengolahan data selama November:"),
           ("img", "11-portal-dataset.jpg", "Gambar 1. Dataset fasilitasi HKI 2023–2026 dibaca portal hasil porting melalui Data API."),
           ("img", "05-sebaran-pelaku-dataset.jpg", "Gambar 2. Dataset sebaran pelaku ekonomi kreatif DKI Jakarta dari EKRAF Hub."),
       ],
       rtl_peran="Data Engineer perlu memastikan portal di server Kominfo dapat menjangkau Data API melalui alamat publiknya, menelusuri kegagalan pembaruan 23, 28, dan 30 November, serta mengalihkan Data API ke susunan medallion setelah peninjauan.",
       penutup="Jalur data portal hasil porting tersedia dan teruji: Data API menyajikan seluruh fitur dari lake house tanpa membuka akses tulis. Data baru permintaan Dinas sudah tayang di kedua versi."),
    _m("06-Data-Analyst",
       pendahuluan_peran="Data Analyst pada bulan keenam bertugas membuktikan bahwa porting tidak mengubah angka: portal baru dibandingkan halaman demi halaman, interaksi demi interaksi, dan berkas ekspor sel demi sel terhadap dashboard yang dipakai Dinas, serta setiap skenario diberi unit test.",
       pelaksanaan_intro="Hasil diambil dari laporan paritas otomatis run penuh 2 November, verifikasi pengujian pada commit serah terima 1 Desember, dan kueri ke sumber dashboard pada 2 Desember 2026.",
       realisasi=[
           ["Dataset pelaporan dan visualisasi", "Menyusun suite paritas: 26 rute dan 6 pengalihan pada dua lebar layar, 28 kode indikator, seluruh tahun event, interaksi filter/tab/perbesar, dan isi berkas ekspor per sel."],
           ["Kualitas dan keakuratan data", "Run penuh 2 November: 111 halaman, 81 interaksi, dan 16 pengalihan lulus tanpa gagal; satu ekspor berbeda urutan baris dengan isi identik dan diterima pemilik 3 November."],
           ["Unit test semua skenario", "Setiap skenario uji memiliki tes yang diperiksa otomatis; pada serah terima tercatat 328 tes backend, 148 tes frontend, dan 114 skenario ujung ke ujung lulus."],
           ["Laporan indikator", "Memperbarui rekap: wisman 2026 Januari–Agustus 1.910.988 kunjungan, kunjungan wisnus ke destinasi Januari–September 2026 23.593.918; mencatat bahwa tampilan wisman per bulan masih berhenti April 2026."],
       ],
       bukti_intro="Tabel berikut memuat sumber yang dibaca; angka indikator bukan realisasi bulan November 2026.",
       bukti=[
           ("paritas", "Hasil uji paritas portal hasil porting terhadap dashboard yang berjalan:"),
           ("kode", "Pengujian pada repositori yang diserahkan:"),
           ("wis", "Rekap indikator terpilih dengan periode eksplisit:"),
       ],
       rtl_peran="Data Analyst perlu mengulang uji paritas terhadap portal yang terpasang di server Kominfo, menyusun set pertanyaan uji terukur untuk Jakpar AI, dan memastikan rekap wisman memakai satu sumber setelah diselaraskan.",
       penutup="Porting terbukti tidak mengubah angka yang dilihat Dinas, dan setiap skenario memiliki tes yang ikut diserahkan. Uji yang sama akan diulang di server tujuan."),
    _m("07-Business-Analyst-1",
       pendahuluan_peran="Business Analyst pada bulan keenam menerjemahkan syarat integrasi Disparekraf menjadi spesifikasi porting, menyusun dokumen serah terima yang diminta, dan berkoordinasi agar kode dapat diterima di GitLab dan server Kominfo.",
       pelaksanaan_intro="Kebutuhan ditelusuri dari brief Disparekraf dalam spesifikasi portal, dokumen serah terima di repositori service-data-statistik, dan sistem yang diperiksa pada 2 Desember 2026.",
       realisasi=[
           ["Kondisi as-is dan to-be", "Memetakan kondisi berjalan (Next.js membaca lake house langsung) ke kondisi tujuan Disparekraf (Nuxt → Laravel → Data API, Oracle untuk data aplikasi) beserta batas cakupan."],
           ["Gap analysis dan rekomendasi", "Menyusun delapan syarat dari brief Disparekraf beserta cara pemenuhannya; seluruhnya terpenuhi pada serah terima."],
           ["Spesifikasi tata kelola", "Menetapkan aturan API seragam (envelope respons, autentikasi token, log history tiap modul, tanpa PATCH) dan mendokumentasikan 53 endpoint pada halaman dokumentasi API."],
           ["Dokumentasi requirement, alur, dan use case", "Menyusun data diagram, flowchart delapan fitur, kamus data per endpoint, skenario uji per fitur, manual pengguna 26 halaman, panduan admin, dan panduan operasi."],
           ["Koordinasi pemangku kepentingan", "Menyesuaikan susunan kode dengan dua repositori GitLab Disparekraf (kskpsi/service-data-statistik dan kskpsi/front-end-data-statistik) dan menulis panduan pengaturan CI GitLab (registry, izin job token, runner)."],
           ["Roadmap implementasi", "Menyiapkan paket deploy netral untuk server Kominfo dan portal uji coba di server 148 agar masukan Dinas dapat dihimpun sebelum pemasangan."],
       ],
       bukti_intro="Bukti berikut menunjukkan pemenuhan syarat dan dokumentasi API pada portal hasil porting, 2 Desember 2026.",
       bukti=[
           ("syarat", "Pemenuhan syarat integrasi Disparekraf:"),
           ("img", "10-portal-api-docs.jpg", "Gambar 1. Dokumentasi API portal hasil porting: 53 endpoint dengan token layanan dan format respons seragam."),
       ],
       rtl_peran="Business Analyst perlu menyusun skenario uji penerimaan bersama Dinas, menghimpun masukan dari portal uji coba, dan melengkapi kolom arti pada kamus data yang masih kosong.",
       penutup="Syarat integrasi Disparekraf telah diterjemahkan menjadi kode dan dokumen yang diserahkan melalui GitLab. Uji penerimaan bersama Dinas menjadi langkah berikutnya."),
]


# ---------------- laporan utama ----------------

REKAP_HEADER = ["Bulan", "Fokus dan capaian utama"]
REKAP_ROWS = [
    ["Ke-1 — Juni 2026", "Fondasi data indikator GCI (inventaris restoran dan keberagaman kuliner internasional, pertunjukan musik dan acara budaya) beserta dashboard percontohan."],
    ["Ke-2 — Juli 2026", "Platform data berjalan mandiri di infrastruktur Dinas (dispar.rantai.dev); data baru wisata halal, wisman, kuliner, seni pertunjukan; pengayaan lokasi event menjadi alamat dan koordinat."],
    ["Ke-3 — Agustus 2026", "Lake house tiga lapis berjalan otomatis harian dengan gerbang mutu dan karantina; aplikasi membaca lake house; dokumentasi REST API; buku Statistika Pariwisata Perkotaan terbit."],
    ["Ke-4 — September 2026", "Dashboard statistik pariwisata dan ekonomi kreatif, integrasi statistik resmi, perluasan dataset sekunder, antarmuka asisten AI, dan dokumentasi operasional."],
    ["Ke-5 — Oktober 2026", "Pemuatan harian berbasis registri, pencadangan harian, data induk wilayah/negara/periode, dua belas dataset baru, katalog terkonsolidasi, layanan data untuk portal baru, dan spesifikasi pemindahan portal."],
    ["Ke-6 — November 2026", "Porting dan migrasi: seluruh platform diporting ke Laravel + Nuxt + Oracle sesuai syarat Disparekraf, lulus uji paritas, diuji coba di server 148, dan diserahkan ke dua repositori GitLab Disparekraf; revisi Dinas dan dua dataset baru."],
]
REKAP_WIDTHS = [3.6, 12.0]

CAPAIAN_HEADER = ["Keluaran November", "Wujud dan bukti", "Status"]
CAPAIAN_ROWS = [
    ["Porting backend ke Laravel 10", "8 modul fitur, aturan API seragam, log history, token per klien, Oracle untuk data aplikasi", "Selesai; diserahkan"],
    ["Porting frontend ke Nuxt", "26 halaman di 9 layer; hanya mengonsumsi API Laravel", "Selesai; diserahkan"],
    ["Data API untuk integrasi", "Pintu hanya-baca dari server Kominfo ke lake house; kontrak OpenAPI; cache dikosongkan setiap pembaruan", "Berjalan; status ok 2 Desember"],
    ["Uji paritas terhadap dashboard berjalan", "Halaman 111/0, interaksi 81/0, pengalihan 16/0, ekspor 13/1 (EK-P14 diterima)", "Selesai; Q9"],
    ["Unit test semua skenario", "328 tes backend, 148 tes frontend, 114 skenario ujung ke ujung", "Lulus pada serah terima"],
    ["Dokumen serah terima", "Data diagram, flowchart, kamus data, manual pengguna/admin/operasi, dokumentasi 53 endpoint", "Selesai"],
    ["Migrasi ke GitLab Disparekraf", "Dua repositori dengan pipeline CI yang disesuaikan untuk runner GitLab; paket deploy dan panduan", "Didorong ke GitLab"],
    ["Portal uji coba di server 148", "Backend, frontend, dan Oracle XE sendiri; dipasang 16 November", "Berjalan; diperiksa 2 Desember"],
    ["Revisi Dinas dan dataset baru", "Sumber data spesifik, HKI 2023–2026 (993 baris), sebaran pelaku ekraf (2.016 baris), Jakpar AI", "Tayang di kedua versi"],
    ["Susunan medallion (pendukung)", "silver_sdi 296 tampilan, 19 mart gold, katalog 644 entri", "Terbangun di server; belum dibaca aplikasi"],
]
CAPAIAN_WIDTHS = [4.2, 8.0, 3.4]

KENDALA_HEADER = ["Kendala / risiko", "Dampak", "Tindakan dan mitigasi"]
KENDALA_ROWS = [
    ["Server Kominfo belum siap saat porting selesai", "Portal belum dapat dipakai di lingkungan tujuan", "Portal uji coba di server 148 untuk menghimpun masukan; paket deploy dan panduan diserahkan bersama kode."],
    ["Lingkungan CI GitLab berbeda dengan lingkungan pengembangan", "Job dengan Oracle sempat kehabisan waktu dan gagal terdaftar di runner ber-IPv6", "Memakai image Oracle faststart dan pendaftaran listener IPv4; prasyarat runner ditulis di panduan CI GitLab."],
    ["Run penjadwal lake house masih gagal pada beberapa hari", "Pembaruan gagal 23, 28, 30 November; pencadangan gagal 2, 16–18, 30 November", "Telusuri log per kegagalan; peringatan bila gagal dua hari berturut-turut."],
    ["Pemulihan cadangan belum diuji", "Keberhasilan pencadangan belum membuktikan data dapat dipulihkan", "Laksanakan uji pemulihan pada lingkungan uji dan catat hasilnya."],
    ["Sumber wisman belum seragam", "Mart berisi data sampai Agustus 2026, tampilan per bulan berhenti April 2026", "Rekap memakai sumber dashboard; selaraskan pada peralihan medallion."],
    ["Keandalan jawaban AI belum diuji terukur", "Jakpar AI baru diporting awal Desember", "Susun set pertanyaan uji dengan kueri langsung sebagai pembanding."],
]
KENDALA_WIDTHS = [3.8, 5.0, 6.8]

RENCANA_HEADER = ["Rencana Desember 2026", "Sasaran"]
RENCANA_ROWS = [
    ["Pemasangan portal di server Kominfo", "Tim Disparekraf memasang dari GitLab dengan paket deploy; dump SQL terpasang di Oracle 19c."],
    ["Pipeline CI di runner GitLab Disparekraf", "Seluruh job kedua repositori lulus di runner mereka."],
    ["Uji penerimaan bersama Dinas", "Skenario uji penerimaan dijalankan; uji paritas diulang di server tujuan."],
    ["Penerapan susunan medallion", "Cabang ditinjau dan digabung; Data API dan dashboard membaca gold dan silver_sdi; pemantauan 48 jam."],
    ["Keandalan operasi lake house", "Penyebab run gagal November ditutup; uji pemulihan cadangan dicatat."],
    ["Uji terukur Jakpar AI", "Set pertanyaan uji dengan tingkat kecocokan yang dilaporkan."],
]
RENCANA_WIDTHS = [7.8, 7.8]

LAMPIRAN_HEADER = ["No.", "Posisi tenaga ahli", "Berkas kumulatif bulan ke-1 s.d. ke-6"]
LAMPIRAN_ROWS = [[str(i), m["jabatan"], m["filename"] + ".docx / .pdf"] for i, m in enumerate(MEMBERS, 1)]
LAMPIRAN_WIDTHS = [1.0, 8.0, 6.6]

BUKTI_UTAMA = [
    ("01-portal-beranda.jpg", "Beranda portal hasil porting (Laravel + Nuxt) di server uji 148."),
    ("03-portal-tenaga-kerja.jpg", "Dashboard tenaga kerja pada portal hasil porting."),
    ("11-portal-dataset.jpg", "Detail dataset pada portal hasil porting."),
    ("10-portal-api-docs.jpg", "Dokumentasi API portal: 53 endpoint dengan aturan seragam."),
    ("04-sebaran-pelaku-dashboard.jpg", "Revisi Dinas: grafik sebaran pelaku ekraf DKI dari EKRAF Hub."),
    ("07-spatial.jpg", "Peta Spatial setelah aturan wilayah titik diseragamkan."),
    ("09-dagster-runs.jpg", "Riwayat run pembaruan lake house dan pencadangan akhir November."),
]


def build_utama():
    """Laporan utama bulan ke-6 — kumulatif bulan ke-1 s.d. ke-6."""
    doc = new_doc()
    gbr = Gambar()
    kop(doc, "LAPORAN BULANAN KEGIATAN",
        "Penyediaan dan Pengelolaan Data Statistik Pariwisata Jakarta — Tahun Anggaran 2026")
    identitas(doc, [
        ("Periode Laporan", "Bulan ke-6 (November 2026); kumulatif bulan ke-1 s.d. ke-6"),
        ("Kegiatan", "Analisis Data dan Pembangunan Dashboard Pariwisata"),
        ("Sub Kegiatan", "Perencanaan Daya Tarik Wisata Provinsi"),
        ("Lokasi", "Provinsi DKI Jakarta"),
        ("Jumlah Tenaga Ahli", "7 (tujuh) orang — laporan kumulatif per orang terlampir"),
        ("Tanggal Verifikasi Angka", "2 Desember 2026; riwayat mutu dan run dibatasi 1–30 November"),
    ])

    heading(doc, "I.  RINGKASAN EKSEKUTIF")
    para(doc, PENDAHULUAN_UMUM)
    para(doc, "Selama enam bulan, pekerjaan bergerak dari fondasi data indikator dan dashboard percontohan, ke platform yang berjalan mandiri, lake house harian dengan gerbang mutu, dashboard statistik dan data induk, hingga porting seluruh platform ke susunan yang disyaratkan Disparekraf dan penyerahannya melalui GitLab. Capaian yang belum diterapkan atau belum diuji dinyatakan terbuka agar tidak ditafsirkan melebihi buktinya.")

    heading(doc, "II.  REKAPITULASI BULAN KE-1 SAMPAI KE-6")
    para(doc, "Ringkasan berikut disarikan dari pendahuluan laporan tiap bulan. Rincian per tenaga ahli, lengkap dengan bukti bulan bersangkutan, termuat pada laporan kumulatif yang dilampirkan.")
    data_table(doc, REKAP_HEADER, REKAP_ROWS, REKAP_WIDTHS)

    heading(doc, "III.  CAPAIAN BULAN KE-6 — PORTING DAN MIGRASI")
    para(doc, "Capaian berikut ditelusuri dari perubahan repositori selama November (ditambah penyesuaian akhir untuk GitLab pada 1 Desember) dan diperiksa pada sistem yang berjalan tanggal 2 Desember 2026.")
    data_table(doc, CAPAIAN_HEADER, CAPAIAN_ROWS, CAPAIAN_WIDTHS)
    para(doc, "Sumber pekerjaan: riwayat Git 1–30 November 2026 (PR #37, #50–#56) dan 1 Desember (PR #57–#65); plans/2026-10-21-portal-SPEC.md dan -00-handoff.md; docs/paritas/laporan-2026-11-02.md; riwayat run Dagster.", size=8.5, italic=True, color=GREY, align=WD_ALIGN_PARAGRAPH.LEFT)
    for key, judul in [("syarat", "Pemenuhan syarat integrasi Disparekraf:"), ("kode", "Repositori GitLab yang diserahkan:"), ("paritas", "Uji paritas portal hasil porting terhadap dashboard yang berjalan:")]:
        para(doc, judul, bold=True, size=10.5, align=WD_ALIGN_PARAGRAPH.LEFT)
        spec = TABLES[key]
        data_table(doc, spec[0], spec[1], spec[2])
        para(doc, spec[3], size=8.5, italic=True, color=GREY, align=WD_ALIGN_PARAGRAPH.LEFT)

    heading(doc, "IV.  STRUKTUR DATA YANG DIBANGUN")
    para(doc, "Portal hasil porting tidak menyimpan data pariwisata; seluruh angka tetap dibaca dari lake house melalui Data API. Lake house kini memuat susunan lama yang dibaca aplikasi dan susunan medallion yang dibangun 25 November untuk menggantikannya.")
    for key, judul in [("lake", None), ("gold", "Mart penyaji medallion:"), ("dim", "Data induk dan dimensi pengganti:")]:
        if judul:
            para(doc, judul, bold=True, size=10.5, align=WD_ALIGN_PARAGRAPH.LEFT)
        spec = TABLES[key]
        data_table(doc, spec[0], spec[1], spec[2])
        para(doc, spec[3], size=8.5, italic=True, color=GREY, align=WD_ALIGN_PARAGRAPH.LEFT)

    heading(doc, "V.  PENJAMINAN MUTU DATA")
    para(doc, "Gerbang mutu harian, riwayat jumlah baris, karantina, dan catatan run penjadwal dapat dibaca kembali. Hasil gagal tetap dicatat; keberadaan catatan bukan bukti semua data sudah layak.")
    for key in ("qual", "dagster"):
        spec = TABLES[key]
        data_table(doc, spec[0], spec[1], spec[2])
        para(doc, spec[3], size=8.5, italic=True, color=GREY, align=WD_ALIGN_PARAGRAPH.LEFT)

    heading(doc, "VI.  BUKTI PELAKSANAAN")
    para(doc, "Tangkapan layar diambil pada 2 Desember 2026 dari portal hasil porting, sistem publik, dan penjadwal internal.")
    for filename, text in BUKTI_UTAMA:
        add_image(doc, os.path.join(ASSETS, filename), caption6(filename, gbr.label(text)))

    heading(doc, "VII.  REKAP INDIKATOR TERPILIH")
    para(doc, "Rekap berikut berasal dari sumber yang sama dengan dashboard. Data tahunan dan tahun berjalan dipisahkan; jumlah perjalanan dan kunjungan bukan jumlah wisatawan unik.")
    spec = TABLES["wis"]
    data_table(doc, spec[0], spec[1], spec[2])
    para(doc, spec[3], size=8.5, italic=True, color=GREY, align=WD_ALIGN_PARAGRAPH.LEFT)
    para(doc, "Kueri dan sumber lengkap tersimpan dalam verifikasi-bulan6.json. Q1 = inventory; Q2 = gold_marts; Q3 = katalog_medallion; Q4–Q6 = quality_november, rowcount_history, quarantine; Q7 = dagster; Q8 = new_datasets_november; Q9 = parity; Q10 = indicators; Q11 = konform; Q12–Q13 = porting.", size=8.5, italic=True, color=GREY, align=WD_ALIGN_PARAGRAPH.LEFT)

    heading(doc, "VIII.  KENDALA, RISIKO, DAN MITIGASI")
    data_table(doc, KENDALA_HEADER, KENDALA_ROWS, KENDALA_WIDTHS)

    heading(doc, "IX.  RENCANA BULAN BERIKUTNYA")
    para(doc, RTL_UMUM)
    data_table(doc, RENCANA_HEADER, RENCANA_ROWS, RENCANA_WIDTHS)

    heading(doc, "X.  PENUTUP")
    para(doc, "Pekerjaan bulan keenam menuntaskan porting platform data ke susunan yang disyaratkan Disparekraf — Laravel, Nuxt, Oracle, aturan API seragam, dan dokumen serah terima — membuktikan angkanya sama dengan dashboard yang berjalan, dan menyerahkan kodenya ke GitLab Disparekraf. Angka dalam laporan diperiksa pada 2 Desember 2026 dengan periode sumber yang dinyatakan. Pemasangan di server Kominfo, uji penerimaan, dan penerapan medallion menjadi agenda Desember.")

    heading(doc, "LAMPIRAN — LAPORAN PELAKSANAAN TUGAS TENAGA AHLI")
    para(doc, "Tujuh laporan tenaga ahli bulan ke-6 disertakan dalam direktori bulan-6, masing-masing memuat rekapitulasi bulan ke-1 s.d. ke-5 dan pelaksanaan November 2026, dalam format DOCX dan PDF.")
    data_table(doc, LAMPIRAN_HEADER, LAMPIRAN_ROWS, LAMPIRAN_WIDTHS)
    tanda_tangan(doc, "Jakarta, ......................... 2026\nProject Manager Kegiatan",
                 "(  [Nama Project Manager]  )",
                 "Project Manager Analisis Data dan Pembangunan Dashboard Pariwisata")

    os.makedirs(OUTDIR, exist_ok=True)
    out = os.path.join(OUTDIR, "00-Laporan-Utama-Bulan-6.docx")
    prepare_layout(doc)
    doc.save(out)
    print("wrote", out)


if __name__ == "__main__":
    assert [m["filename"] for m in MEMBERS] == [m["filename"] for m in B5.MEMBERS]
    build_utama()
    for i, m in enumerate(MEMBERS):
        build(m, i)
    print("done: 1 laporan utama +", len(MEMBERS), "laporan tenaga ahli (kumulatif)")
