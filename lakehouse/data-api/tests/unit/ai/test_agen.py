"""Agen AI (plan A4): loop tool dengan LLM palsu, dan paritas teks prompt/tool dengan `agent.ts` v2."""

from __future__ import annotations

import copy
import json
import re
import threading
from pathlib import Path

import pytest

from data_api.features.ai import agen, prompt
from data_api.features.ai.llm import BalasanLlm, Dibatalkan
from data_api.features.ai.models import PesanRiwayat
from data_api.shared.cache import Cache
from data_api.shared.konfigurasi import muat
from data_api.shared.konteks import Konteks
from tests.palsu_ai import ChPalsuAi

AKAR_REPO = Path(__file__).resolve().parents[5]
AGENT_TS = AKAR_REPO / "platform-v2" / "lib" / "ai" / "agent.ts"
GOLDEN = json.loads((Path(__file__).resolve().parents[2] / "golden" / "ai.v2.json").read_text())
perlu_ts = pytest.mark.skipif(not AGENT_TS.exists(), reason=f"{AGENT_TS} tidak ada (bukan checkout repo lengkap)")


def alat(nama: str, **args) -> dict:
    alat.n = getattr(alat, "n", 0) + 1
    return {"id": f"c{alat.n}", "type": "function", "function": {"name": nama, "arguments": json.dumps(args)}}


def balas(content: str = "", *calls: dict, reasoning: str = "") -> BalasanLlm:
    return BalasanLlm(content=content, reasoning=reasoning, tool_calls=list(calls))


class LlmPalsu:
    """Menjawab dari daftar balasan berurutan dan mencatat pesan + tool tiap panggilan."""

    def __init__(self, *balasan: BalasanLlm, sesudah=None):
        self.balasan = list(balasan)
        self.panggilan: list[dict] = []
        self.sesudah = sesudah

    def chat_dengan_tools(self, pesan, tools, *, batal=None, sesi=None):
        if batal is not None and batal.is_set():
            raise Dibatalkan
        self.panggilan.append({"pesan": copy.deepcopy(pesan), "tools": tools, "sesi": sesi})
        if self.sesudah:
            self.sesudah(len(self.panggilan))
        return self.balasan.pop(0) if len(self.balasan) > 1 else self.balasan[0]


@pytest.fixture
def ch() -> ChPalsuAi:
    c = ChPalsuAi()
    c.jawab_sql = lambda sql: [{"tahun": "2025", "jumlah_wisman": "1950", "_ingested_at": "x"}]
    return c


@pytest.fixture
def k(ch) -> Konteks:
    return Konteks(ch, Cache(), muat({"DATA_API_TOKENS": "a:" + "0" * 64}), "uji")  # type: ignore[arg-type]


def jalan(k, llm, riwayat=None, mode="ask", batal=None, sesi=None) -> list[dict]:
    events: list[dict] = []
    riwayat = riwayat or [PesanRiwayat("user", "Berapa wisman 2025?")]
    agen.jalankan(k, mode, riwayat, llm, events.append, batal, sesi)
    return events


def jenis(events):
    return [e["type"] for e in events]


def test_urutan_event_tool_berurutan(k, ch):
    sql = "SELECT toString(tahun) AS tahun, sum(jumlah) AS jumlah_wisman FROM serving.mart_wisman GROUP BY tahun"
    llm = LlmPalsu(
        balas("", alat("search_data", query="wisman negara"), reasoning="cari dulu"),
        balas("", alat("run_sql", sql=sql)),
        balas("", alat("make_chart", title="Wisman", kind="bar", sql=sql, x="tahun", y=["jumlah_wisman"])),
        balas("Total wisman 2025 **1.950** orang.\n\nSumber: serving.mart_wisman"),
    )
    ev = jalan(k, llm, sesi="sesi-1")
    assert jenis(ev) == [
        "status", "status",
        "step", "step_done", "status",
        "step", "step_done", "status",
        "step", "chart", "step_done", "status",
        "answer", "done",
    ]  # fmt: skip
    assert ev[0] == {"type": "status", "text": "Membaca peta data…"}
    assert ev[1]["text"] == "Menganalisis pertanyaan…" and ev[4]["text"] == "Menyusun langkah berikutnya…"
    cari = ev[3]
    assert cari["ok"] and cari["tables"][0] == {"fq": "serving.mart_wisman", "rows": 6}
    assert ev[2]["label"] == "Mencari data: “wisman negara”" and "sql" not in ev[2]
    assert ev[5]["sql"] == sql and ev[5]["label"] == "Menjalankan query"
    # kolom audit dibuang, angka tetap seperti keluaran ClickHouse
    assert ev[6] == {
        "type": "step_done", "id": ev[5]["id"], "ok": True, "columns": ["tahun", "jumlah_wisman"],
        "rows": [{"tahun": "2025", "jumlah_wisman": "1950"}], "rowCount": 1,
    }  # fmt: skip
    chart = ev[9]["chart"]
    assert list(chart) == ["id", "title", "kind", "x", "y", "format", "sql", "columns", "rows"]
    assert (chart["kind"], chart["format"], chart["y"]) == ("bar", "number", ["jumlah_wisman"])
    assert ev[12] == {"type": "answer", "text": "Total wisman 2025 **1.950** orang.\n\nSumber: serving.mart_wisman"}
    assert ev[13]["unverified"] == [] and ev[13]["steps"] == 3 and isinstance(ev[13]["ms"], int)
    # SQL hanya lewat penjaga: dibungkus LIMIT
    jalan_sql = [s for s in ch.log if s.startswith("SELECT * FROM (")]
    assert jalan_sql == [f"SELECT * FROM (\n{sql}\n) LIMIT 1000", f"SELECT * FROM (\n{sql}\n) LIMIT 500"]
    # pesan tool & asisten diteruskan ke putaran berikutnya
    p = llm.panggilan[1]["pesan"]
    assert p[-2]["role"] == "assistant" and p[-2]["content"] is None and p[-2]["reasoning_content"] == "cari dulu"
    assert p[-1]["role"] == "tool" and p[-1]["tool_call_id"] == p[-2]["tool_calls"][0]["id"]
    assert all(c["sesi"] == "sesi-1" for c in llm.panggilan)
    assert llm.panggilan[0]["tools"] is prompt.TOOLS


def test_prompt_sistem_dan_pesan_user(k):
    llm = LlmPalsu(balas("Halo"))
    riwayat = [
        PesanRiwayat("user", "Tampilkan hotel bintang"),
        PesanRiwayat("assistant", "", queries=["SELECT 1", "SELECT 2", "SELECT 3", "SELECT 4", "SELECT 5"]),
        PesanRiwayat("user", "Bagaimana tingkat hunian?"),
    ]
    jalan(k, llm, riwayat, mode="bi")
    pesan = llm.panggilan[0]["pesan"]
    sistem = pesan[0]["content"]
    assert sistem.startswith(prompt.SYSTEM_BASE + prompt.SYSTEM_BI + prompt.KEPALA_DATA_MAP)
    assert sistem.endswith(prompt.LANGUAGE_LINE) and "GOLD MART DETAIL:\nserving.mart_hotel (4 baris)" in sistem
    assert pesan[2]["content"].startswith("(grafik)\n\n(Query yang dipakai di jawaban ini:\n```sql\nSELECT 1\n```")
    assert "SELECT 5" not in pesan[2]["content"]
    terakhir = pesan[3]["content"]
    assert terakhir.startswith("Bagaimana tingkat hunian?\n\n" + prompt.CATATAN_MODE["bi"])
    assert "DATA MAP DETAIL (tabel Silver yang paling mungkin relevan):\nsilver.hotel_tpk" in terakhir


def test_riwayat_dipotong_12(k):
    llm = LlmPalsu(balas("ok"))
    riwayat = [PesanRiwayat("user" if i % 2 == 0 else "assistant", f"pesan {i}") for i in range(21)]
    jalan(k, llm, riwayat)
    pesan = llm.panggilan[0]["pesan"]
    assert len(pesan) == 1 + 12 and pesan[1]["content"] == "pesan 9"


def test_pesan_terakhir_harus_user(k):
    with pytest.raises(ValueError, match="Pesan terakhir harus dari user"):
        jalan(k, LlmPalsu(balas("x")), [PesanRiwayat("assistant", "x")])


def test_max_iter_memaksa_jawaban(k):
    llm = LlmPalsu(balas("", alat("search_data", query="hotel")), balas("Jawaban paksa"))
    llm.balasan = [balas("", alat("search_data", query="hotel")) for _ in range(agen.MAX_ITER)] + [balas("Akhir")]
    ev = jalan(k, llm)
    assert len(llm.panggilan) == agen.MAX_ITER + 1
    akhir = llm.panggilan[-1]
    assert akhir["tools"] == [] and akhir["pesan"][-1] == {"role": "user", "content": prompt.MINTA_JAWABAN_AKHIR}
    assert ev[-2] == {"type": "answer", "text": "Akhir"} and ev[-1]["steps"] == agen.MAX_ITER


def test_anggaran_waktu_habis_memaksa_jawaban(k, monkeypatch):
    """Proxy di depan Data API memotong aliran di ±300 dtk; lewat anggaran, iterasi berikutnya wajib menjawab."""
    monkeypatch.setattr(agen, "ANGGARAN_DETIK", 0)
    llm = LlmPalsu(balas("", alat("search_data", query="hotel")), balas("Jawaban cepat"))
    ev = jalan(k, llm)
    assert len(llm.panggilan) == 1
    assert llm.panggilan[0]["tools"] == [] and llm.panggilan[0]["pesan"][-1]["content"] == prompt.MINTA_JAWABAN_AKHIR
    assert ev[-2]["type"] == "answer" and ev[-1]["type"] == "done"


def test_tool_call_di_iterasi_terakhir_diabaikan(k):
    llm = LlmPalsu(*[balas("", alat("search_data", query="hotel")) for _ in range(agen.MAX_ITER + 1)])
    ev = jalan(k, llm)
    assert ev[-2] == {"type": "answer", "text": ""} and ev[-1]["steps"] == agen.MAX_ITER


def test_hasil_tool_dipotong(k, ch):
    ch.jawab_sql = lambda sql: [{"nama": f"Baris panjang nomor {i:04d}" + "." * 80, "n": str(i)} for i in range(1000)]
    llm = LlmPalsu(balas("", alat("run_sql", sql="SELECT nama, n FROM silver.event_2025")), balas("selesai"))
    ev = jalan(k, llm)
    hasil = llm.panggilan[1]["pesan"][-1]["content"]
    assert len(hasil) == agen.TOOL_RESULT_MAX
    assert hasil.startswith(
        '{"columns":["nama","n"],"rows":[{"nama":"Baris panjang nomor 0000' + "." * 80 + '","n":"0"}'
    )
    selesai = next(e for e in ev if e["type"] == "step_done")
    assert len(selesai["rows"]) == 50 and selesai["rowCount"] == 1000


def test_catatan_lebih_dari_100_baris(k, ch):
    ch.jawab_sql = lambda sql: [{"n": i} for i in range(150)]
    llm = LlmPalsu(balas("", alat("run_sql", sql="SELECT n FROM silver.x")), balas("ok"))
    jalan(k, llm)
    hasil = json.loads(llm.panggilan[1]["pesan"][-1]["content"])
    assert len(hasil["rows"]) == 100 and hasil["note"] == "Hanya 100 dari 150 baris ditampilkan — agregasikan di SQL."


@pytest.mark.parametrize(
    ("sql", "galat"),
    [
        ("SELECT * FROM lake.`bronze_sdi.x`", "Database 'lake' tidak diizinkan — hanya silver.* dan serving.*"),
        ("DROP TABLE silver.x", "Hanya SELECT/WITH yang diizinkan"),
        ("SELECT * FROM url('http://169.254.169.254/')", "Table function (url/s3/remote/file/…) tidak diizinkan"),
    ],
)
def test_sql_ditolak_penjaga_jadi_step_done_gagal(k, ch, sql, galat):
    llm = LlmPalsu(balas("", alat("run_sql", sql=sql)), balas("maaf"))
    ev = jalan(k, llm)
    selesai = next(e for e in ev if e["type"] == "step_done")
    assert selesai == {"type": "step_done", "id": selesai["id"], "ok": False, "error": galat}
    assert not [s for s in ch.log if s.startswith("SELECT * FROM (")]
    assert json.loads(llm.panggilan[1]["pesan"][-1]["content"]) == {"error": galat}


def test_galat_clickhouse_diteruskan_ke_llm(k, ch):
    from data_api.shared.errors import Upstream

    def gagal(sql):
        raise Upstream("Lakehouse tidak dapat dibaca", "Code: 47. DB::Exception: Unknown identifier tahunx")

    ch.jawab_sql = gagal
    llm = LlmPalsu(balas("", alat("run_sql", sql="SELECT tahunx FROM silver.x")), balas("ok"))
    ev = jalan(k, llm)
    assert next(e for e in ev if e["type"] == "step_done")["error"] == (
        "Lakehouse tidak dapat dibaca: Code: 47. DB::Exception: Unknown identifier tahunx"
    )


def test_make_chart_galat_dan_batas(k, ch):
    ch.jawab_sql = lambda sql: [{"tahun": "2025", "jumlah": 3}]
    llm = LlmPalsu(
        balas(
            "",
            alat("make_chart", title="A", kind="line", sql="SELECT 1 FROM silver.x", y=["tidak_ada"], x="tahun"),
            alat("make_chart", title="B", kind="bar", sql="SELECT 1 FROM silver.x", y=["jumlah"]),
            *[alat("make_chart", title="K", kind="kpi", sql="SELECT 1 FROM silver.x", y=["jumlah"]) for _ in range(9)],
        ),
        balas("ok"),
    )
    ev = jalan(k, llm)
    galat = [e["error"] for e in ev if e["type"] == "step_done" and not e["ok"]]
    assert galat == [
        "Kolom tidak ada di hasil query: tidak_ada. Kolom hasil: tahun, jumlah",
        "Parameter x wajib untuk jenis grafik ini",
        "Batas 8 grafik per jawaban tercapai",
    ]
    kpi = [e["chart"] for e in ev if e["type"] == "chart"]
    assert len(kpi) == 8 and "x" not in kpi[0] and kpi[0]["kind"] == "kpi"


def test_balasan_kosong_diminta_ulang(k):
    llm = LlmPalsu(balas(""), balas("Isi"))
    ev = jalan(k, llm)
    assert llm.panggilan[1]["pesan"][-2:] == [
        {"role": "assistant", "content": ""},
        {"role": "user", "content": prompt.BALASAN_KOSONG},
    ]
    assert ev[-2]["text"] == "Isi"


def test_angka_tak_terverifikasi_satu_putaran_perbaikan(k):
    llm = LlmPalsu(balas("Ada 5.432 wisman."), balas("Ada 5.432 wisman, sungguh."))
    ev = jalan(k, llm)
    assert {"type": "status", "text": "Memverifikasi angka…"} in ev
    assert llm.panggilan[1]["pesan"][-1]["content"] == prompt.ANGKA_TIDAK_DITEMUKAN.format(daftar="5.432")
    assert len(llm.panggilan) == 2 and ev[-1]["unverified"] == ["5.432"]


def test_pembatalan_menghentikan_loop(k, ch):
    batal = threading.Event()
    llm = LlmPalsu(
        balas("", alat("search_data", query="hotel"), alat("run_sql", sql="SELECT 1 FROM silver.x")),
        balas("tidak sampai"),
        sesudah=lambda n: batal.set(),
    )
    events: list[dict] = []
    with pytest.raises(Dibatalkan):
        agen.jalankan(k, "ask", [PesanRiwayat("user", "x")], llm, events.append, batal)
    assert len(llm.panggilan) == 1
    assert "step" not in jenis(events) and not [s for s in ch.log if s.startswith("SELECT * FROM (")]


def test_batal_sebelum_mulai_tanpa_query(k, ch):
    batal = threading.Event()
    batal.set()
    with pytest.raises(Dibatalkan):
        jalan(k, LlmPalsu(balas("x")), batal=batal)
    assert ch.log == []


def test_argumen_rusak_dan_tool_tak_dikenal(k):
    rusak = {"id": "c1", "type": "function", "function": {"name": "run_sql", "arguments": "{bukan json"}}
    asing = {"id": "c2", "type": "function", "function": {"name": "hapus", "arguments": ""}}
    llm = LlmPalsu(balas("", rusak, asing), balas("ok"))
    jalan(k, llm)
    hasil = [m["content"] for m in llm.panggilan[1]["pesan"] if m["role"] == "tool"]
    assert hasil == ['{"error":"Argumen tool bukan JSON yang valid"}', '{"error":"Tool tidak dikenal: hapus"}']


def test_describe_table(k):
    llm = LlmPalsu(balas("", alat("describe_table", tables=["serving.mart_wisman", "tidak_ada"])), balas("ok"))
    ev = jalan(k, llm)
    assert ev[2]["label"] == "Membaca struktur: serving.mart_wisman, tidak_ada"
    assert ev[3] == {
        "type": "step_done",
        "id": ev[2]["id"],
        "ok": True,
        "tables": [{"fq": "serving.mart_wisman", "rows": 6}],
    }
    hasil = llm.panggilan[1]["pesan"][-1]["content"]
    assert hasil.startswith("serving.mart_wisman (6 baris)\n  grain: satu baris per tahun × bulan × negara")
    assert hasil.endswith("tidak_ada: tabel tidak ada. Cek nama di DATA MAP.")


@pytest.mark.parametrize("kasus", GOLDEN["angka"], ids=lambda c: c["jawaban"][:30])
def test_angka_tak_terverifikasi_sama_dengan_v2(kasus):
    hasil = agen.angka_tak_terverifikasi(kasus["jawaban"], {float(x) for x in kasus["pool"]}, kasus["pertanyaan"])
    assert hasil == kasus["hasil"]


# ---------- paritas teks dengan agent.ts (SPEC §3.1, plan A4) ----------


def _ts() -> str:
    return AGENT_TS.read_text(encoding="utf-8")


def _objek_ts_ke_json(teks: str) -> object:
    """Literal objek TS sederhana (kunci tanpa kutip, string kutip ganda) → JSON."""
    teks = teks.replace("[...CHART_KINDS]", json.dumps(list(prompt.CHART_KINDS)))
    teks = re.sub(r'("(?:\\.|[^"\\])*")|\b([A-Za-z_]\w*)\s*:', lambda m: m[1] or f'"{m[2]}":', teks)
    return json.loads(re.sub(r",(\s*[}\]])", r"\1", teks))


@perlu_ts
@pytest.mark.parametrize("nama", ["SYSTEM_BASE", "SYSTEM_ASK", "SYSTEM_BI", "LANGUAGE_LINE"])
def test_prompt_sistem_identik_dengan_v2(nama):
    m = re.search(rf"const {nama} = `((?:\\.|[^`\\])*)`;", _ts(), re.S)
    assert m, nama
    assert "${" not in m[1]
    assert getattr(prompt, nama) == m[1].replace("\\`", "`")


@perlu_ts
def test_tools_identik_dengan_v2():
    m = re.search(r"const TOOLS: ToolDef\[\] = (\[.*?\n\]);", _ts(), re.S)
    assert m
    assert _objek_ts_ke_json(m[1]) == prompt.TOOLS


@perlu_ts
def test_konstanta_identik_dengan_v2():
    ts = _ts()
    kinds = re.search(r"export const CHART_KINDS = \[(.*?)\] as const;", ts, re.S)[1]
    assert tuple(re.findall(r'"(\w+)"', kinds)) == prompt.CHART_KINDS
    assert int(re.search(r"const TOOL_RESULT_MAX = (\d+);", ts)[1]) == agen.TOOL_RESULT_MAX
    assert int(re.search(r"const MAX_ITER = (\d+);", ts)[1]) == agen.MAX_ITER
    assert int(re.search(r"opts\.history\.slice\(-(\d+)\)", ts)[1]) == agen.RIWAYAT_MAKS
    assert int(re.search(r"ctx\.charts >= (\d+)", ts)[1]) == agen.MAKS_GRAFIK
    catatan = re.search(r"function modeNote.*?\n}", ts, re.S)[0]
    assert re.findall(r'"(\[Mode[^"]*)"', catatan) == [prompt.CATATAN_MODE["bi"], prompt.CATATAN_MODE["ask"]]


def _js(s: str) -> str:
    return s.replace("\\", "\\\\").replace("\n", "\\n")


@perlu_ts
@pytest.mark.parametrize(
    "teks",
    [
        _js(prompt.KEPALA_DATA_MAP),
        _js(prompt.KEPALA_DETAIL_GOLD),
        _js(prompt.KEPALA_DETAIL_RELEVAN),
        prompt.MINTA_JAWABAN_AKHIR,
        prompt.BALASAN_KOSONG,
        prompt.ANGKA_TIDAK_DITEMUKAN.split("{daftar}")[0],
        prompt.ANGKA_TIDAK_DITEMUKAN.split("{daftar}. ")[1],
    ],
)
def test_teks_instruksi_loop_ada_di_v2(teks):
    assert teks in _ts()


TEKS_AGEN = [
    "Membaca peta data…",
    "Menganalisis pertanyaan…",
    "Menyusun langkah berikutnya…",
    "Memverifikasi angka…",
    "Mencari data: “",
    "Membaca struktur: ",
    "Menjalankan query",
    "Membuat grafik: ",
    "Tidak ada tabel yang cocok. Coba kata kunci lain atau lihat DATA MAP.",
    ": tabel tidak ada. Cek nama di DATA MAP.",
    " baris ditampilkan — agregasikan di SQL.",
    "Batas 8 grafik per jawaban tercapai",
    "Query tidak mengembalikan baris — grafik tidak dibuat",
    "Kolom tidak ada di hasil query: ",
    "Parameter x wajib untuk jenis grafik ini",
    "Perbaiki SQL/kolom lalu panggil make_chart lagi.",
    "Argumen tool bukan JSON yang valid",
    "Tool tidak dikenal: ",
    "(Query yang dipakai di jawaban ini:",
    "(grafik)",
    "Pesan terakhir harus dari user",
]


@perlu_ts
@pytest.mark.parametrize("teks", TEKS_AGEN)
def test_teks_event_dan_tool_sama_dengan_v2(teks):
    py = (Path(agen.__file__)).read_text(encoding="utf-8")
    assert teks in _ts(), "teks tidak ada di agent.ts"
    assert teks in py, "teks tidak ada di agen.py"


def test_database_lain_ditolak_dengan_daftar_dari_clickhouse(k, ch):
    llm = LlmPalsu(balas("", alat("run_sql", sql="SELECT * FROM serving.mart_wisman a, bronze_x.t")), balas("ok"))
    ev = jalan(k, llm)
    assert next(e for e in ev if e["type"] == "step_done")["error"].startswith("Database 'bronze_x' tidak diizinkan")
    assert not [s for s in ch.log if s.startswith("SELECT * FROM (")]


def test_show_databases_gagal_semua_query_ditolak(k, ch):
    ch.database_gagal = True
    llm = LlmPalsu(
        balas(
            "",
            alat("run_sql", sql="SELECT 1 FROM serving.mart_wisman"),
            alat("make_chart", title="A", kind="kpi", sql="SELECT 1 AS n FROM silver.x", y=["n"]),
        ),
        balas("ok"),
    )
    ev = jalan(k, llm)
    galat = [e["error"] for e in ev if e["type"] == "step_done"]
    assert galat == ["Daftar database tidak dapat dibaca; query AI ditolak demi keamanan"] * 2
    assert not [s for s in ch.log if s.startswith("SELECT * FROM (")]


def test_daftar_database_di_cache(k, ch):
    llm = LlmPalsu(*[balas("", alat("run_sql", sql="SELECT 1 FROM silver.x")) for _ in range(3)], balas("ok"))
    jalan(k, llm)
    assert ch.log.count("SHOW DATABASES") == 1


def test_isi_queries_riwayat_dipotong():
    """Tiap entri `queries` dipotong 4.000 karakter seperti `content` (riwayat ikut dikirim ke LLM)."""
    from data_api.features.ai.router import validasi_body

    _, riwayat, _ = validasi_body(
        {
            "messages": [
                {"role": "assistant", "content": "a", "queries": ["x" * 10_000, {"y": "z" * 10_000}]},
                {"role": "user", "content": "b"},
            ]
        }
    )
    assert [len(q) for q in riwayat[0].queries] == [4000, 4000]


def test_verifikasi_angka_berhenti_pada_batas():
    """Jawaban raksasa (mis. LLM mode mandiri) tidak membuat verifikasi angka memeriksa tanpa batas."""
    jawaban = " ".join(str(1_000_000 + i) for i in range(50_000))
    assert agen.angka_tak_terverifikasi(jawaban, set(range(5000)), "") == [str(1_000_000 + i) for i in range(12)]
    assert agen.MAKS_ANGKA_DIPERIKSA == 300
