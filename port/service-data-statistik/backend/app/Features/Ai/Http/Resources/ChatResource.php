<?php

namespace App\Features\Ai\Http\Resources;

use App\Shared\LogHistory\LogContext;
use Illuminate\Contracts\Support\Responsable;
use Psr\Http\Message\ResponseInterface;
use RuntimeException;
use Symfony\Component\HttpFoundation\StreamedResponse;

/**
 * Aliran NDJSON Data API diteruskan apa adanya ke browser, satu baris per `flush()` (termasuk
 * `ping`). Sambil meneruskan, event `step`/`done`/`error` dibaca untuk LOG_HISTORY: mode, jumlah
 * pesan, status akhir (`done`/`error`/`putus`), dan jumlah langkah. Teks pertanyaan dan jawaban
 * tidak pernah dicatat (J-3). Durasi tercatat di DURASI_MS karena log ditulis setelah aliran selesai.
 */
final class ChatResource implements Responsable
{
    /** @param array{aliran: ResponseInterface, log: array{mode: string, llm: string, pesan: int}} $hasil */
    public function __construct(private readonly array $hasil) {}

    public function toResponse($request): StreamedResponse
    {
        $konteks = app(LogContext::class);
        $konteks->sumber = 'data_api';
        $konteks->ringkasan = [...$this->hasil['log'], 'status' => 'putus', 'langkah' => 0];
        $body = $this->hasil['aliran']->getBody();

        return new StreamedResponse(function () use ($body, $konteks) {
            // Browser yang menutup koneksi tidak menghentikan skrip di tengah jalan: aliran ke Data
            // API ditutup di sini (membatalkan agen) dan LOG_HISTORY tetap mencatat status `putus`.
            ignore_user_abort(true);
            $sisa = '';
            try {
                while (! $body->eof()) {
                    // Body Data API ber-chunked encoding: PHP baru mengembalikan read($n) setelah $n
                    // byte terkumpul, sehingga baris tertahan. Tunggu 1 byte, lalu ambil sisa yang
                    // sudah ada di buffer PHP.
                    $potongan = $body->read(1);
                    $ada = (int) $body->getMetadata('unread_bytes');
                    if ($ada > 0) {
                        $potongan .= $body->read($ada);
                    }
                    if ($potongan === '' && $body->getMetadata('timed_out')) {
                        return;
                    }
                    $sisa .= $potongan;
                    while (($i = strpos($sisa, "\n")) !== false) {
                        if (! $this->teruskan(substr($sisa, 0, $i + 1), $konteks)) {
                            return;
                        }
                        $sisa = substr($sisa, $i + 1);
                    }
                }
                if ($sisa !== '') {
                    $this->teruskan($sisa, $konteks);
                }
            } catch (RuntimeException) {
                // Data API putus di tengah aliran: status tetap `putus`.
            } finally {
                $body->close();
            }
        }, 200, [
            'Content-Type' => 'application/x-ndjson',
            'Cache-Control' => 'no-cache',
            'X-Accel-Buffering' => 'no',
            'X-Request-Id' => $konteks->requestId(),
        ]);
    }

    /** Kirim satu baris ke browser; false bila browser sudah menutup koneksi. */
    private function teruskan(string $baris, LogContext $konteks): bool
    {
        echo $baris;
        flush();

        $event = json_decode($baris);
        $tipe = is_object($event) ? ($event->type ?? null) : null;
        if ($tipe === 'step') {
            $konteks->ringkasan['langkah']++;
        } elseif ($tipe === 'done') {
            $konteks->ringkasan['status'] = 'done';
            if (is_int($event->steps ?? null)) {
                $konteks->ringkasan['langkah'] = $event->steps;
            }
        } elseif ($tipe === 'error') {
            $konteks->ringkasan['status'] = 'error';
        }

        return ! connection_aborted();
    }
}
