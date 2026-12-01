<?php

namespace App\Features\Ai;

use App\Features\Ai\Contracts\AiSource;
use App\Features\Ai\Sources\DataApiAiSource;
use Illuminate\Support\ServiceProvider;

final class AiServiceProvider extends ServiceProvider
{
    public function register(): void
    {
        $this->app->bind(AiSource::class, DataApiAiSource::class);
    }

    public function boot(): void
    {
        $this->loadRoutesFrom(__DIR__.'/routes.php');
    }
}
