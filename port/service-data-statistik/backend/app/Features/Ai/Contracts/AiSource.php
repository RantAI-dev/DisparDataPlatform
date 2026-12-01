<?php

namespace App\Features\Ai\Contracts;

use App\Shared\DataApi\DataApiResponse;
use Psr\Http\Message\ResponseInterface;

/** Sumber Jakpar AI. `$header` berisi X-LLM-* mode mandiri (kosong di mode dataapi). */
interface AiSource
{
    /**
     * Percakapan sebagai aliran NDJSON: body tidak dibaca ke memori.
     *
     * @param  array<string, mixed>  $body  sudah divalidasi Request
     * @param  array<string, string>  $header
     */
    public function chat(array $body, array $header): ResponseInterface;

    /** @param array<string, string> $header */
    public function status(array $header): DataApiResponse;
}
