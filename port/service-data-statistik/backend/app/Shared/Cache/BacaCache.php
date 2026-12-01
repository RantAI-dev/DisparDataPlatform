<?php

namespace App\Shared\Cache;

use App\Shared\DataApi\DataApiResponse;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;

/**
 * Baca endpoint kelas P (berparameter) lewat cache Laravel (SPEC §4.6): store `database` di Oracle,
 * TTL `portal.cache_menit` (atau `$detik` bila diisi). Yang disimpan body Data API mentah; error dan
 * jawaban berperingatan (Q21) tidak pernah di-cache, dan Data API gagal → DataApiException diteruskan (503).
 */
class BacaCache
{
    private const AWALAN = 'dataapi:';

    /**
     * @param  callable(): DataApiResponse  $ambil
     * @param  int|null  $detik  TTL khusus; bawaan portal.cache_menit
     * @return array{respons: DataApiResponse, sumber: 'cache'|'data_api', stale: false}
     */
    public function baca(string $kunci, callable $ambil, ?int $detik = null): array
    {
        // Kunci di-hash: kolom KEY tabel cache 255 byte, sedangkan q/f bebas panjangnya.
        $kunciCache = self::AWALAN.hash('sha256', $kunci);
        $ada = Cache::get($kunciCache);
        if (is_string($ada)) {
            return ['respons' => DataApiResponse::dariBody($ada), 'sumber' => 'cache', 'stale' => false];
        }

        $respons = $ambil();
        if ($respons->adaPeringatan()) {
            return ['respons' => $respons, 'sumber' => 'data_api', 'stale' => false];
        }
        Cache::put($kunciCache, $respons->body(), $detik !== null ? now()->addSeconds($detik) : now()->addMinutes((int) config('portal.cache_menit')));

        return ['respons' => $respons, 'sumber' => 'data_api', 'stale' => false];
    }

    /** Hapus semua entri cache Data API (POST sistem/cache/kosongkan). SNAPSHOT tidak disentuh. */
    public function kosongkan(): int
    {
        return DB::table(config('cache.stores.database.table'))
            ->where('key', 'like', Cache::getStore()->getPrefix().self::AWALAN.'%')
            ->delete();
    }
}
