<?php

use App\Shared\DataApi\JsonMentah;
use Illuminate\Http\Client\Request as RequestKlien;
use Illuminate\Support\Facades\Http;

/*
| Skenario backend Jakpar AI: GET /api/v1/ai/status (SPEC Jakpar AI §4), cache 60 detik, mode
| dataapi/mandiri.
*/

beforeEach(function () {
    $this->dipanggil = dataApiDariFixture();
});

it('AI-B14 status mode dataapi diteruskan dalam envelope dan di-cache 60 detik', function () {
    $res = $this->getJson('/api/v1/ai/status', tokenAkun())->assertOk();
    expect(JsonMentah::nilaiMentah($res->getContent(), 'data'))->toBe('{"model":"deepseek-v4.1-flash","configured":true,"mode":"dataapi"}')
        ->and($res->json('meta.sumber'))->toBe('data_api');
    Http::assertSent(fn (RequestKlien $req) => ! $req->hasHeader('X-LLM-Key') && ! $req->hasHeader('X-LLM-URL'));

    $this->travel(59)->seconds();
    expect($this->getJson('/api/v1/ai/status', tokenAkun())->json('meta.sumber'))->toBe('cache');
    $this->travel(2)->seconds();
    $this->getJson('/api/v1/ai/status', tokenAkun())->assertOk();

    expect($this->dipanggil->getArrayCopy())->toBe(['/v1/ai/status', '/v1/ai/status']);
});

it('AI-B15 status mode mandiri lengkap mengirim header X-LLM-*', function () {
    config(['ai.mode' => 'mandiri', 'ai.llm_url' => 'https://llm.dinas.test/v1', 'ai.llm_model' => 'model-dinas', 'ai.llm_key' => 'kunci-dinas-uji']);

    $this->getJson('/api/v1/ai/status', tokenAkun())->assertOk();

    Http::assertSent(fn (RequestKlien $req) => $req->hasHeader('X-LLM-URL', 'https://llm.dinas.test/v1')
        && $req->hasHeader('X-LLM-Model', 'model-dinas')
        && $req->hasHeader('X-LLM-Key', 'kunci-dinas-uji'));
});

it('AI-B16 status mode mandiri tanpa kunci: configured=false tanpa memanggil Data API', function () {
    config(['ai.mode' => 'mandiri', 'ai.llm_url' => 'https://llm.dinas.test/v1', 'ai.llm_model' => 'model-dinas', 'ai.llm_key' => '']);

    $res = $this->getJson('/api/v1/ai/status', tokenAkun())->assertOk();

    expect($res->json('data'))->toBe(['model' => 'model-dinas', 'configured' => false, 'mode' => 'mandiri'])
        ->and($res->json('success'))->toBeTrue();
    Http::assertNothingSent();
});

it('AI-B17 status tanpa token 401 dan tidak terkena throttle ai', function () {
    $this->getJson('/api/v1/ai/status')->assertUnauthorized();

    $token = tokenAkun();
    foreach (range(1, 8) as $_) {
        $this->getJson('/api/v1/ai/status', $token)->assertOk();
    }
});
