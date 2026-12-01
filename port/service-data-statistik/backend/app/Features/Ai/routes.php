<?php

use App\Features\Ai\Http\Controllers\AiController;
use Illuminate\Support\Facades\Route;

// Jakpar AI (SPEC Jakpar AI §4). chat dialirkan tanpa cache/snapshot dan dibatasi throttle `ai`
// per IP (RouteServiceProvider); status di-cache 60 detik.
Route::portal(function () {
    Route::apiPost('ai/chat', [AiController::class, 'chat'], modul: 'ai', kelas: 'P')
        ->middleware('throttle:ai')
        ->name('ai.chat');
    Route::apiGet('ai/status', [AiController::class, 'status'], modul: 'ai', kelas: 'P')->name('ai.status');
});
