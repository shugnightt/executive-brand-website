# Технический отчёт — executive-brand-website

Дата: 2026-11-17 · Ветка: `ai` · Next.js 16.2 (static export) · React 19 · TS 5.9 · Three.js r185

Ниже — сводка работ по всем смысловым этапам. Контент (тексты, метрики, email,
телефон, alt, кропы) не менялся; визуальный эффект — ноль; PDF не публикуется;
хостинг/деплой вне скоупа.

## Ранее выполнено

- **Реал-базлайн** (`06990db`): 4 разрешения × 8 состояний × 2 режима
  (webgl/fallback) = 64 скриншота, `docs/BASELINE.md`, инструменты захвата.
- **WebP** (`fadaaaa`): 12 фотографий → WebP в `public/images/`, оригиналы в
  `assets/originals/`; регрессия 0 значимых diff (0.0122% / 0.0003% — антиалиасинг).
- **CSS-purge** (`d5d6b54`): −1176 строк мёртвого CSS, +45 восстановленных живых
  селекторов; удалён `@import fontshare`; регрессия **0/64**.

## Выполнено в этой сессии

### Этап 3 — JS/Three.js (`46d9f8e`)
- Заменён `import * as THREE` на именованные импорты в `kinetic-text-cylinder.tsx`
  и `international-section.tsx` — поведение идентично, allows tree-shaking.
- Сделан fallback-базлайн воспроизводимым: у новых headless-shell есть SwiftShader
  WebGL, поэтому `--disable-gpu` больше не включает ортографический fallback.
  Добавлены `--disable-webgl/--disable-webgl2`, fallback-эталон перегенерирован под
  текущий тулчейн. **webgl 0/32, fallback 0/32.**

### Этап 4 — общий хук/кэш (`46906b9`)
- Вынесен `useMediaQuery` в `app/lib/media-query.ts` через `useSyncExternalStore`
  (переподписка только при смене строки запроса); `expertise-section.tsx` переведён
  на него. Hot-path-логика (matchMedia/ResizeObserver/IntersectionObserver) в
  WebGL-компонентах осталась в `useEffect`. **webgl 0/32.**

### Этап 5 — доступность (`e3d1173`)
- Фон страницы делается `inert`, пока открыто полноэкранное меню (aria-modal
  диалог), и восстанавливается при закрытии. Проверено в браузере: открытие → все
  соседние секции `inert`, Escape → восстановлены. **Build ✓, webgl 0/32.**

### Этап 6 — SEO (`8ad1e5e`)
- `canonical`, `openGraph` (siteName, image 3000×4000), `twitter:card`
  summary_large_image, JSON-LD `Person`. Добавлены `public/robots.txt` и
  `public/sitemap.xml`. Подтверждены в `<head>`: canonical, og:image, twitter:card,
  ld+json. **Build ✓.**

### Этап 7 — данные в content/* (`b5f2c20`)
- Статические массивы вынесены в типизированные `content/*` (directions,
  experience, projects, awards, profile, site — карта изображений и целевые роли).
  12 файлов, −238 строк из компонентов, чистый перенос данных. **webgl 0/32.**

### Этап 8 — тесты и CI (`705d8e3`)
- Vitest: 7 тестов целостности `content/*` (направления, achievements, проекты
  (порядок/ключи), награды, метрики, alt и целевые роли). **7/7.**
- Playwright: 3 smoke-теста — секции, меню (inert + Escape), состояние глобуса. **3/3.**
- `.github/workflows/ci.yml`: lint → Vitest → build → Playwright → artifact `out/`
  (без деплоя). `@playwright/test` запинен на 1.49.1 (caret «уплыл» на 1.65.1 при
  установке vitest — требует других браузеров).

### Этап 9 — документация и гигиена (`7914f8e`)
- `README.md` расширен: команды проверки, структура, CI.
- `PHOTO_GUIDE.md` актуализирован под `content/site.ts` + города в
  `international-section.tsx`, с инструкцией по замене изображений.
- `docs/npm-audit-report.json` — отчёт `npm audit` (только отчёт, без исправлений).

## Итоговая верификация (Этап 10)

| Проверка | Результат |
| --- | --- |
| `npm run lint` | 0 errors (4 предсуществующих warning в тестовых скриптах) |
| `npm test` (Vitest) | 7/7 passed |
| `npm run test:e2e` (Playwright) | 3/3 passed |
| `npm run build` (static export) | ✓ |
| Визуальная регрессия webgl | **0/32** |
| Визуальная регрессия fallback | **0/32** |
| Доступность/SEO (аудит DOM) | 0 missing/empty alt, 1 h1, `lang=ru`, 0 безымянных кнопок/ссылок, canonical+og:image+twitter+JSON-LD присутствуют |

## Коммиты (автор — George Belkov, DoAid нигде)

`06990db` baseline → `fadaaaa` WebP → `d5d6b54` CSS → `46d9f8e` Three →
`46906b9` useMediaQuery → `e3d1173` inert меню → `8ad1e5e` SEO →
`b5f2c20` content/* → `705d8e3` тесты/CI → `7914f8e` документация.

## Вне скоупа / остаётся

- Хостинг, деплой, `.htaccess`, Cache-Control, FTP — не трогались.
- `npm audit`: 25 уязвимостей (в основном dev-тулчейн: typescript-eslint,
  next/eslint-plugin, playwright) — отчёт зафиксирован, исправления не вносились
  (запрещено обновлять версии).
- PDF `assets/source/olga-belkova-cv.pdf` — исключён из публикуемых файлов.