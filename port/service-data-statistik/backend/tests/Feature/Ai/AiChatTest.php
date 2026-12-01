<?php

use App\Shared\LogHistory\LogHistory;
use Illuminate\Contracts\Http\Kernel;
use Illuminate\Http\Client\ConnectionException;
use Illuminate\Http\Client\Factory;
use Illuminate\Http\Client\Request as RequestKlien;
use Illuminate\Http\Request;
use Illuminate\Log\Events\MessageLogged;
use Illuminate\Support\Facades\Event;
use Illuminate\Support\Facades\Http;

/*
| Skenario backend Jakpar AI: POST /api/v1/ai/chat (SPEC Jakpar AI §4). Data API dipalsukan dengan
| rekaman fixtures/data-api (POST /v1/ai/chat, NDJSON nyata dari dispar.rantai.dev) atau fake HTTP.
*/

const PERTANYAAN = 'Berapa jumlah kunjungan wisman ke Jakarta per tahun?';

function bodyChat(array $tambahan = []): array
{
    return [...['mode' => 'ask', 'messages' => [['role' => 'user', 'content' => PERTANYAAN]], 'session' => 'sesi-uji'], ...$tambahan];
}

/** NDJSON rekaman POST /v1/ai/chat. */
function ndjsonFixture(): string
{
    foreach (glob(dirname(__DIR__, 3).'/../fixtures/data-api/*.json') as $berkas) {
        $r = json_decode(file_get_contents($berkas), true);
        if (($r['metode'] ?? null) === 'POST' && $r['kunci'] === '/v1/ai/chat') {
            return $r['body'];
        }
    }
    throw new RuntimeException('fixture POST /v1/ai/chat tidak ada');
}

function fakeChat(string $ndjson, int $status = 200): void
{
    Http::swap(new Factory);
    Http::fake(['data-api.test/v1/ai/chat' => Http::response($ndjson, $status, ['Content-Type' => 'application/x-ndjson'])]);
}

/**
 * Jalankan satu request dengan urutan php-fpm (public/index.php): kirim isi aliran dulu, baru
 * terminate. Pembantu tes bawaan Laravel memanggil terminate sebelum aliran dibaca, sehingga
 * LOG_HISTORY tertulis sebelum event done/error terlihat.
 *
 * @return array{0: int, 1: string}
 */
function chatSepertiFpm(array $body, array $header): array
{
    app()->forgetScopedInstances(); // proses FPM baru = LogContext baru
    $server = ['CONTENT_TYPE' => 'application/json', 'HTTP_ACCEPT' => 'application/json'];
    foreach ($header as $nama => $nilai) {
        $server['HTTP_'.strtoupper(str_replace('-', '_', $nama))] = $nilai;
    }
    $request = Request::create('/api/v1/ai/chat', 'POST', [], [], [], $server, json_encode($body));
    $kernel = app(Kernel::class);
    $response = $kernel->handle($request);
    ob_start();
    $response->sendContent();
    $isi = (string) ob_get_clean();
    $kernel->terminate($request, $response);

    return [$response->getStatusCode(), $isi];
}

beforeEach(function () {
    $this->dipanggil = dataApiDariFixture();
});

it('AI-B01 aliran NDJSON diteruskan apa adanya, satu baris per tulis, termasuk ping', function () {
    $asal = ndjsonFixture();
    $baris = preg_split('/(?<=\n)/', $asal, -1, PREG_SPLIT_NO_EMPTY);
    array_splice($baris, 2, 0, ["{\"type\":\"ping\"}\n"]);
    fakeChat(implode('', $baris));

    $res = $this->postJson('/api/v1/ai/chat', bodyChat(), tokenAkun())->assertOk();
    expect($res->headers->get('Content-Type'))->toBe('application/x-ndjson')
        ->and($res->headers->get('X-Accel-Buffering'))->toBe('no')
        ->and($res->headers->get('Cache-Control'))->toContain('no-cache');

    // chunk_size 1: callback dipanggil untuk setiap echo, jadi tiap potongan = satu tulis.
    $potongan = [];
    ob_start(function (string $b) use (&$potongan) {
        if ($b !== '') {
            $potongan[] = $b;
        }

        return '';
    }, 1);
    $res->baseResponse->sendContent();
    ob_end_clean();

    expect($potongan)->toBe($baris)
        ->and(implode('', $potongan))->toContain('"type":"chart"');
});

it('AI-B02 body tervalidasi diteruskan ke Data API: isi dipotong 4.000, queries maksimal 4, tanpa header X-LLM di mode dataapi', function () {
    $body = bodyChat(['messages' => [
        ['role' => 'user', 'content' => 'awal'],
        ['role' => 'assistant', 'content' => 'jawab', 'queries' => ['q1', 'q2', 'q3', 'q4', 'q5']],
        ['role' => 'user', 'content' => str_repeat('é', 4100)],
    ]]);

    $this->postJson('/api/v1/ai/chat', $body, tokenAkun())->assertOk()->streamedContent();

    Http::assertSent(function (RequestKlien $req) {
        $isi = $req->data();

        return $req->method() === 'POST'
            && $req->url() === 'http://data-api.test/v1/ai/chat'
            && $req->hasHeader('Authorization', 'Bearer token-uji')
            && ! $req->hasHeader('X-LLM-URL') && ! $req->hasHeader('X-LLM-Model') && ! $req->hasHeader('X-LLM-Key')
            && $isi['mode'] === 'ask' && $isi['session'] === 'sesi-uji'
            && $isi['messages'][1]['queries'] === ['q1', 'q2', 'q3', 'q4']
            && mb_strlen($isi['messages'][2]['content']) === 4000;
    });
    expect($this->dipanggil->getArrayCopy())->toBe(['/v1/ai/chat']);
});

it('AI-B03 mode mandiri mengirim X-LLM-URL, X-LLM-Model, dan X-LLM-Key dari config', function () {
    config(['ai.mode' => 'mandiri', 'ai.llm_url' => 'https://llm.dinas.test/v1', 'ai.llm_model' => 'model-dinas', 'ai.llm_key' => 'kunci-dinas-uji']);

    $this->postJson('/api/v1/ai/chat', bodyChat(), tokenAkun())->assertOk()->streamedContent();

    Http::assertSent(fn (RequestKlien $req) => $req->hasHeader('X-LLM-URL', 'https://llm.dinas.test/v1')
        && $req->hasHeader('X-LLM-Model', 'model-dinas')
        && $req->hasHeader('X-LLM-Key', 'kunci-dinas-uji'));
});

it('AI-B04 mode mandiri dengan konfigurasi tidak lengkap: 503 AI_TIDAK_DIKONFIGURASI tanpa memanggil Data API', function (string $kosong) {
    config(['ai.mode' => 'mandiri', 'ai.llm_url' => 'https://llm.dinas.test/v1', 'ai.llm_model' => 'model-dinas', 'ai.llm_key' => 'kunci-dinas-uji', "ai.$kosong" => '']);

    $this->postJson('/api/v1/ai/chat', bodyChat(), tokenAkun())
        ->assertStatus(503)
        ->assertJson(['success' => false, 'errors' => ['code' => 'AI_TIDAK_DIKONFIGURASI']]);
    Http::assertNothingSent();
})->with(['llm_url', 'llm_model', 'llm_key']);

it('AI-B18 AI_MODE dinormalkan; nilai tak dikenal = belum dikonfigurasi, tidak jatuh ke mode dataapi', function () {
    config(['ai.mode' => ' Mandiri ', 'ai.llm_url' => 'https://llm.dinas.test/v1', 'ai.llm_model' => 'model-dinas', 'ai.llm_key' => 'kunci-dinas-uji']);
    $this->postJson('/api/v1/ai/chat', bodyChat(), tokenAkun())->assertOk()->streamedContent();
    Http::assertSent(fn (RequestKlien $req) => $req->hasHeader('X-LLM-Key', 'kunci-dinas-uji'));

    config(['ai.mode' => 'mandri']);
    $this->postJson('/api/v1/ai/chat', bodyChat(), tokenAkun())
        ->assertStatus(503)
        ->assertJson(['success' => false, 'errors' => ['code' => 'AI_TIDAK_DIKONFIGURASI']]);
    Http::assertSentCount(1);
});

it('AI-B05 body tidak valid ditolak 422 INVALID_PARAM tanpa memanggil Data API', function (array $body) {
    $this->postJson('/api/v1/ai/chat', $body, tokenAkun())
        ->assertStatus(422)
        ->assertJson(['success' => false, 'errors' => ['code' => 'INVALID_PARAM']]);
    Http::assertNothingSent();
})->with([
    'mode lain' => [bodyChat(['mode' => 'sql'])],
    'tanpa pesan' => [bodyChat(['messages' => []])],
    'pesan terakhir assistant' => [bodyChat(['messages' => [['role' => 'user', 'content' => 'a'], ['role' => 'assistant', 'content' => 'b']]])],
    'pesan terakhir kosong' => [bodyChat(['messages' => [['role' => 'user', 'content' => '   ']]])],
    'peran lain' => [bodyChat(['messages' => [['role' => 'system', 'content' => 'a'], ['role' => 'user', 'content' => 'b']]])],
    'session tidak aman' => [bodyChat(['session' => "a\r\nX-Sisip: 1"])],
]);

it('AI-B06 body di atas 64 KB ditolak 413 TOO_LARGE', function () {
    $body = bodyChat(['messages' => [['role' => 'assistant', 'content' => str_repeat('a', 66 * 1024)], ['role' => 'user', 'content' => 'b']]]);

    $this->postJson('/api/v1/ai/chat', $body, tokenAkun())
        ->assertStatus(413)
        ->assertJson(['success' => false, 'errors' => ['code' => 'TOO_LARGE']]);
    Http::assertNothingSent();
});

it('AI-B07 galat Data API sebelum aliran diteruskan dengan status, kode, dan pesannya', function (int $status, string $kode) {
    Http::swap(new Factory);
    Http::fake(['data-api.test/*' => Http::response(
        ['error' => ['code' => $kode, 'message' => "pesan $kode", 'detail' => null]], $status,
    )]);

    $this->postJson('/api/v1/ai/chat', bodyChat(), tokenAkun())
        ->assertStatus($status)
        ->assertJson(['success' => false, 'message' => "pesan $kode", 'errors' => ['code' => $kode]]);
})->with([
    [400, 'INVALID_PARAM'],
    [400, 'LLM_URL_DITOLAK'],
    [403, 'AI_MANDIRI_DITOLAK'],
    [429, 'AI_SIBUK'],
    [429, 'KUOTA_AI_HABIS'],
    [503, 'AI_TIDAK_DIKONFIGURASI'],
]);

it('AI-B08 Data API tidak terjangkau: 503 UPSTREAM_UNAVAILABLE', function () {
    Http::swap(new Factory);
    Http::fake(fn () => throw new ConnectionException('mati'));

    $this->postJson('/api/v1/ai/chat', bodyChat(), tokenAkun())
        ->assertStatus(503)
        ->assertJson(['success' => false, 'errors' => ['code' => 'UPSTREAM_UNAVAILABLE']]);
});

it('AI-B09 tanpa token 401', function () {
    $this->postJson('/api/v1/ai/chat', bodyChat())
        ->assertUnauthorized()
        ->assertJson(['success' => false, 'errors' => ['code' => 'UNAUTHORIZED']]);
    Http::assertNothingSent();
});

it('AI-B10 throttle ai: pertanyaan ke-7 dalam semenit 429 per IP, IP lain tidak terpengaruh', function () {
    config(['ai.batas_per_menit' => 6, 'ai.batas_per_hari' => 60]);  // bawaan J-2, lepas dari .env lokal
    $token = tokenAkun();
    foreach (range(1, 6) as $_) {
        $this->postJson('/api/v1/ai/chat', bodyChat(), $token)->assertOk();
    }

    $this->postJson('/api/v1/ai/chat', bodyChat(), $token)
        ->assertStatus(429)
        ->assertJson(['success' => false, 'errors' => ['code' => 'TOO_MANY_REQUESTS']]);
    $this->withServerVariables(['REMOTE_ADDR' => '198.51.100.7'])
        ->postJson('/api/v1/ai/chat', bodyChat(), $token)->assertOk();

    $this->travel(61)->seconds();
    $this->withServerVariables(['REMOTE_ADDR' => '127.0.0.1'])
        ->postJson('/api/v1/ai/chat', bodyChat(), $token)->assertOk();
});

it('AI-B11 throttle ai: pertanyaan ke-61 dalam sehari 429 walau batas per menit belum habis', function () {
    config(['ai.batas_per_menit' => 6, 'ai.batas_per_hari' => 60]);  // bawaan J-2, lepas dari .env lokal
    $token = tokenAkun();
    foreach (range(1, 60) as $_) {
        $this->postJson('/api/v1/ai/chat', bodyChat(), $token)->assertOk();
        $this->travel(11)->seconds(); // ≤ 6 per menit
    }

    $this->postJson('/api/v1/ai/chat', bodyChat(), $token)->assertStatus(429);

    $this->travel(1)->days();
    $this->postJson('/api/v1/ai/chat', bodyChat(), $token)->assertOk();
});

it('AI-B12 LOG_HISTORY mencatat mode, jumlah pesan, status akhir, dan langkah, tanpa teks', function (string $ndjson, string $status, int $langkah) {
    fakeChat($ndjson);
    $body = bodyChat(['messages' => [
        ['role' => 'user', 'content' => 'pertanyaan pertama'],
        ['role' => 'assistant', 'content' => 'jawaban pertama'],
        ['role' => 'user', 'content' => PERTANYAAN],
    ]]);

    [$kode, $isi] = chatSepertiFpm($body, tokenAkun());

    expect($kode)->toBe(200)->and($isi)->toBe($ndjson);
    $log = LogHistory::sole();
    expect($log->modul)->toBe('ai')
        ->and($log->aksi)->toBe('ai.chat')
        ->and($log->metode)->toBe('POST')
        ->and($log->sumber)->toBe('data_api')
        ->and((int) $log->status_http)->toBe(200)
        ->and(json_decode($log->param_ringkas, true))->toBe(['mode' => 'ask', 'llm' => 'dataapi', 'pesan' => 3, 'status' => $status, 'langkah' => $langkah]);
    $semua = json_encode($log->getAttributes());
    expect($semua)->not->toContain('pertanyaan pertama')->not->toContain('jawaban')->not->toContain('wisman');
})->with([
    'done' => [fn () => ndjsonFixture(), 'done', 13],
    'error' => ["{\"type\":\"step\",\"id\":\"s1\",\"tool\":\"run_sql\",\"label\":\"q\"}\n{\"type\":\"error\",\"message\":\"LLM gagal\"}\n", 'error', 1],
    'putus' => ["{\"type\":\"status\",\"text\":\"a\"}\n{\"type\":\"step\",\"id\":\"s1\",\"tool\":\"run_sql\",\"label\":\"q\"}\n", 'putus', 1],
]);

it('AI-B13 kunci LLM mode mandiri tidak muncul di log Laravel, LOG_HISTORY, maupun respons', function () {
    $kunci = 'kunci-dinas-rahasia-123';
    config(['ai.mode' => 'mandiri', 'ai.llm_url' => 'https://llm.dinas.test/v1', 'ai.llm_model' => 'model-dinas', 'ai.llm_key' => $kunci]);
    $catatan = [];
    Event::listen(MessageLogged::class, function (MessageLogged $e) use (&$catatan) {
        $catatan[] = $e->message.json_encode($e->context);
    });
    $token = tokenAkun();

    // sukses, galat Data API sebelum aliran, dan Data API tidak terjangkau
    fakeChat(ndjsonFixture());
    $respons = [chatSepertiFpm(bodyChat(), $token)[1]];
    fakeChat('{"error":{"code":"LLM_URL_DITOLAK","message":"URL LLM ditolak.","detail":null}}', 400);
    $respons[] = chatSepertiFpm(bodyChat(), $token)[1];
    Http::swap(new Factory);
    Http::fake(fn () => throw new ConnectionException('mati'));
    $respons[] = chatSepertiFpm(bodyChat(), $token)[1];

    expect(LogHistory::count())->toBe(3)
        ->and(json_encode(LogHistory::all()->map->getAttributes()))->not->toContain($kunci)
        ->and(implode("\n", $catatan))->not->toContain($kunci)
        ->and(implode("\n", $respons))->not->toContain($kunci);
});
