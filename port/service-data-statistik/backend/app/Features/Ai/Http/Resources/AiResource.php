<?php

namespace App\Features\Ai\Http\Resources;

use App\Shared\DataApi\DataApiResponse;
use App\Shared\Http\ApiResponse;
use Illuminate\Contracts\Support\Responsable;
use Illuminate\Http\JsonResponse;

/** Envelope portal untuk status AI: `data` diteruskan mentah. */
final class AiResource implements Responsable
{
    /** @param array{respons: DataApiResponse, sumber: 'data_api'|'cache'|null, stale: bool} $hasil */
    public function __construct(private readonly array $hasil) {}

    public function toResponse($request): JsonResponse
    {
        return ApiResponse::sukses($this->hasil['respons']->data, $this->hasil['respons']->meta, $this->hasil['sumber'], $this->hasil['stale']);
    }
}
