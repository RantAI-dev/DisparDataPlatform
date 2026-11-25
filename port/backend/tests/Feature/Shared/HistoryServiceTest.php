<?php

use Illuminate\Http\Client\ConnectionException;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Log;

/* Pengiriman ke History Service pusat (standar "Log History middleware", docs/manual-book/operasi.md). */

const RUTE_POST_SISTEM = '/api/v1/sistem/cache/kosongkan';

beforeEach(function () {
    config([
        'history.url' => 'http://history.test/api/history',
        'history.module_id' => 7,
        'history.menu_code' => [
            'rute' => ['sistem.cache.kosongkan' => 'UJI_CACHE'],
            'modul' => ['sistem' => 'UJI_SISTEM'],
        ],
        'history.default_code' => 'default_code',
    ]);
});

it('tidak mengirim GET ke History Service', function () {
    Http::fake();

    $this->getJson('/api/v1/sistem/job', tokenAkun('admin', 'admin'))->assertOk();

    Http::assertNothingSent();
});

it('mengirim POST sistem dengan seluruh field History Service', function () {
    Http::fake(['history.test/*' => Http::response('{"ok":true}', 201)]);

    $this->postJson(RUTE_POST_SISTEM, ['catatan' => 'halo'], [
        ...tokenAkun('admin', 'admin'),
        'User-Agent' => 'uji-history',
    ])->assertOk();

    Http::assertSent(function ($request) {
        $payload = $request->data();

        return $request->url() === 'http://history.test/api/history'
            && $request->method() === 'POST'
            && $payload['module_id'] === 7
            && $payload['menu_code'] === 'UJI_CACHE'
            && $payload['user_id'] === 0
            && $payload['username'] === 'admin'
            && $payload['method'] === 'POST'
            && $payload['router_endpoint'] === 'api/v1/sistem/cache/kosongkan'
            && $payload['ip_address'] === '127.0.0.1'
            && $payload['user_agent'] === 'uji-history'
            && $payload['data'] === ['catatan' => 'halo']
            && $payload['data_before'] === null
            && $payload['response_code'] === 200
            && $payload['error_message'] === null
            && $payload['response_data'] === ['dihapus' => 0]
            && is_float($payload['execution_time'])
            && $payload['execution_time'] >= 0;
    });
});

it('memakai menu_code modul lalu default_code bila rute tidak dipetakan', function () {
    Http::fake(['history.test/*' => Http::response('', 200)]);
    config(['history.menu_code' => ['rute' => [], 'modul' => ['sistem' => 'UJI_SISTEM']]]);

    $this->postJson(RUTE_POST_SISTEM, [], tokenAkun('admin', 'admin'))->assertOk();
    Http::assertSent(fn ($request) => $request->data()['menu_code'] === 'UJI_SISTEM');

    config(['history.menu_code' => ['rute' => [], 'modul' => []]]);
    $this->postJson(RUTE_POST_SISTEM, [], tokenAkun('admin', 'admin'))->assertOk();
    Http::assertSent(fn ($request) => $request->data()['menu_code'] === 'default_code');
});

it('tidak mengirim apa pun bila BASE_URL_HISTORY_SRV kosong', function () {
    config(['history.url' => '']);
    Http::fake();

    $this->postJson(RUTE_POST_SISTEM, [], tokenAkun('admin', 'admin'))->assertOk();

    Http::assertNothingSent();
});

it('mengisi error_message dan username guest untuk respons gagal', function () {
    Http::fake(['history.test/*' => Http::response('', 200)]);

    $this->postJson(RUTE_POST_SISTEM)->assertUnauthorized();

    Http::assertSent(function ($request) {
        $payload = $request->data();

        return $payload['response_code'] === 401
            && $payload['error_message'] === 'Token tidak ada atau tidak valid.'
            && $payload['username'] === 'guest'
            && $payload['response_data'] === null;
    });
});

it('membuang field sensitif dari data, termasuk yang bersarang', function () {
    Http::fake(['history.test/*' => Http::response('', 200)]);

    $this->postJson(RUTE_POST_SISTEM, [
        'password' => 'rahasia',
        'password_confirmation' => 'rahasia',
        'token' => 't',
        'api_token' => 'a',
        '_token' => 'x',
        'catatan' => 'simpan',
        'nested' => ['password' => 'n', 'aman' => true],
    ], tokenAkun('admin', 'admin'))->assertOk();

    Http::assertSent(fn ($request) => $request->data()['data'] === [
        'catatan' => 'simpan',
        'nested' => ['aman' => true],
    ]);
});

it('respons tetap 2xx dan tercatat warning bila History Service menjawab error', function () {
    Http::fake(['history.test/*' => Http::response('rusak', 500)]);
    Log::spy();

    $this->postJson(RUTE_POST_SISTEM, [], tokenAkun('admin', 'admin'))->assertOk()->assertJson(['success' => true]);

    Log::shouldHaveReceived('warning')
        ->withArgs(fn ($pesan, $konteks = []) => $pesan === 'history_service menolak catatan' && $konteks['status'] === 500)
        ->once();
});

it('respons tetap 2xx dan tercatat warning bila History Service tidak terjangkau', function () {
    Http::fake(['history.test/*' => fn () => throw new ConnectionException('Operation timed out')]);
    Log::spy();

    $this->postJson(RUTE_POST_SISTEM, [], tokenAkun('admin', 'admin'))->assertOk();

    Log::shouldHaveReceived('warning')
        ->withArgs(fn ($pesan, $konteks = []) => $pesan === 'history_service gagal dihubungi' && $konteks['error'] === 'Operation timed out')
        ->once();
});
