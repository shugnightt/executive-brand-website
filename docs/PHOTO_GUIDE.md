# Карта фотографий

Сайт использует 18 файлов WebP в `public/images/`. Исходные фотографии лежат в `assets/originals/`. У портрета и проектов предусмотрены заглушки для отсутствующей записи в карте медиа.

## Текущие файлы

Портрет и изображения проектов заданы в `siteImages` в `content/site.ts`. Фотографии городов, их alt и позиция кадрирования находятся в `cities` в `content/international.ts`. Позиционирование и видимая обрезка зависят от разметки и CSS. Для Пафоса текущая запись указывает на `nicosia.webp` с подписью «Городская улица на Кипре».

| Блок | Файл (desktop) | Файл (mobile) | Сюжет |
| --- | --- | --- | --- |
| Главный экран | `Profile.webp` | `Profile-mobile.webp` | вертикальный портрет |
| AI-симулятор | `ai-simulator.webp` | `ai-simulator-mobile.webp` | команда проекта |
| «Эра Фантастики» | `era-of-science-fiction.webp` | `era-of-science-fiction-mobile.webp` | участники проекта |
| «Единство поколений» | `unity-of-generations.webp` | `unity-of-generations-mobile.webp` | открытое мероприятие |
| «Композиторы детям» | `composers-for-children.webp` | `composers-for-children-mobile.webp` | концертная программа |
| Ramona’s Ex | `ramonas-ex.webp` | `ramonas-ex-mobile.webp` | показ проекта |
| Город Москва | `Moscow.webp` | — | панорама |
| Город Токио | `tokyo.webp` | — | панорама |
| Город Белград | `belgrade.webp` | — | панорама |
| Город Подгорица | `podgorica.webp` | — | панорама |
| Город София | `sofia.webp` | — | панорама |
| Город Пафос | `nicosia.webp` | — | улица |

## Как заменить изображение

1. Положите исходник в `assets/originals/`. Сверьте его имя и регистр с планом размеров `PLAN` в `scripts/optimize-images.mjs`.
2. Запустите генерацию из корня проекта. Скрипту нужны `ffmpeg` с кодировщиком `libwebp` и `ffprobe` в `PATH`. Он обрабатывает поддерживаемые исходники каталога и записывает WebP в `public/images/`.

   ```bash
   node scripts/optimize-images.mjs
   ```

3. Сверьте изменившиеся файлы и обновите нужные пути и alt в `content/site.ts` или `content/international.ts`. При замене портрета проверьте адрес и размер изображения в Open Graph в `app/layout.tsx`.
4. Проверьте кадрирование и читаемость на ширинах 360, 390, 768, 1024 и 1440 пикселей.
5. Сравните результат с эталонами и проверьте остальные состояния. [Визуальная проверка](BASELINE.md)

Alt-текст утверждается после выбора конкретного изображения и должен описывать именно видимый кадр.
