<?php

namespace App\Features\Ai\Sources;

use App\Features\Ai\Contracts\AiSource;
use App\Shared\DataApi\DataApiClient;
use App\Shared\DataApi\DataApiResponse;
use App\Shared\DataApi\DataApiStream;
use Psr\Http\Message\ResponseInterface;
use SensitiveParameter;

final class DataApiAiSource implements AiSource
{
    public function __construct(
        private readonly DataApiClient $dataApi,
        private readonly DataApiStream $aliran,
    ) {}

    public function chat(array $body, #[SensitiveParameter] array $header): ResponseInterface
    {
        return $this->aliran->kirim('/v1/ai/chat', $body, $header);
    }

    public function status(#[SensitiveParameter] array $header): DataApiResponse
    {
        return $this->dataApi->get('/v1/ai/status', header: $header);
    }
}
