# Olga Belkova — Executive Brand Website

Персональный сайт Ольги Белковой на Next.js (static export), React и TypeScript.

## Локальная разработка

Требуется Node.js 22.13 или новее.

```bash
npm ci
npm run dev
```

Сайт будет доступен по адресу `http://localhost:3000`.

## Проверка

```bash
npm run lint      # ESLint (0 errors)
npm test          # Vitest — целостность content/*
npm run test:e2e  # Playwright smoke-тесты против статической сборки
npm run build     # next build -> статический экспорт в out/
```

После production-build готовая статическая версия находится в директории `out/`.
Её содержимое можно разместить в корне обычного веб-хостинга; запуск Node.js или
`next start` в production не требуется.

## Структура

- `content/` — типизированные данные сайта (направления, проекты, достижения,
  награды, метрики профиля, карта изображений `siteImages`, целевые роли).
- `app/components/` — компоненты секций и WebGL-сцен (цилиндр, глобус).
- `app/lib/` — переиспользуемые хуки (`useMediaQuery`).
- `public/images/` — WebP-версии фотографий; исходники — в `assets/originals/`.
- `assets/source/` — исходные материалы (резюме, тексты); не публикуются.
- `tests/unit/` — Vitest-тесты `content/*`.
- `tests/e2e/` — Playwright smoke-тесты.
- `tests/visual/` — скриншот-регрессия 4 разрешений × 8 состояний
  (`capture-baseline.mjs`, `compare-visual.mjs`), метрики в `docs/BASELINE.md`.

## CI

`.github/workflows/ci.yml` запускает lint, Vitest, production-build, Playwright
smoke-тесты и загружает `out/` как artifact. Деплой не выполняется.

Тексты и профессиональные сведения берутся только из
`Belkova_Website_Text_Package.md` и резюме `assets/source/olga-belkova-cv.pdf`.