<?php

namespace App\Shared\DataApi;

use Illuminate\Http\Client\ConnectionException;
use Psr\Http\Message\ResponseInterface;
use SensitiveParameter;

/**
 * Klien aliran (kelas S, SPEC §4.6): timeout panjang, tanpa retry, body tidak dibaca ke memori.
 * Pemakainya (ekspor Dataset, chat Ai) meneruskan body ke browser sebagai StreamedResponse.
 */
class DataApiStream
{
    public function __construct(private readonly DataApiClient $klien) {}

    /** @param array<string, scalar|array<scalar>|null> $query */
    public function buka(string $path, array $query = []): ResponseInterface
    {
        try {
            $res = $this->klien->http()
                ->timeout((int) config('dataapi.timeout_stream'))
                ->withOptions(['stream' => true])
                ->get($this->klien->url($path, $query));
        } catch (ConnectionException $e) {
            throw DataApiException::tidakTersedia(DataApiClient::jalur($path), $e->getMessage());
        }
        if (! $res->successful()) {
            throw DataApiClient::exceptionDari($res, jalurHulu: $path);
        }

        return $res->toPsrResponse();
    }

    /**
     * POST JSON lalu buka respons sebagai aliran (mis. NDJSON /v1/ai/chat). Galat sebelum aliran
     * dimulai diteruskan dengan status dan pesan Data API (DataApiClient::exceptionDari, teruskan).
     *
     * @param  array<string, mixed>  $body
     * @param  array<string, string>  $header  header tambahan; tidak pernah dicatat
     */
    public function kirim(string $path, array $body, #[SensitiveParameter] array $header = []): ResponseInterface
    {
        try {
            $res = $this->klien->http()
                ->timeout((int) config('dataapi.timeout_stream'))
                ->withHeaders($header)
                ->withOptions(['stream' => true])
                ->post($this->klien->url($path), $body);
        } catch (ConnectionException $e) {
            throw DataApiException::tidakTersedia(DataApiClient::jalur($path), $e->getMessage());
        }
        if (! $res->successful()) {
            throw DataApiClient::exceptionDari($res, teruskan: true, jalurHulu: $path);
        }

        return $res->toPsrResponse();
    }
}
