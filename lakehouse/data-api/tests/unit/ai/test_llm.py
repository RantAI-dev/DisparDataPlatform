"""Klien LLM (plan A2): pola ulang, header sesi per mode, pemilihan kunci, kunci tidak bocor."""

import json
import logging
import threading

import httpx
import pytest

from data_api.features.ai import llm
from data_api.shared.konfigurasi import muat

KUNCI = "sk-rahasia-kunci-uji-123"
BALASAN = {"choices": [{"message": {"content": "Halo", "tool_calls": []}}], "usage": {"prompt_tokens": 3}}


@pytest.fixture(autouse=True)
def tanpa_jeda(monkeypatch):
    jeda: list[float] = []
    monkeypatch.setattr(llm, "JEDA_ULANG", (1.5, 4.0))
    monkeypatch.setattr(llm.KlienLlm, "_tidur", lambda self, d, batal: jeda.append(d))
    return jeda


def klien(handler, mode="dataapi", url="https://llm.contoh.id/v1", model="model-x") -> llm.KlienLlm:
    return llm.KlienLlm(llm.KonfigLlm(url, model, KUNCI, mode), transport=httpx.MockTransport(handler))


def urutan(*respons):
    """Handler yang menjawab berurutan dan mencatat request."""
    sisa = list(respons)
    tercatat: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        tercatat.append(req)
        r = sisa.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    return handler, tercatat


def test_konfigurasi_env_bawaan_dan_repr_tanpa_kunci():
    k = muat({"DATA_API_TOKENS": "a:" + "0" * 64, "LLM_KEY": KUNCI, "AI_KLIEN_MANDIRI": " dispar-server, ,lain "})
    assert (k.llm_url, k.llm_model) == ("https://opencode.ai/inference/go/openai/v1", "deepseek-v4.1-flash")
    assert (k.ai_maks_serentak, k.ai_maks_harian, k.ai_klien_mandiri) == (4, 300, frozenset({"dispar-server", "lain"}))
    assert k.llm_key == KUNCI
    assert KUNCI not in repr(k) and KUNCI not in str(k)
    kosong = muat({"DATA_API_TOKENS": "a:" + "0" * 64, "LLM_URL": "https://x.id/v1/"})
    assert (kosong.llm_key, kosong.llm_url, kosong.ai_klien_mandiri) == ("", "https://x.id/v1", frozenset())


def test_repr_konfig_llm_tanpa_kunci():
    k = llm.KonfigLlm("https://x.id", "m", KUNCI, "mandiri")
    assert KUNCI not in repr(k) and KUNCI not in str(k)


def test_permintaan_dan_balasan():
    handler, req = urutan(
        httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "<think>pikir dulu</think> Jawaban",
                            "reasoning_content": "nalar",
                            "tool_calls": [
                                {"id": "c1", "type": "function", "function": {"name": "run_sql", "arguments": "{}"}},
                                {"id": "c2", "type": "function", "function": {"name": ""}},
                                {"id": "c3", "function": "bukan objek"},
                            ],
                        }
                    }
                ],
                "usage": {"prompt_tokens": 1},
            },
        )
    )
    b = klien(handler).chat_dengan_tools([{"role": "user", "content": "x"}], [{"type": "function"}], sesi="abc-1")
    assert (b.content, b.reasoning) == ("Jawaban", "nalar\npikir dulu")
    assert [t["id"] for t in b.tool_calls] == ["c1"]
    assert b.usage == {"prompt_tokens": 1}
    r = req[0]
    assert str(r.url) == "https://llm.contoh.id/v1/chat/completions"
    assert r.headers["authorization"] == f"Bearer {KUNCI}"
    assert r.headers["user-agent"] == llm.USER_AGENT
    assert r.headers["x-opencode-session"] == "abc-1"
    isi = json.loads(r.content)
    assert isi == {
        "model": "model-x",
        "messages": [{"role": "user", "content": "x"}],
        "tools": [{"type": "function"}],
        "tool_choice": "auto",
        "temperature": 0.2,
        "max_tokens": 4096,
        "stream": False,
    }


def test_tanpa_tools_tidak_mengirim_tool_choice():
    handler, req = urutan(httpx.Response(200, json=BALASAN))
    klien(handler).chat_dengan_tools([], [])
    assert "tools" not in json.loads(req[0].content) and "tool_choice" not in json.loads(req[0].content)


def test_sesi_cadangan_hanya_mode_dataapi():
    handler, req = urutan(httpx.Response(200, json=BALASAN), httpx.Response(200, json=BALASAN))
    klien(handler).chat_dengan_tools([], [])
    assert req[0].headers["x-opencode-session"].startswith("atlas-")
    klien(handler, mode="mandiri").chat_dengan_tools([], [], sesi="abc")
    assert "x-opencode-session" not in req[1].headers


@pytest.mark.parametrize("kode", [408, 409, 429, 500, 502, 503, 504])
def test_ulang_pada_kode_sementara(kode, tanpa_jeda):
    handler, req = urutan(httpx.Response(kode, text="sibuk"), httpx.Response(kode), httpx.Response(200, json=BALASAN))
    assert klien(handler).chat_dengan_tools([], []).content == "Halo"
    assert len(req) == 3 and tanpa_jeda == [1.5, 4.0]


def test_menyerah_sesudah_dua_ulang(tanpa_jeda):
    handler, req = urutan(*[httpx.Response(503, text="x" * 500)] * 3)
    with pytest.raises(llm.GalatLlm) as e:
        klien(handler).chat_dengan_tools([], [])
    assert str(e.value) == "LLM 503: " + "x" * 300
    assert len(req) == 3 and tanpa_jeda == [1.5, 4.0]


@pytest.mark.parametrize("kode", [400, 401, 404, 302])
def test_tidak_ulang_pada_galat_lain(kode, tanpa_jeda):
    handler, req = urutan(httpx.Response(kode, text="tolak", headers={"location": "http://10.0.0.1/"}))
    with pytest.raises(llm.GalatLlm, match=f"LLM {kode}: tolak"):
        klien(handler).chat_dengan_tools([], [])
    assert len(req) == 1 and tanpa_jeda == []


def test_ulang_pada_galat_jaringan(tanpa_jeda):
    handler, req = urutan(httpx.ConnectError("putus"), httpx.Response(200, json=BALASAN))
    assert klien(handler).chat_dengan_tools([], []).content == "Halo"
    assert len(req) == 2 and tanpa_jeda == [1.5]


def test_kunci_disaring_dari_galat_dan_tidak_dicatat(caplog):
    caplog.set_level(logging.DEBUG)
    handler, _ = urutan(httpx.Response(401, text=f"Invalid API key: {KUNCI}"))
    with pytest.raises(llm.GalatLlm) as e:
        klien(handler).chat_dengan_tools([], [])
    assert KUNCI not in str(e.value) and llm.TERSAMAR in str(e.value)
    handler, _ = urutan(*[httpx.ConnectError(f"gagal {KUNCI}")] * 3)
    with pytest.raises(llm.GalatLlm) as e:
        klien(handler).chat_dengan_tools([], [])
    assert KUNCI not in str(e.value)
    assert KUNCI not in caplog.text


def test_balasan_tanpa_pesan():
    handler, _ = urutan(httpx.Response(200, json={"choices": []}))
    with pytest.raises(llm.GalatLlm, match="LLM tidak mengembalikan pesan"):
        klien(handler).chat_dengan_tools([], [])


def test_batal_sebelum_panggilan():
    handler, req = urutan(httpx.Response(200, json=BALASAN))
    batal = threading.Event()
    batal.set()
    with pytest.raises(llm.Dibatalkan):
        klien(handler).chat_dengan_tools([], [], batal=batal)
    assert req == []


def test_batal_saat_menunggu_ulang(monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(llm, "JEDA_ULANG", (0.01, 0.01))
    batal = threading.Event()

    def handler(req):
        batal.set()
        return httpx.Response(503)

    with pytest.raises(llm.Dibatalkan):
        klien(handler).chat_dengan_tools([], [], batal=batal)
