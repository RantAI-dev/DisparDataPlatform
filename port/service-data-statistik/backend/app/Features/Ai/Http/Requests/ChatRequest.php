<?php

namespace App\Features\Ai\Http\Requests;

use Illuminate\Foundation\Http\FormRequest;
use Illuminate\Http\Exceptions\PostTooLargeException;
use Illuminate\Validation\Validator;

/**
 * Body chat, divalidasi ulang dengan batas yang sama dengan Data API (SPEC Jakpar AI §3.2):
 * isi pesan dipotong 4.000 karakter, `queries` paling banyak 4, pesan terakhir pertanyaan user.
 */
final class ChatRequest extends FormRequest
{
    private const MAKS_BODY = 64 * 1024;

    private const MAKS_ISI = 4000;

    private const MAKS_QUERIES = 4;

    public function authorize(): bool
    {
        return true;
    }

    protected function prepareForValidation(): void
    {
        if (strlen($this->getContent()) > self::MAKS_BODY) {
            throw new PostTooLargeException('Body chat melebihi 64 KB.');
        }
    }

    public function rules(): array
    {
        return [
            // Mode jawaban: `ask` (Tanya) atau `bi` (analisis BI).
            'mode' => ['required', 'in:ask,bi'],
            // Riwayat percakapan, urut dari yang terlama; pesan terakhir harus pertanyaan user.
            'messages' => ['required', 'array', 'min:1'],
            // Peran pengirim: `user` atau `assistant`.
            'messages.*.role' => ['required', 'in:user,assistant'],
            // Isi pesan; dipotong 4.000 karakter. Boleh kosong untuk jawaban assistant (string kosong
            // menjadi null lewat ConvertEmptyStringsToNull).
            'messages.*.content' => ['present', 'nullable', 'string'],
            'messages.*.queries' => ['nullable', 'array'],
            // SQL yang dijalankan untuk jawaban assistant sebelumnya; hanya 4 pertama yang dipakai.
            'messages.*.queries.*' => ['string'],
            // ID percakapan dari browser: huruf, angka, `_`, atau `-`, paling panjang 64.
            'session' => ['nullable', 'string', 'regex:/^[\w-]{1,64}$/'],
        ];
    }

    public function withValidator(Validator $validator): void
    {
        $validator->after(function (Validator $v) {
            $pesan = $this->input('messages');
            $terakhir = is_array($pesan) ? end($pesan) : null;
            if (! is_array($terakhir) || ($terakhir['role'] ?? null) !== 'user' || trim((string) ($terakhir['content'] ?? '')) === '') {
                $v->errors()->add('messages', 'Pesan terakhir harus pertanyaan user.');
            }
        });
    }

    /** @return array{mode: string, messages: list<array<string, mixed>>, session?: string} */
    public function untukDataApi(): array
    {
        $data = $this->validated();
        $body = [
            'mode' => $data['mode'],
            'messages' => array_map(fn (array $m) => array_filter([
                'role' => $m['role'],
                'content' => mb_substr($m['content'] ?? '', 0, self::MAKS_ISI),
                'queries' => isset($m['queries']) ? array_slice(array_values($m['queries']), 0, self::MAKS_QUERIES) : null,
            ], fn ($v) => $v !== null), array_values($data['messages'])),
        ];
        if (isset($data['session'])) {
            $body['session'] = $data['session'];
        }

        return $body;
    }
}
