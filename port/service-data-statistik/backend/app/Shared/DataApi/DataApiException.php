<?php

namespace App\Shared\DataApi;

use RuntimeException;

/** Error dari Data API (atau kegagalan menghubunginya), dengan kode dan status HTTP yang diteruskan. */
final class DataApiException extends RuntimeException
{
    private const PESAN = [
        'NOT_FOUND' => 'Data tidak ditemukan.',
        'INVALID_PARAM' => 'Parameter tidak valid.',
        'INVALID_FILTER' => 'Filter tidak valid.',
        'TOO_LARGE' => 'Data terlalu besar untuk diekspor.',
        'UPSTREAM_UNAVAILABLE' => 'Sumber data sedang tidak tersedia.',
    ];

    public function __construct(
        public readonly string $kode,
        public readonly int $status,
        ?string $pesan = null,
        public readonly mixed $detail = null,
        public readonly ?string $jalurHulu = null,
        public readonly ?int $statusHulu = null,
        public readonly ?string $sebab = null,
    ) {
        parent::__construct($pesan ?? self::PESAN[$kode] ?? 'Terjadi kesalahan pada sumber data.');
    }

    /** Data API tidak terjangkau (koneksi gagal atau timeout). */
    public static function tidakTersedia(?string $jalurHulu = null, ?string $sebab = null): self
    {
        // Pesan cURL/Guzzle memuat URL lengkap (termasuk query, mis. kata cari pengguna): dibuang.
        $sebab = $sebab === null ? null : trim((string) preg_replace('~\s*(for\s+)?https?://\S+~i', '', $sebab));

        return new self('UPSTREAM_UNAVAILABLE', 503, jalurHulu: $jalurHulu, sebab: $sebab === '' ? null : $sebab);
    }

    /**
     * Konteks log Laravel (dibaca handler saat melaporkan galat): jalur Data API tanpa query,
     * status yang dijawab Data API, dan sebab kegagalan koneksi. Tanpa token maupun parameter.
     *
     * @return array<string, mixed>
     */
    public function context(): array
    {
        $isi = ['kode' => $this->kode, 'status_hulu' => $this->statusHulu, 'jalur_hulu' => $this->jalurHulu];

        return $this->sebab === null ? $isi : [...$isi, 'sebab' => $this->sebab];
    }
}
