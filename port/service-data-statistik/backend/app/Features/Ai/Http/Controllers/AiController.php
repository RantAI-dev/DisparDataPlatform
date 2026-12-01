<?php

namespace App\Features\Ai\Http\Controllers;

use App\Features\Ai\Http\Requests\ChatRequest;
use App\Features\Ai\Http\Resources\AiResource;
use App\Features\Ai\Http\Resources\ChatResource;
use App\Features\Ai\Services\AiService;

final class AiController
{
    public function __construct(private readonly AiService $layanan) {}

    /**
     * Tanya Jakpar AI
     *
     * Asisten data pariwisata DKI. Jawaban dialirkan sebagai NDJSON (`application/x-ndjson`), satu
     * event per baris: `status`, `step`, `step_done`, `chart`, `answer`, `done`, `error`, dan `ping`
     * (tiap 15 detik selama menunggu). Galat setelah aliran dimulai dikirim sebagai event `error`.
     * Dibatasi 6 pertanyaan per menit dan 60 per hari per IP; body paling besar 64 KB.
     */
    public function chat(ChatRequest $r): ChatResource
    {
        return new ChatResource($this->layanan->chat($r->untukDataApi()));
    }

    /**
     * Status Jakpar AI
     *
     * Model yang dipakai, apakah LLM sudah dikonfigurasi, dan mode LLM (`dataapi` atau `mandiri`).
     * Kunci LLM tidak pernah dikirim. Di-cache 60 detik.
     */
    public function status(): AiResource
    {
        return new AiResource($this->layanan->status());
    }
}
