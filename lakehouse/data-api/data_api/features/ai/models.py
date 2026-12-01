"""Model fitur AI: riwayat percakapan (`HistoryMsg` v2) dan bentuk `data` `GET /v1/ai/status`.

Event aliran (`AgentEvent` v2) dibangun sebagai dict di `agen.py` supaya bentuk JSON-nya identik
dengan v2: field opsional dihilangkan, bukan `null`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

ModeAi = Literal["ask", "bi"]
ModeLlm = Literal["dataapi", "mandiri"]


@dataclass(frozen=True)
class PesanRiwayat:
    role: Literal["user", "assistant"]
    content: str
    queries: list[str] | None = None


class StatusAi(BaseModel):
    model: str
    configured: bool
    mode: ModeLlm
