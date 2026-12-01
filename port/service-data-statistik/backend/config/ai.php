<?php

// Jakpar AI (SPEC Jakpar AI §4). Satu-satunya tempat env AI_* dibaca.
return [
    // dataapi = LLM dan kunci milik Data API; mandiri = LLM milik Dinas, dikirim sebagai header X-LLM-*.
    'mode' => env('AI_MODE', 'dataapi'),

    // Hanya dipakai mode mandiri. Ketiganya wajib; satu kosong → AI dianggap belum dikonfigurasi.
    'llm_url' => (string) env('AI_LLM_URL', ''),
    'llm_model' => (string) env('AI_LLM_MODEL', ''),
    'llm_key' => (string) env('AI_LLM_KEY', ''),

    // Throttle `ai` per IP untuk ai/chat (J-2). Dinaikkan hanya untuk e2e (scripts/ci/laravel-e2e.sh).
    'batas_per_menit' => (int) env('AI_BATAS_PER_MENIT', 6),
    'batas_per_hari' => (int) env('AI_BATAS_PER_HARI', 60),
];
