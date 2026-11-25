<?php

namespace App\Shared\LogHistory;

use Illuminate\Http\Request;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Log;
use Symfony\Component\HttpFoundation\Response;
use Throwable;

/**
 * Mengirim catatan request non-GET /api/v1 ke History Service pusat Disparekraf (standar
 * "Log History middleware"). Dipanggil dari LogRequest::terminate(), yaitu setelah respons
 * terkirim: kegagalannya hanya dicatat ke berkas log, tidak pernah mengubah respons, dan tidak
 * pernah diulang. Fitur nonaktif bila `history.url` kosong.
 */
final class HistoryService
{
    /** Kunci yang tidak pernah ikut dikirim di `data`. */
    private const PARAM_RAHASIA = ['password', 'password_confirmation', 'token', 'api_token', '_token'];

    public function __construct(private readonly LogContext $konteks) {}

    public function kirim(Request $request, Response $response): void
    {
        if (! $this->aktif($request)) {
            return;
        }

        $payload = $this->payload($request, $response);

        try {
            $jawaban = Http::timeout((int) config('history.timeout', 5))->post((string) config('history.url'), $payload);

            if (! $jawaban->successful()) {
                Log::warning('history_service menolak catatan', [
                    'request_id' => $this->konteks->requestId(),
                    'status' => $jawaban->status(),
                    'menu_code' => $payload['menu_code'],
                ]);
            }
        } catch (Throwable $e) {
            Log::warning('history_service gagal dihubungi', [
                'request_id' => $this->konteks->requestId(),
                'error' => $e->getMessage(),
            ]);
        }
    }

    /**
     * Hanya request non-GET di grup /api/v1 yang dikirim. GET tetap tercatat di LOG_HISTORY
     * Oracle lewat jalur lama, tetapi tidak dikirim ke History Service.
     */
    private function aktif(Request $request): bool
    {
        return (string) config('history.url') !== ''
            && $request->method() !== 'GET'
            && $request->is('api/v1', 'api/v1/*');
    }

    /** @return array<string, mixed> */
    private function payload(Request $request, Response $response): array
    {
        $status = $response->getStatusCode();
        $isi = json_decode((string) $response->getContent(), true);
        $isi = is_array($isi) ? $isi : null;

        return [
            'module_id' => (int) config('history.module_id'),
            'menu_code' => $this->menuCode($request),
            // Portal publik tanpa login/SSO: pelakunya selalu akun layanan Sanctum (klien).
            'user_id' => 0,
            'username' => $request->user()?->name ?? 'guest',
            'method' => $request->method(),
            'router_endpoint' => $request->path(),
            'ip_address' => $request->ip(),
            'user_agent' => (string) $request->userAgent(),
            'data' => $this->dataAman($request),
            // Portal tidak punya entitas yang diubah; tidak ada data sebelum yang relevan.
            'data_before' => null,
            'response_code' => $status,
            'error_message' => $status >= 400 ? $this->pesanError($isi) : null,
            'response_data' => $isi['data'] ?? null,
            'execution_time' => $this->durasiMs($request),
        ];
    }

    private function durasiMs(Request $request): float
    {
        $selesai = (float) $request->attributes->get('log_selesai', microtime(true));
        $mulai = (float) $request->attributes->get('log_mulai', $selesai);

        return round(($selesai - $mulai) * 1000, 2);
    }

    /** menu_code dari nama rute, lalu atribut `modul`, lalu `default_code`. */
    private function menuCode(Request $request): string
    {
        $rute = $request->route();
        $nama = is_object($rute) ? $rute->getName() : null;
        $modul = is_object($rute) ? $rute->getAction('modul') : null;
        $peta = (array) config('history.menu_code', []);

        if (is_string($nama) && isset($peta['rute'][$nama])) {
            return (string) $peta['rute'][$nama];
        }

        if (is_string($modul) && isset($peta['modul'][$modul])) {
            return (string) $peta['modul'][$modul];
        }

        return (string) config('history.default_code', 'default_code');
    }

    /** @return array<mixed> */
    private function dataAman(Request $request): array
    {
        return $this->bersihkan($request->all());
    }

    /**
     * Buang kunci sensitif secara rekursif supaya isi bersarang juga tidak bocor.
     *
     * @param  array<mixed>  $data
     * @return array<mixed>
     */
    private function bersihkan(array $data): array
    {
        foreach ($data as $kunci => $nilai) {
            if (is_string($kunci) && in_array($kunci, self::PARAM_RAHASIA, true)) {
                unset($data[$kunci]);

                continue;
            }

            if (is_array($nilai)) {
                $data[$kunci] = $this->bersihkan($nilai);
            }
        }

        return $data;
    }

    /** Pesan error mengikuti envelope portal: `message`, lalu `error`, lalu `errors`. */
    private function pesanError(?array $isi): ?string
    {
        if ($isi === null) {
            return null;
        }

        if (isset($isi['message']) && is_string($isi['message'])) {
            return $isi['message'];
        }

        if (isset($isi['error'])) {
            return is_string($isi['error']) ? $isi['error'] : self::json($isi['error']);
        }

        if (isset($isi['errors'])) {
            return self::json($isi['errors']);
        }

        return null;
    }

    private static function json(mixed $nilai): ?string
    {
        $json = json_encode($nilai, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);

        return $json === false ? null : $json;
    }
}
