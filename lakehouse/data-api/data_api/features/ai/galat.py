"""Galat fitur AI, mengikuti pola `shared/errors.py` (bentuk `{"error": {code, message, detail}}`).

Semuanya dikirim sebagai status HTTP sebelum aliran dimulai (SPEC §3.2–3.5); galat sesudah aliran
dimulai menjadi event `{"type":"error"}`.
"""

from __future__ import annotations

from data_api.shared.errors import ApiError


class AiTidakDikonfigurasi(ApiError):
    status, code = 503, "AI_TIDAK_DIKONFIGURASI"


class AiSibuk(ApiError):
    status, code = 429, "AI_SIBUK"


class KuotaAiHabis(ApiError):
    status, code = 429, "KUOTA_AI_HABIS"


class AiMandiriDitolak(ApiError):
    status, code = 403, "AI_MANDIRI_DITOLAK"


class LlmHeaderTidakLengkap(ApiError):
    status, code = 400, "LLM_HEADER_TIDAK_LENGKAP"


class LlmUrlDitolak(ApiError):
    status, code = 400, "LLM_URL_DITOLAK"
