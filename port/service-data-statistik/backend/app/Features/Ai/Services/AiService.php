<?php

namespace App\Features\Ai\Services;

use App\Features\Ai\Contracts\AiSource;
use App\Shared\Cache\BacaCache;
use App\Shared\DataApi\DataApiException;
use App\Shared\DataApi\DataApiResponse;
use App\Shared\DataApi\JsonMentah;
use App\Shared\Support\KunciQuery;
use Psr\Http\Message\ResponseInterface;
use stdClass;

/**
 * Jakpar AI (SPEC Jakpar AI §4). Agen berjalan di Data API; portal hanya meneruskan.
 *
 * Mode `dataapi` memakai LLM milik Data API. Mode `mandiri` mengirim URL, model, dan kunci LLM
 * Dinas sebagai header X-LLM-* (§3.5) di setiap request; kunci tidak pernah disimpan atau dicatat.
 *
 * @phpstan-type Hasil array{respons: DataApiResponse, sumber: 'data_api'|'cache'|null, stale: false}
 */
final class AiService
{
    private const STATUS_DETIK = 60;

    public function __construct(
        private readonly AiSource $sumber,
        private readonly BacaCache $cache,
    ) {}

    /**
     * @param  array{mode: string, messages: list<array<string, mixed>>, session?: string}  $body
     * @return array{aliran: ResponseInterface, log: array{mode: string, llm: string, pesan: int}}
     */
    public function chat(array $body): array
    {
        $header = $this->headerLlm();
        if ($header === null) {
            throw new DataApiException('AI_TIDAK_DIKONFIGURASI', 503, 'Jakpar AI belum dikonfigurasi.');
        }

        return [
            'aliran' => $this->sumber->chat($body, $header),
            'log' => ['mode' => $body['mode'], 'llm' => $this->mode(), 'pesan' => count($body['messages'])],
        ];
    }

    /** @return Hasil */
    public function status(): array
    {
        $header = $this->headerLlm();
        if ($header === null) {
            // Mandiri tanpa konfigurasi lengkap, atau AI_MODE tak dikenal: dijawab portal sendiri, Data API tidak dipanggil.
            $data = JsonMentah::encode(['model' => config('ai.llm_model') ?: null, 'configured' => false, 'mode' => $this->mode() ?? 'mandiri']);

            return ['respons' => new DataApiResponse($data, new stdClass), 'sumber' => null, 'stale' => false];
        }

        $kunci = KunciQuery::buat('ai.status', ['mode' => $this->mode(), 'model' => $header['X-LLM-Model'] ?? null]);

        return $this->cache->baca($kunci, fn () => $this->sumber->status($header), self::STATUS_DETIK);
    }

    /**
     * Huruf besar/kecil dan spasi diabaikan; nilai selain dataapi/mandiri → null (belum dikonfigurasi).
     *
     * @return 'dataapi'|'mandiri'|null
     */
    private function mode(): ?string
    {
        $mode = strtolower(trim((string) config('ai.mode')));

        return in_array($mode, ['dataapi', 'mandiri'], true) ? $mode : null;
    }

    /**
     * Header X-LLM-* (§3.5): kosong di mode dataapi; null bila mode mandiri tetapi konfigurasinya
     * tidak lengkap, atau AI_MODE tidak dikenal (salah ketik tidak boleh diam-diam memakai LLM dan
     * tagihan Data API).
     *
     * @return array<string, string>|null
     */
    private function headerLlm(): ?array
    {
        $mode = $this->mode();
        if ($mode === 'dataapi') {
            return [];
        }
        if ($mode === null) {
            return null;
        }
        $header = [
            'X-LLM-URL' => (string) config('ai.llm_url'),
            'X-LLM-Model' => (string) config('ai.llm_model'),
            'X-LLM-Key' => (string) config('ai.llm_key'),
        ];

        return in_array('', $header, true) ? null : $header;
    }
}
