<?php

// Pengiriman log ke History Service pusat Disparekraf (standar "Log History middleware").
// Kosong = fitur nonaktif. Nilai `module_id` dan daftar `menu_code` menunggu Dinas; lihat
// docs/manual-book/operasi.md.
return [
    'url' => env('BASE_URL_HISTORY_SRV', ''),
    'module_id' => (int) env('HISTORY_MODULE_ID', 0),
    'timeout' => 5,

    // menu_code dicari per nama rute lebih dulu, lalu per atribut `modul` rute. Nilai sementara
    // sampai Dinas mengirim daftar resmi.
    'menu_code' => [
        'rute' => [
            'sistem.job.sinkron' => 'SISTEM_JOB_SINKRON',
            'sistem.cache.kosongkan' => 'SISTEM_CACHE_KOSONGKAN',
        ],
        'modul' => [
            'sistem' => 'SISTEM',
        ],
    ],

    'default_code' => 'default_code',
];
