# Визуальные эталоны

`tests/visual/baseline/` хранит 64 исторических эталона. При согласованном редизайне сравнивайте целевые и соседние состояния. Для технических изменений совпадение проверяйте в одной среде с той же версией браузера. Различия растеризации между версиями браузера, ОС и графическими режимами возможны.

## Захват и сравнение

Соберите сайт (`npm run build`) и оставьте запущенным `npm start` в отдельном терминале. Захват использует статическую сборку на `http://127.0.0.1:4173/`. Для другого стенда передайте `BASE_URL`. Скрипт открывает страницу с `prefers-reduced-motion: reduce` и проверяет состояние обеих сцен.

- `webgl` запускает системный Chrome и ждёт `data-render-state="ready"`.
- `fallback` отключает WebGL и WebGL2 и ждёт `data-render-state="fallback"`. По умолчанию запускается Chromium, установленный `npx playwright install chromium`. Для системного Chrome передайте `CHROME_CHANNEL=chrome`. Для бинарника headless shell можно задать `HS`.

```bash
node tests/visual/capture-baseline.mjs
node tests/visual/compare-visual.mjs webgl
MODE=fallback CHROME_CHANNEL=chrome node tests/visual/capture-baseline.mjs
node tests/visual/compare-visual.mjs fallback
```

```powershell
node tests/visual/capture-baseline.mjs
node tests/visual/compare-visual.mjs webgl
$env:MODE = 'fallback'
$env:CHROME_CHANNEL = 'chrome'
node tests/visual/capture-baseline.mjs
node tests/visual/compare-visual.mjs fallback
Remove-Item Env:MODE, Env:CHROME_CHANNEL
```

Захват по умолчанию пишет в `tests/visual/current/`. Сравнение сохраняет отчёт и диффы в `tests/visual/report/` и завершается с ошибкой при отсутствующем кадре, несовпадении размеров или доле отличий выше 0,1%. Для обновления эталона после проверки используйте `CAPTURE_DIR=baseline` с нужным `MODE` и проверьте изменения через Git.

`node tests/visual/css-coverage.mjs` отдельно собирает локальный отчёт о совпадениях селекторов в проверенных состояниях. Селектор, который не встретился при таком прогоне, может использоваться в другом размере окна, режиме ввода или состоянии интерфейса.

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
| 08-city-tokyo | Глобус с выбранным Токио в `webgl`. В `fallback` для совместимости с историей город не выбран. |

## Разрешения (4)

| Разрешение | Назначение |
|------------|------------|
| 360×800 | Мобильный |
| 768×1024 | Планшет/большой мобильный |
| 1024×768 | Компактный десктоп |
| 1440×900 | Десктоп |

Итого 32 скриншота на режим, 64 всего.

## Исторические метрики первого захвата (WebGL, 1440×900)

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

## Дополнительная проверка взаимодействий

В режиме `fallback` карточку Токио можно открыть из списка городов. Это отдельно проверяется Playwright. Для правок прокрутки, фокуса и движений проверьте обычный режим анимаций. В нём на широком экране включается горизонтальная последовательность секций.
