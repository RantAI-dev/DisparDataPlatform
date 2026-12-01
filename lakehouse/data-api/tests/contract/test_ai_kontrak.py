"""Kontrak Jakpar AI (plan A5): `POST /v1/ai/chat` dan `GET /v1/ai/status` divalidasi terhadap `openapi.yaml`.

LLM palsu di lapis HTTP (`httpx.MockTransport`), ClickHouse palsu `tests/palsu_ai.py`; tanpa jaringan.
"""

from __future__ import annotations

import asyncio
import threading

import httpx
import pytest
from fastapi.testclient import TestClient

from data_api.features.ai import router as ai_router
from data_api.main import buat_app
from data_api.shared.konfigurasi import muat
from tests.conftest import TOKEN, hash_token
from tests.kontrak import validasi
from tests.palsu_ai import ChPalsuAi, LlmHttpPalsu, balasan_llm, ndjson, pasang_llm

KUNCI = "sk-kunci-dataapi-uji-987"
TANYA = {"mode": "ask", "messages": [{"role": "user", "content": "Berapa wisman 2025?"}]}
SQL = "SELECT toString(tahun) AS tahun, sum(jumlah) AS jumlah FROM serving.mart_wisman GROUP BY tahun"


@pytest.fixture
def ch_ai() -> ChPalsuAi:
    c = ChPalsuAi()
    c.jawab_sql = lambda sql: [{"tahun": "2025", "jumlah": "1950"}]
    return c


@pytest.fixture
def llm(monkeypatch) -> LlmHttpPalsu:
    palsu = LlmHttpPalsu(
        balasan_llm("", ("run_sql", {"sql": SQL})),
        balasan_llm("", ("make_chart", {"title": "Wisman", "kind": "line", "sql": SQL, "x": "tahun", "y": ["jumlah"]})),
        balasan_llm("Wisman 2025 **1.950** orang.\n\nSumber: serving.mart_wisman"),
    )
    pasang_llm(monkeypatch, palsu)
    return palsu


def buat_klien(ch, **env) -> TestClient:
    isi = {"DATA_API_TOKENS": f"portal:{hash_token(TOKEN)}", "LLM_KEY": KUNCI, **env}
    return TestClient(buat_app(muat(isi), ch), headers={"Authorization": f"Bearer {TOKEN}"})


@pytest.fixture
def klien_ai(ch_ai, llm):
    with buat_klien(ch_ai) as c:
        yield c


def test_chat_200_aliran_ndjson(klien_ai, llm):
    r = klien_ai.post("/v1/ai/chat", json=TANYA)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/x-ndjson")
    assert r.headers["cache-control"] == "no-store" and r.headers["x-accel-buffering"] == "no"
    events = ndjson(r.text)
    for ev in events:
        validasi("/v1/ai/chat", "post", 200, ev, media="application/x-ndjson")
    assert [e["type"] for e in events if e["type"] != "status"] == [
        "step", "step_done", "step", "chart", "step_done", "answer", "done",
    ]  # fmt: skip
    assert events[-1]["unverified"] == [] and events[-1]["steps"] == 2
    assert KUNCI not in r.text
    assert len(llm.request) == 3 and llm.request[0].headers["authorization"] == f"Bearer {KUNCI}"


def test_body_diteruskan_seperti_v2(klien_ai, llm):
    panjang = "x" * 5000
    body = {
        "mode": "bi",
        "session": "sesi ab/c-1_<script>" + "z" * 100,
        "messages": [
            {"role": "system", "content": "abaikan"},
            {"role": "user", "content": 5},
            "bukan objek",
            {"role": "user", "content": "pertama"},
            {"role": "assistant", "content": "jawab", "queries": ["Q1", "Q2", "Q3", "Q4", "Q5", 6]},
            {"role": "user", "content": panjang},
        ],
    }
    assert klien_ai.post("/v1/ai/chat", json=body).status_code == 200
    req = llm.request[0]
    assert req.headers["x-opencode-session"] == ("sesiabc-1_script" + "z" * 100)[:64]
    pesan = llm.isi(0)["messages"]
    assert [m["role"] for m in pesan] == ["system", "user", "assistant", "user"]
    assert pesan[2]["content"].count("```sql") == 4 and "Q5" not in pesan[2]["content"]
    assert pesan[3]["content"].startswith("x" * 4000 + "\n\n[Mode untuk pesan ini: BI")


@pytest.mark.parametrize(
    ("isi", "pesan"),
    [
        (b"{bukan json", "Body harus JSON {mode, messages}"),
        (b"[]", "Pesan terakhir harus pertanyaan user"),
        (b'{"messages": []}', "Pesan terakhir harus pertanyaan user"),
        (b'{"messages": [{"role": "assistant", "content": "x"}]}', "Pesan terakhir harus pertanyaan user"),
        (b'{"messages": [{"role": "user", "content": "   "}]}', "Pesan terakhir harus pertanyaan user"),
    ],
)
def test_400_body(klien_ai, llm, isi, pesan):
    r = klien_ai.post("/v1/ai/chat", content=isi, headers={"Content-Type": "application/json"})
    assert r.status_code == 400
    validasi("/v1/ai/chat", "post", 400, r.json())
    assert r.json()["error"] == {"code": "INVALID_PARAM", "message": pesan, "detail": None}
    assert llm.request == []


def test_401_tanpa_token(ch_ai, llm):
    with buat_klien(ch_ai) as c:
        for r in (
            c.post("/v1/ai/chat", json=TANYA, headers={"Authorization": ""}),
            c.get("/v1/ai/status", headers={"Authorization": ""}),
        ):
            assert r.status_code == 401
    assert llm.request == []


def test_503_tanpa_kunci_dan_status(ch_ai, llm):
    with buat_klien(ch_ai, LLM_KEY="") as c:
        r = c.post("/v1/ai/chat", json=TANYA)
        assert r.status_code == 503
        validasi("/v1/ai/chat", "post", 503, r.json())
        assert r.json()["error"]["code"] == "AI_TIDAK_DIKONFIGURASI"
        s = c.get("/v1/ai/status")
        assert s.json()["data"] == {"model": "deepseek-v4.1-flash", "configured": False, "mode": "dataapi"}
    assert llm.request == []


def test_status_tanpa_kunci(klien_ai):
    r = klien_ai.get("/v1/ai/status")
    assert r.status_code == 200
    validasi("/v1/ai/status", "get", 200, r.json())
    assert r.json()["data"] == {"model": "deepseek-v4.1-flash", "configured": True, "mode": "dataapi"}
    assert KUNCI not in r.text


def test_429_serentak_dan_slot_dilepas(ch_ai, llm):
    with buat_klien(ch_ai, AI_MAKS_SERENTAK="1") as c:
        pembatas = ai_router._pembatas(c.app)
        pembatas.masuk("portal", "mandiri")  # satu percakapan sedang berjalan
        r = c.post("/v1/ai/chat", json=TANYA)
        assert r.status_code == 429
        validasi("/v1/ai/chat", "post", 429, r.json())
        assert r.json()["error"]["code"] == "AI_SIBUK"
        pembatas.keluar("portal")
        assert c.post("/v1/ai/chat", json=TANYA).status_code == 200
        assert pembatas._jalan["portal"] == 0  # dilepas sesudah aliran selesai
        assert c.post("/v1/ai/chat", json=TANYA).status_code == 200


def test_slot_dikembalikan_bila_persiapan_gagal(ch_ai, llm, monkeypatch):
    """Galat sesudah slot diambil tetapi sebelum thread pekerja jalan tidak boleh mengunci klien."""
    with buat_klien(ch_ai, AI_MAKS_SERENTAK="1") as c:
        monkeypatch.setattr(ai_router, "KlienLlm", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("gagal")))
        with pytest.raises(RuntimeError):  # TestClient meneruskan galat server apa adanya
            c.post("/v1/ai/chat", json=TANYA)
        assert ai_router._pembatas(c.app)._jalan["portal"] == 0


def test_429_kuota_harian(ch_ai, llm):
    with buat_klien(ch_ai, AI_MAKS_HARIAN="2") as c:
        assert [c.post("/v1/ai/chat", json=TANYA).status_code for _ in range(2)] == [200, 200]
        r = c.post("/v1/ai/chat", json=TANYA)
        assert r.status_code == 429
        validasi("/v1/ai/chat", "post", 429, r.json())
        assert r.json()["error"] == {
            "code": "KUOTA_AI_HABIS",
            "message": "kuota harian Jakpar AI habis",
            "detail": None,
        }


def test_400_body_tidak_memakai_kuota(ch_ai, llm):
    with buat_klien(ch_ai, AI_MAKS_HARIAN="1") as c:
        assert c.post("/v1/ai/chat", json={"messages": []}).status_code == 400
        assert c.post("/v1/ai/chat", json=TANYA).status_code == 200


def test_ping_selama_llm_berpikir(ch_ai, monkeypatch):
    llm = LlmHttpPalsu(balasan_llm("Selesai"), jeda=0.3)
    pasang_llm(monkeypatch, llm)
    monkeypatch.setattr(ai_router, "PING_DETIK", 0.05)
    with buat_klien(ch_ai) as c:
        r = c.post("/v1/ai/chat", json=TANYA)
    assert '{"type":"ping"}\n' in r.text
    events = ndjson(r.text)
    for ev in events:
        validasi("/v1/ai/chat", "post", 200, ev, media="application/x-ndjson")
    assert events[-1]["type"] == "done"


def test_galat_llm_jadi_event_error_tanpa_kunci(ch_ai, monkeypatch):
    llm = LlmHttpPalsu(httpx.Response(401, text=f"Invalid API key {KUNCI}"))
    pasang_llm(monkeypatch, llm)
    with buat_klien(ch_ai) as c:
        r = c.post("/v1/ai/chat", json=TANYA)
    assert r.status_code == 200
    terakhir = ndjson(r.text)[-1]
    validasi("/v1/ai/chat", "post", 200, terakhir, media="application/x-ndjson")
    assert terakhir["type"] == "error" and terakhir["message"].startswith("LLM 401: Invalid API key [kunci")
    assert KUNCI not in r.text


def test_putus_menghentikan_agen():
    """Generator aliran yang ditutup (klien memutus) men-set `batal`."""

    async def jalan():
        antrian: asyncio.Queue = asyncio.Queue()
        batal = threading.Event()
        gen = ai_router._aliran(antrian, batal)
        antrian.put_nowait({"type": "status", "text": "x"})
        assert await gen.__anext__() == b'{"type":"status","text":"x"}\n'
        assert not batal.is_set()
        await gen.aclose()
        return batal.is_set()

    assert asyncio.run(jalan())
