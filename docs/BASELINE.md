# BASELINE

Эталонные скриншоты и метрики страницы, снятые с действующего кода до начала технических
улучшений. Любое изменение визуального результата после этого момента трактуется как
регрессия и должно быть обосновано.

## Как снималось

- Стенд: `npm run build && npx serve out` (собранный статичный вывод)
- URL: `http://localhost:4173/`
- Инструмент: Playwright 1.49.1, `@playwright/test`
- Режимы:
  - `webgl` — системный Chrome (headless), WebGL доступен, `data-render-state = ready`
  - `fallback` — headless с `--disable-gpu`, WebGL недоступен, `data-render-state = fallback`
- Все страницы открыты с `prefers-reduced-motion: reduce` для детерминизма анимаций.

Запуск (из корня репозитория):

```bash
# webgl (системный Chrome)
node tests/visual/capture-baseline.mjs

# fallback (нужен путь к headless-shell без GPU, иначе Playwright сам откроет браузер)
set HS=C:\\path\\to\\headless_shell.exe
set MODE=fallback
node tests/visual/capture-baseline.mjs
```

## Состояния (8 штук)

| Код | Что снимается |
|-----|---------------|
| 01-start | Hero, скролл 0 |
| 02-directions | Секция directions (середина journey) |
| 03-projects | Секция projects |
| 04-expertise | Секция expertise |
| 05-recognition | Секция recognition |
| 06-globe | Секция international, глобус |
| 07-menu-open | Открытое меню |
| 08-city-tokyo | Глобус с выбранным городом Tokyo |

## Разрешения (4)

| Разрешение | Назначение |
|------------|------------|
| 360×800 | Мобильный |
| 768×1024 | Планшет/большой мобильный |
| 1024×768 | Компактный десктоп |
| 1440×900 | Десктоп |

Итого 32 скриншота на режим, 64 всего.

## Метрики (webgl, 1440×900, до изменений)

Сняты при повторной загрузке страницы после прогрева (в файле `tests/visual/baseline/webgl/summary.json` полные данные).

| Метрика | Значение |
|---------|----------|
| bodyTextLength | 6 953 |
| elements | 560 |
| canvases | 2 |
| renderStates | ready, ready |
| resourceCount | 19 |
| totalTransferSize | 16 191 465 байт (~15.4 МБ) |
| CSS (transfer) | 99 689 байт |
| JS (сумма чанков, transfer) | ~1 233 570 байт (~1.18 МБ) |
| Profile.jpg | 4 059 249 байт |
| Сумма фото (transfer) | ~14 594 000 байт (~13.9 МБ) |

**Ключевые наблюдения:**

- Изображения — основной вес страницы: ~13.9 МБ из 16.2 МБ (86 %).
- `Profile.jpg` (4 МБ) загружается сразу, без lazy и без srcset.
- `era-of-science-fiction.png` (~2.4 МБ), `unity-of-generations.png` (~2.9 МБ),
  `composers-for-children.png` (~2.2 МБ), `ramonas-ex.png` (~2 МБ) — PNG радиокарт/постеров.
- 2 canvas (цилиндр и глобус) стартуют сразу после загрузки.
- CSS — один монолитный файл ~100 КБ (transfer).

## Сравнение после изменений

После каждого этапа (или серии этапов) снимать заново оба режима и сравнивать попиксельно
(например, `pixelmatch`). Допустимым считается отличие только в зонах, где изменение
запланировано и подтверждено скриншотом. Всё остальное — регрессия.

## Известное ограничение

- В режиме `fallback` маркеры городов (кнопки на глобусе) не отрисовываются — это
  штатное поведение сайта без WebGL, поэтому состояние 08 в fallback снято в исходном
  виде (без выбранного города).
