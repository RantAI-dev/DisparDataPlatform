# -*- coding: utf-8 -*-
"""
Generator laporan bulan ke-6 November 2026 — laporan KUMULATIF.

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
    "dim": (DIM_HEADER, DIM_ROWS, DIM_WIDTHS, "Sumber Q11: system.tables database konform; SELECT count() FROM konform.tak_cocok. Kolom _v2 dari pesan commit 9b37939 (25 November) saat dibangun di server 148. " + SRC),
}

PERIODE = "Bulan ke-6 (Laporan Bulanan Keenam) — November 2026; memuat rekapitulasi bulan ke-1 s.d. ke-5"

PENDAHULUAN_UMUM = (
    "Laporan bulanan keenam ini memuat pelaksanaan kegiatan Penyediaan dan Pengelolaan Data Statistik "
    "Pariwisata Jakarta Tahun Anggaran 2026 untuk periode 1–30 November, sekaligus merangkum laporan "
    "bulan pertama sampai kelima dalam satu berkas sehingga perjalanan pekerjaan sejak Juni 2026 dapat "
    "dibaca utuh. Fokus November adalah menuntaskan pemindahan portal ke susunan Laravel + Nuxt beserta uji "
    "kesamaan angka terhadap dashboard yang berjalan, menindaklanjuti daftar revisi Dinas, mencoba portal "
    "di server uji, serta menata ulang lake house ke susunan medallion. Angka bulan keenam diperiksa pada "
    "2 Desember 2026; tahun data indikator dibedakan dari periode pekerjaan."
)
REKAP_PENGANTAR = (
    "Bagian ini menyalin isi pokok laporan bulan ke-1 sampai ke-5 yang telah disampaikan: peran pada bulan "
    "itu, realisasi terhadap uraian tugas, bukti pelaksanaan, dan rencana tindak lanjut yang ditetapkan saat "
    "itu. Angka di dalamnya adalah angka pada tanggal verifikasi bulan bersangkutan dan tidak diperbarui; "
    "keadaan terkini dilaporkan pada bagian bulan ke-6. Nomor gambar disusun ulang berurutan untuk seluruh berkas."
)
RTL_UMUM = (
    "Rencana Desember adalah menyelesaikan serah terima portal ke server Kominfo melalui dua repositori GitLab, "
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
       pendahuluan_peran="Pada bulan keenam, Project Manager memimpin penyelesaian pemindahan portal dari tahap pembangunan ke tahap uji coba dan serah terima. Prioritas November adalah menutup seluruh rencana kerja portal, mengambil keputusan atas hasil uji paritas, menjalankan daftar revisi Dinas, dan menyediakan portal uji coba agar Dinas dapat memberi masukan sebelum server Kominfo siap.",
       pelaksanaan_intro="Realisasi November ditelusuri dari riwayat Git 1–30 November (27 commit dan delapan pull request yang digabung), tabel status rencana kerja portal, dan pemeriksaan sistem pada 2 Desember 2026. Pekerjaan yang belum digabung atau belum diterapkan di produksi dinyatakan demikian.",
       realisasi=[
           ["Perencanaan dan pembagian pekerjaan", "Menutup rencana kerja portal 10–19 (kerangka, fitur dataset, dashboard, indikator, atlas, GMTI/spasial, sistem sinkron, paritas, dokumen serah terima, paket deploy) melalui penggabungan PR #37 dan #51 pada 3 November; tabel status serah terima diperbarui."],
           ["Pelaporan progres dan pembaruan", "Menjalankan daftar revisi Dinas November (8 November): kolom sumber data spesifik di semua tabel, penggabungan data HKI 2023–2026, sebaran pelaku ekraf, dan penggantian nama asisten menjadi Jakpar AI."],
           ["Pengendalian mutu keluaran", "Menetapkan keputusan pemilik atas uji paritas 3 November: seluruh halaman, interaksi, dan pengalihan lulus; satu ekspor (EK-P14) diterima sebagai pengecualian karena isinya identik dan hanya urutan barisnya berbeda."],
           ["Pengelolaan risiko dan eskalasi", "Menindaklanjuti permintaan agar portal dapat dicoba sebelum server Kominfo siap: portal uji coba dipasang di server 148 pada 16 November. Pemindahan susunan medallion ditahan di cabang terpisah sampai lulus uji paritas dan ditinjau."],
       ],
       bukti_intro="Bukti berikut menunjukkan portal uji coba yang berjalan, hasil uji kesamaan angka terhadap dashboard yang dipakai Dinas, dan inventaris lake house pada 2 Desember 2026.",
       bukti=[
           ("img", "01-portal-beranda.jpg", "Gambar 1. Beranda portal uji coba (Laravel + Nuxt) di server 148: 182 dataset primer, 28 indikator GCI/GPCI dipantau."),
           ("paritas", "Hasil uji paritas portal terhadap dashboard yang berjalan:"),
           ("lake", "Inventaris struktur data saat verifikasi:"),
       ],
       rtl_peran="Pada Desember, Project Manager perlu memastikan paket deploy dan dua repositori GitLab diterima tim Disparekraf untuk server Kominfo, menjadwalkan peninjauan dan penggabungan susunan medallion sesuai runbook (Dagster → Data API → dashboard → paritas → 48 jam pemantauan → pembatasan hak akses), serta menghimpun masukan Dinas dari portal uji coba.",
       penutup="Pekerjaan November menuntaskan pembangunan portal pengganti dan membuktikan kesamaan angkanya dengan dashboard yang dipakai Dinas. Portal sudah dapat dicoba di server uji; serah terima ke server Kominfo dan penerapan susunan medallion menjadi pekerjaan Desember."),
    _m("02-Database-Administrator",
       pendahuluan_peran="Database Administrator memusatkan bulan keenam pada operasi basis data untuk portal baru dan penyiapan peralihan ke susunan medallion: jalur deploy yang dapat dibalik, basis data Oracle untuk portal uji coba, pembatasan hak akses yang siap diterapkan, serta pemantauan pembaruan dan pencadangan harian.",
       pelaksanaan_intro="Realisasi ditelusuri dari skrip deploy dan runbook pada riwayat Git November, catatan run penjadwal Dagster 1–30 November, dan definisi tabel di gudang data yang dibaca 2 Desember 2026.",
       realisasi=[
           ["Struktur basis data statistik", "Menyiapkan susunan medallion: database _staging, _meta, silver_sdi, dan gold, dengan pembangunan mart di _staging lalu penukaran atomik ke gold sehingga pembaca tidak pernah melihat tabel setengah jadi. Sembilan belas mart gold terbangun di server pada 25 November."],
           ["Skema dan pemuatan data", "Menambahkan langkah pengosongan cache Data API di akhir pembaruan harian (3 November) sehingga portal menampilkan data terbaru tanpa menunggu cache kedaluwarsa; job tidak gagal bila Data API tak terjangkau."],
           ["Kinerja dan akses basis data", "Menyusun skrip pembatasan hak akun aplikasi (hanya gold, silver_sdi, dan metadata katalog) beserta skrip pembalikan dan uji negatif; skrip disiapkan dan belum diterapkan ke produksi."],
           ["Pedoman operasi dan pemulihan", "Menulis skrip deploy Data API dan Dagster dengan mode cek, uji asap, dan pembalikan otomatis (3 November), serta skrip deploy portal uji coba dengan Oracle XE sendiri (16 November). Pembaruan harian berhasil 27 dari 30 hari; pencadangan berhasil 25 hari."],
           ["Dokumentasi basis data", "Menyusun runbook peralihan medallion dengan urutan, verifikasi, dan pembalikan per langkah, serta diagram data portal dari DDL yang dicocokkan dengan migrasi. Uji pemulihan dari cadangan belum tercatat pada November."],
       ],
       bukti_intro="Tabel berikut berasal dari pembacaan gudang data dan riwayat penjadwal pada 2 Desember 2026. Mart medallion sudah ada di server tetapi belum dibaca aplikasi produksi.",
       bukti=[
           ("gold", "Mart penyaji medallion dan jumlah baris saat verifikasi:"),
           ("dagster", "Catatan run penjadwal selama November:"),
           ("img", "09-dagster-runs.jpg", "Gambar 1. Riwayat run penjadwal akhir November: pembaruan lake house pukul 09.00 dan pencadangan pukul 11.00 WIB, termasuk run gagal 28 dan 30 November."),
       ],
       rtl_peran="DBA perlu menelusuri penyebab kegagalan pencadangan 16–18 dan 30 November serta pembaruan 23, 28, dan 30 November, melaksanakan uji pemulihan terdokumentasi, lalu menerapkan pembatasan hak akses akun aplikasi setelah peralihan medallion stabil 48 jam.",
       penutup="Operasi basis data November menyiapkan peralihan yang dapat dibalik: setiap deploy punya mode cek dan jalur pembalikan, dan pembatasan hak akses siap diterapkan. Kegagalan run yang masih terjadi dicatat terbuka dan menjadi prioritas Desember."),
    _m("03-MDM-Specialist",
       pendahuluan_peran="MDM Specialist pada bulan keenam memperluas data induk dari lapisan konform ke susunan medallion: setiap sumber mendapat domain baku, dimensi pengganti disiapkan dengan cakupan pencocokan yang sama, dan katalog lintas lapisan mencatat asal-usul serta mutu setiap tabel.",
       pelaksanaan_intro="Pelaksanaan ditelusuri dari registri sumber, kontrak dimensi pada repositori, dan pemeriksaan isi gudang data pada 2 Desember 2026. Setiap angka pada tabel berasal dari kueri hitung langsung atau dari catatan commit saat dimensi dibangun.",
       realisasi=[
           ["Kebijakan dan standar master data", "Menetapkan 11 domain baku untuk setiap sumber pada registri; entri ganda, pecahan data, dan turunan dipindahkan ke daftar abaikan dengan alasan tertulis (112 sumber, 26 abaikan pada 2 Desember)."],
           ["Pengelolaan data induk", "Menyiapkan dimensi pengganti negara, wilayah, pintu masuk, dan periode dari lapisan konform dengan kolom yang kompatibel, beserta skrip peralihan yang menolak bila cakupan pencocokan turun; uji tanpa-ubah di server menyatakan keempatnya layak."],
           ["Pencocokan dan deduplikasi", "Menentukan wilayah titik peta dari koordinat (poligon kecamatan), bukan dari teks kota sumber; titik di luar DKI tidak ditampilkan dan jumlahnya disebut. Koordinat empat lokasi dikoreksi dan dicatat di deskripsi dataset."],
           ["Metadata dan katalog", "Membangun katalog lintas lapisan berisi 644 entri dengan domain, jumlah baris, hasil gerbang mutu, karantina, tabel hulu, dan mart hilir; entri katalog SDI yang kosong diberi label \"Belum ada data di SDI\"."],
           ["Kualitas dan tata kelola", "Catatan karantina tidak lagi berlipat saat run ulang: run 1 Desember berisi 177 baris untuk 177 kelompok temuan (bulan 5: 672 baris untuk 175 kelompok)."],
       ],
       bukti_intro="Bukti berikut berasal dari lapisan konform, katalog medallion, dan tabel karantina yang dibaca 2 Desember 2026, serta peta Spatial setelah perbaikan wilayah titik.",
       bukti=[
           ("dim", "Data induk dan dimensi pengganti untuk peralihan medallion:"),
           ("kmed", "Isi katalog lintas lapisan (medallion):"),
           ("img", "07-spatial.jpg", "Gambar 1. Peta Spatial setelah wilayah titik dihitung dari koordinat dan titik di luar DKI disaring."),
       ],
       rtl_peran="MDM Specialist perlu menjalankan peralihan dimensi setelah aplikasi membaca mart medallion, menyimpan riwayat karantina per tanggal (saat ini hanya run terakhir), dan menyusun prosedur pemutakhiran domain bila sumber baru didaftarkan.",
       penutup="Data induk November tidak lagi terbatas pada fakta kunjungan: domain baku, dimensi pengganti, dan katalog lintas lapisan memberi rujukan bersama untuk susunan medallion. Peralihannya dijalankan setelah aplikasi siap membaca lapisan baru."),
    _m("04-BI-Developer-1",
       pendahuluan_peran="BI Developer pada bulan keenam menyelesaikan halaman-halaman portal Nuxt yang meniru dashboard berjalan, lalu menerapkan revisi Dinas pada keduanya: kolom sumber data spesifik, grafik sebaran pelaku ekraf, perbaikan peta Spatial, dan nama asisten Jakpar AI.",
       pelaksanaan_intro="Realisasi diperiksa pada dispar.rantai.dev dan portal uji coba di server 148 pada 2 Desember 2026, serta ditelusuri ke perubahan yang tercatat pada November.",
       realisasi=[
           ["Desain dan pengembangan dashboard", "Menyelesaikan 26 halaman portal Nuxt (dataset, dashboard, indikator, atlas, GMTI, spasial) yang lulus uji paritas pada dua lebar layar; portal berjalan di server uji sejak 16 November."],
           ["Visualisasi interaktif", "Menambahkan grafik sebaran pelaku ekonomi kreatif DKI per subsektor dari EKRAF Hub di bawah grafik nasional pada dashboard tenaga kerja, dengan keterangan bahwa angka adalah pelaku terdaftar, bukan tenaga kerja."],
           ["Konsistensi dengan metadata", "Menambahkan kolom \"Sumber Data\" paling kanan di semua tabel dataset berisi asal spesifik (judul dataset SDI atau penerbit dan dokumen untuk data sekunder)."],
           ["Pemeliharaan dashboard", "Memperbaiki peta Spatial setelah pemeriksaan manual 4–6 November (titik di laut, kota di luar DKI, nama titik berisi judul dataset) dan mencegah panel Jakpar AI muncul dua kali di halaman /ai."],
       ],
       bukti_intro="Tangkapan layar berikut diambil dari sistem publik dan portal uji coba pada 2 Desember 2026.",
       bukti=[
           ("img", "04-sebaran-pelaku-dashboard.jpg", "Gambar 1. Dashboard tenaga kerja: grafik sebaran pelaku ekraf DKI per subsektor dari EKRAF Hub."),
           ("img", "03-portal-tenaga-kerja.jpg", "Gambar 2. Halaman yang sama pada portal uji coba Nuxt; angka sama dengan dashboard yang berjalan."),
           ("img", "02-portal-katalog.jpg", "Gambar 3. Katalog Data pada portal uji coba."),
           ("img", "08-jakpar-ai.jpg", "Gambar 4. Halaman asisten Jakpar AI setelah penggantian nama."),
       ],
       rtl_peran="BI Developer perlu mengalihkan dashboard ke mart medallion sesuai runbook dan mengulang uji paritas, menindaklanjuti masukan Dinas dari portal uji coba, serta memastikan dashboard wisman memakai satu sumber periode.",
       penutup="Tampilan November tersedia dalam dua susunan dengan angka yang sama: dashboard yang berjalan dan portal pengganti. Revisi Dinas diterapkan pada keduanya dan diperiksa pada sistem yang berjalan."),
    _m("05-Data-Engineer-2",
       pendahuluan_peran="Data Engineer menitikberatkan bulan keenam pada dua hal: menambah data sesuai permintaan Dinas (fasilitasi HKI gabungan dan sebaran pelaku ekraf) dan membangun susunan medallion — lapisan data bersih SDI dan sembilan belas mart penyaji baru — dengan alur penjadwal yang linier.",
       pelaksanaan_intro="Pelaksanaan ditelusuri dari riwayat perubahan pipeline dan dataset November, catatan run penjadwal Dagster, serta jumlah baris tabel yang dibaca 2 Desember 2026. Pekerjaan medallion berada di cabang yang belum digabung; hasil pembangunannya sudah ada di server.",
       realisasi=[
           ["Pipeline pengumpulan dan integrasi", "Menyusun alur penjadwal linier dari data mentah sampai pengosongan cache Data API (bronze → silver_sdi → gerbang mutu → silver inti → gold → katalog). Job pembaruan harian berhasil 27 dari 30 hari November."],
           ["Pembersihan dan standardisasi", "Menulis 296 tampilan data bersih SDI ke database silver_sdi dengan kolom id dipertahankan, berdampingan dengan salinan lama agar aplikasi yang berjalan tidak terganggu selama peralihan."],
           ["Integrasi multi-sumber", "Menggabungkan tiga dataset HKI TW I–III 2026 dengan data SDI 2023–2025 menjadi 993 baris, serta memuat 2.016 pelaku ekraf DKI dari EKRAF Hub (jumlah unik cocok dengan total di situs)."],
           ["Metadata dan ketertelusuran", "Setiap baris HKI menyebut sumbernya, termasuk nomor dan tanggal nota dinas; transkripsi nota monev mempertahankan ejaan asli dan jumlah baris cocok dengan realisasi di nota (50, 80, 100)."],
           ["Keamanan dan tata kelola", "Pengambilan EKRAF Hub mengikuti robots.txt situs, memakai identitas klien yang jujur dan jeda berjitter, serta berhenti pada respons 403/429. Berkas PDF sumber tidak dimasukkan ke repositori."],
       ],
       bukti_intro="Tabel jumlah baris diambil pada 2 Desember 2026. Tangkapan layar menunjukkan dataset baru pada aplikasi publik.",
       bukti=[
           ("baru", "Dataset baru November dan jumlah baris tabel bersih:"),
           ("qual", "Catatan pengolahan data selama November:"),
           ("img", "06-hki-gabungan.jpg", "Gambar 1. Dataset fasilitasi HKI pelaku ekonomi kreatif 2023–2026 dengan kolom sumber per baris."),
           ("img", "05-sebaran-pelaku-dataset.jpg", "Gambar 2. Dataset sebaran pelaku ekonomi kreatif DKI Jakarta dari EKRAF Hub."),
       ],
       rtl_peran="Data Engineer perlu menggabungkan cabang medallion setelah ditinjau, mengganti image penjadwal sesuai runbook, menelusuri kegagalan pembaruan 23, 28, dan 30 November, serta menyelaraskan tampilan wisman per bulan (berhenti April 2026) dengan mart yang sudah memuat data sampai Agustus 2026.",
       penutup="Data November bertambah sesuai permintaan Dinas dengan sumber yang dapat ditelusuri sampai nota dinas, dan susunan medallion sudah terbangun di server. Penerapannya ke aplikasi menunggu peninjauan dan urutan peralihan yang sudah ditulis."),
    _m("06-Data-Analyst",
       pendahuluan_peran="Data Analyst memusatkan bulan keenam pada pembuktian kesamaan angka: uji paritas portal baru terhadap dashboard yang berjalan, rekap indikator dengan periode terbaru, dan pemeriksaan ulang ketidakselarasan sumber wisman.",
       pelaksanaan_intro="Rekap disusun dari kueri ke sumber yang sama dengan dashboard pada 2 Desember 2026. Hasil paritas diambil dari laporan otomatis run penuh 2 November.",
       realisasi=[
           ["Dataset pelaporan dan visualisasi", "Menyiapkan pembanding isi berkas ekspor per sel (nama, header, jumlah baris) untuk semua tombol ekspor; data kunjungan destinasi kini tersedia sampai September 2026."],
           ["Laporan indikator rutin", "Memperbarui rekap: wisman 2026 Januari–Agustus 1.910.988 kunjungan (bulan 5: Januari–Juli), kunjungan wisnus ke destinasi Januari–September 2026 23.593.918, dan tenaga kerja ekraf DKI 2024."],
           ["Ketepatan dan kualitas angka", "Uji paritas run penuh 2 November: 111 halaman, 81 interaksi, dan 16 pengalihan lulus tanpa gagal; satu ekspor berbeda urutan baris dan isinya identik setelah diurutkan."],
           ["Validasi kebutuhan dengan pengguna", "Mencatat bahwa sumber wisman masih belum seragam: mart penyaji berisi data sampai Agustus 2026, sedangkan tampilan data bersih wisman per bulan masih berhenti di April 2026."],
       ],
       bukti_intro="Tabel paritas dan rekap memuat sumber yang dibaca; angka indikator bukan realisasi bulan November 2026.",
       bukti=[
           ("paritas", "Hasil uji paritas portal terhadap dashboard yang berjalan:"),
           ("wis", "Rekap indikator terpilih dengan periode eksplisit:"),
       ],
       rtl_peran="Data Analyst perlu mengulang uji paritas setelah peralihan medallion, menyusun set pertanyaan uji terukur untuk Jakpar AI dengan kueri langsung sebagai pembanding, dan memastikan rekap wisman memakai satu sumber setelah tampilan data bersih diselaraskan.",
       penutup="Angka portal baru terbukti sama dengan dashboard yang dipakai Dinas pada uji 2 November, dan rekap indikator diperbarui dengan periode yang dinyatakan. Ketidakselarasan sumber wisman tetap dicatat terbuka sampai diselaraskan."),
    _m("07-Business-Analyst-1",
       pendahuluan_peran="Business Analyst pada bulan keenam menerjemahkan daftar revisi Dinas menjadi spesifikasi yang dikerjakan, serta menyiapkan dokumen serah terima portal bagi pengguna, admin, dan tim operasi di Disparekraf.",
       pelaksanaan_intro="Kebutuhan ditelusuri dari daftar revisi Dinas November, dokumen serah terima portal, dan dataset yang tayang pada 2 Desember 2026.",
       realisasi=[
           ["Analisis kebutuhan bisnis", "Merinci revisi Dinas November menjadi perubahan yang dapat diuji: kolom sumber data spesifik, penggabungan HKI, grafik sebaran pelaku ekraf, dan nama Jakpar AI; seluruhnya diterapkan 8 November."],
           ["Pemetaan proses dan data", "Menyusun flowchart delapan fitur portal beserta sinkronisasi, autentikasi, dan log; pemeriksa otomatis memastikan 55 rute API dan 26 rute halaman tercakup flowchart."],
           ["Spesifikasi tata kelola data", "Menetapkan agar data EKRAF Hub disebut sebagai pelaku terdaftar, bukan tenaga kerja, dan agar setiap baris data sekunder menyebut penerbit, dokumen, dan waktu pengambilan."],
           ["Dokumentasi requirement dan use case", "Menyusun manual book pengguna 26 halaman, panduan admin (token, log, job, cache), dan panduan operasi, serta kamus data per endpoint dari kontrak API."],
           ["Roadmap implementasi", "Menyiapkan paket deploy netral untuk server Kominfo dan panduan pindah ke GitLab; portal uji coba disediakan di server 148 agar masukan Dinas dapat dihimpun lebih awal."],
       ],
       bukti_intro="Tangkapan berikut menunjukkan hasil revisi Dinas yang tayang pada 2 Desember 2026.",
       bukti=[
           ("img", "06-hki-gabungan.jpg", "Gambar 1. Dataset HKI gabungan dengan kolom Sumber yang menyebut asal tiap baris."),
           ("img", "04-sebaran-pelaku-dashboard.jpg", "Gambar 2. Grafik sebaran pelaku ekraf dengan keterangan \"jumlah pelaku terdaftar, bukan jumlah tenaga kerja\"."),
       ],
       rtl_peran="Business Analyst perlu menghimpun dan memprioritaskan masukan Dinas dari portal uji coba, melengkapi kolom arti pada kamus data yang masih kosong, dan menyusun skenario uji penerimaan bersama Dinas sebelum portal dipasang di server Kominfo.",
       penutup="Kebutuhan November telah diwujudkan sebagai revisi yang tayang dan dokumen serah terima yang lengkap. Uji penerimaan bersama Dinas menjadi langkah berikutnya sebelum portal dipindahkan."),
]


# ---------------- laporan utama ----------------

REKAP_HEADER = ["Bulan", "Fokus dan capaian utama"]
REKAP_ROWS = [
    ["Ke-1 — Juni 2026", "Fondasi data indikator GCI (inventaris restoran dan keberagaman kuliner internasional, pertunjukan musik dan acara budaya) beserta dashboard percontohan."],
    ["Ke-2 — Juli 2026", "Platform data berjalan mandiri di infrastruktur Dinas (dispar.rantai.dev); data baru wisata halal, wisman, kuliner, seni pertunjukan; pengayaan lokasi event menjadi alamat dan koordinat."],
    ["Ke-3 — Agustus 2026", "Lake house tiga lapis berjalan otomatis harian dengan gerbang mutu dan karantina; aplikasi membaca lake house; dokumentasi REST API; buku Statistika Pariwisata Perkotaan terbit."],
    ["Ke-4 — September 2026", "Dashboard statistik pariwisata dan ekonomi kreatif, integrasi statistik resmi, perluasan dataset sekunder, antarmuka asisten AI, dan dokumentasi operasional."],
    ["Ke-5 — Oktober 2026", "Pemuatan harian berbasis registri, pencadangan harian, data induk wilayah/negara/periode, dua belas dataset baru, katalog terkonsolidasi, layanan data untuk portal baru, dan spesifikasi pemindahan portal."],
    ["Ke-6 — November 2026", "Portal pengganti Laravel + Nuxt selesai dan lulus uji paritas, portal uji coba di server 148, revisi Dinas, dataset HKI gabungan dan EKRAF Hub, dokumen serah terima, dan susunan medallion terbangun di server."],
]
REKAP_WIDTHS = [3.6, 12.0]

CAPAIAN_HEADER = ["Keluaran November", "Wujud dan bukti", "Status"]
CAPAIAN_ROWS = [
    ["Portal pengganti (Laravel + Nuxt)", "Rencana kerja 10–19 selesai; 26 halaman, sinkron harian 11.00 WIB, log admin dengan retensi 180 hari", "Digabung 3 November"],
    ["Uji paritas terhadap dashboard berjalan", "Halaman 111/0, interaksi 81/0, pengalihan 16/0, ekspor 13/1 (EK-P14 diterima)", "Selesai; Q9"],
    ["Portal uji coba di server 148", "Backend, frontend, dan Oracle XE sendiri; deploy pertama dan ulang berhasil 16 November", "Berjalan; diperiksa 2 Desember"],
    ["Layanan data (Data API)", "Skrip deploy dengan uji asap dan pembalikan; cache dikosongkan di akhir pembaruan harian", "Berjalan; status ok 2 Desember"],
    ["Revisi Dinas November", "Kolom sumber data spesifik, HKI gabungan, sebaran pelaku ekraf, Jakpar AI", "Tayang 8 November"],
    ["Dua dataset baru", "Fasilitasi HKI 2023–2026 (993 baris) dan sebaran pelaku ekraf EKRAF Hub (2.016 baris)", "Tayang; Q8"],
    ["Perbaikan peta Spatial dan katalog", "Wilayah titik dari koordinat, koreksi empat lokasi, label dataset SDI kosong", "Tayang 8 November"],
    ["Dokumen serah terima", "Diagram data, flowchart, kamus data, manual pengguna/admin/operasi, paket deploy, panduan GitLab", "Selesai 2 November"],
    ["Susunan medallion", "silver_sdi 296 tampilan, 19 mart gold, katalog 644 entri, skrip hak akses dan peralihan dimensi", "Terbangun di server; belum digabung dan belum dibaca aplikasi"],
]
CAPAIAN_WIDTHS = [4.2, 8.0, 3.4]

KENDALA_HEADER = ["Kendala / risiko", "Dampak", "Tindakan dan mitigasi"]
KENDALA_ROWS = [
    ["Run penjadwal masih gagal pada beberapa hari", "Pembaruan gagal 23, 28, 30 November; pencadangan gagal 2, 16–18, 30 November", "Telusuri log run per kegagalan; tambahkan peringatan bila job gagal dua hari berturut-turut."],
    ["Pemulihan cadangan belum diuji", "Keberhasilan pencadangan belum membuktikan data dapat dipulihkan", "Laksanakan uji pemulihan pada lingkungan uji dan catat hasilnya."],
    ["Susunan medallion belum digabung", "Mart baru sudah ada di server tetapi aplikasi masih membaca mart lama; dua susunan perlu dijaga sementara", "Tinjau cabang, ikuti urutan runbook, ulangi uji paritas, lalu pensiunkan susunan lama."],
    ["Sumber wisman belum seragam", "Mart berisi data sampai Agustus 2026, tampilan data bersih per bulan berhenti April 2026", "Rekap memakai sumber dashboard; selaraskan pada peralihan medallion."],
    ["Riwayat karantina tidak tersimpan per tanggal", "Hanya run terakhir yang dapat dibaca", "Simpan riwayat per tanggal pada katalog medallion."],
    ["Keandalan jawaban AI belum diuji terukur", "Penjaga kueri baru diperketat awal Desember; uji set pertanyaan belum dilakukan pada November", "Susun set pertanyaan uji dengan kueri langsung sebagai pembanding."],
]
KENDALA_WIDTHS = [3.8, 5.0, 6.8]

RENCANA_HEADER = ["Rencana Desember 2026", "Sasaran"]
RENCANA_ROWS = [
    ["Serah terima portal ke server Kominfo", "Dua repositori GitLab dan paket deploy diterima tim Disparekraf; uji penerimaan bersama Dinas."],
    ["Penerapan susunan medallion", "Cabang ditinjau dan digabung; aplikasi membaca gold dan silver_sdi; paritas diulang; pemantauan 48 jam."],
    ["Pembatasan hak akses akun aplikasi", "Skrip hak akses diterapkan setelah peralihan stabil; uji negatif lulus."],
    ["Keandalan operasi", "Penyebab run gagal November ditutup; uji pemulihan cadangan dicatat."],
    ["Uji terukur Jakpar AI", "Set pertanyaan uji dengan tingkat kecocokan yang dilaporkan."],
    ["Penyelarasan sumber wisman", "Satu sumber dan satu periode untuk dashboard dan laporan."],
]
RENCANA_WIDTHS = [7.8, 7.8]

LAMPIRAN_HEADER = ["No.", "Posisi tenaga ahli", "Berkas kumulatif bulan ke-1 s.d. ke-6"]
LAMPIRAN_ROWS = [[str(i), m["jabatan"], m["filename"] + ".docx / .pdf"] for i, m in enumerate(MEMBERS, 1)]
LAMPIRAN_WIDTHS = [1.0, 8.0, 6.6]

BUKTI_UTAMA = [
    ("01-portal-beranda.jpg", "Beranda portal uji coba Laravel + Nuxt di server 148."),
    ("03-portal-tenaga-kerja.jpg", "Dashboard tenaga kerja pada portal uji coba."),
    ("04-sebaran-pelaku-dashboard.jpg", "Grafik sebaran pelaku ekraf DKI dari EKRAF Hub pada dashboard berjalan."),
    ("06-hki-gabungan.jpg", "Dataset fasilitasi HKI 2023–2026 dengan sumber per baris."),
    ("07-spatial.jpg", "Peta Spatial setelah perbaikan wilayah titik."),
    ("08-jakpar-ai.jpg", "Asisten Jakpar AI."),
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
    para(doc, "Selama enam bulan, pekerjaan bergerak dari fondasi data indikator dan dashboard percontohan, ke platform yang berjalan mandiri, lake house harian dengan gerbang mutu, dashboard statistik dan data induk, hingga portal pengganti yang angkanya terbukti sama dengan dashboard yang dipakai Dinas. Capaian yang belum diterapkan atau belum diuji dinyatakan terbuka agar tidak ditafsirkan melebihi buktinya.")

    heading(doc, "II.  REKAPITULASI BULAN KE-1 SAMPAI KE-6")
    para(doc, "Ringkasan berikut disarikan dari pendahuluan laporan tiap bulan. Rincian per tenaga ahli, lengkap dengan bukti bulan bersangkutan, termuat pada laporan kumulatif yang dilampirkan.")
    data_table(doc, REKAP_HEADER, REKAP_ROWS, REKAP_WIDTHS)

    heading(doc, "III.  CAPAIAN BULAN KE-6")
    para(doc, "Capaian berikut ditelusuri dari perubahan repositori selama November dan diperiksa pada sistem yang berjalan tanggal 2 Desember 2026.")
    data_table(doc, CAPAIAN_HEADER, CAPAIAN_ROWS, CAPAIAN_WIDTHS)
    para(doc, "Sumber pekerjaan: riwayat Git 1–30 November 2026 (PR #37, #50–#56); plans/2026-10-21-portal-00-handoff.md; docs/paritas/laporan-2026-11-02.md; cabang feat/medallion-fase3 (24 commit, 25 November); riwayat run Dagster.", size=8.5, italic=True, color=GREY, align=WD_ALIGN_PARAGRAPH.LEFT)

    heading(doc, "IV.  STRUKTUR DATA YANG DIBANGUN")
    para(doc, "Lake house kini memuat dua susunan berdampingan: susunan lama yang dibaca aplikasi dan susunan medallion yang dibangun 25 November untuk menggantikannya. Inventaris berikut keadaan saat verifikasi.")
    for key, judul in [("lake", None), ("gold", "Mart penyaji medallion:"), ("kmed", "Katalog lintas lapisan:"), ("dim", "Data induk dan dimensi pengganti:")]:
        if judul:
            para(doc, judul, bold=True, size=10.5, align=WD_ALIGN_PARAGRAPH.LEFT)
        spec = TABLES[key]
        data_table(doc, spec[0], spec[1], spec[2])
        para(doc, spec[3], size=8.5, italic=True, color=GREY, align=WD_ALIGN_PARAGRAPH.LEFT)

    heading(doc, "V.  PENJAMINAN MUTU DATA")
    para(doc, "Gerbang mutu harian, riwayat jumlah baris, karantina, catatan run penjadwal, dan uji paritas portal dapat dibaca kembali. Hasil gagal tetap dicatat; keberadaan catatan bukan bukti semua data sudah layak.")
    for key in ("qual", "dagster", "paritas"):
        spec = TABLES[key]
        data_table(doc, spec[0], spec[1], spec[2])
        para(doc, spec[3], size=8.5, italic=True, color=GREY, align=WD_ALIGN_PARAGRAPH.LEFT)

    heading(doc, "VI.  BUKTI PELAKSANAAN")
    para(doc, "Tangkapan layar diambil pada 2 Desember 2026 dari sistem publik, portal uji coba, dan penjadwal internal.")
    for filename, text in BUKTI_UTAMA:
        add_image(doc, os.path.join(ASSETS, filename), caption6(filename, gbr.label(text)))

    heading(doc, "VII.  REKAP INDIKATOR TERPILIH")
    para(doc, "Rekap berikut berasal dari sumber yang sama dengan dashboard. Data tahunan dan tahun berjalan dipisahkan; jumlah perjalanan dan kunjungan bukan jumlah wisatawan unik.")
    spec = TABLES["wis"]
    data_table(doc, spec[0], spec[1], spec[2])
    para(doc, spec[3], size=8.5, italic=True, color=GREY, align=WD_ALIGN_PARAGRAPH.LEFT)
    para(doc, "Kueri lengkap tersimpan dalam verifikasi-bulan6.json. Q1 = inventory; Q2 = gold_marts; Q3 = katalog_medallion; Q4–Q6 = quality_november, rowcount_history, quarantine; Q7 = dagster; Q8 = new_datasets_november; Q9 = parity; Q10 = indicators; Q11 = konform.", size=8.5, italic=True, color=GREY, align=WD_ALIGN_PARAGRAPH.LEFT)

    heading(doc, "VIII.  KENDALA, RISIKO, DAN MITIGASI")
    data_table(doc, KENDALA_HEADER, KENDALA_ROWS, KENDALA_WIDTHS)

    heading(doc, "IX.  RENCANA BULAN BERIKUTNYA")
    para(doc, RTL_UMUM)
    data_table(doc, RENCANA_HEADER, RENCANA_ROWS, RENCANA_WIDTHS)

    heading(doc, "X.  PENUTUP")
    para(doc, "Pekerjaan bulan keenam menuntaskan portal pengganti dengan angka yang terbukti sama, menyediakannya untuk dicoba, menjalankan revisi Dinas, dan membangun susunan medallion di server. Angka dalam laporan diperiksa pada 2 Desember 2026 dengan periode sumber yang dinyatakan. Serah terima ke server Kominfo, penerapan medallion, dan penutupan celah operasi menjadi agenda Desember.")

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
