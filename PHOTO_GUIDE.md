# Карта фотографий

Сайт полностью работает без изображений: до утверждения фотоматериалов он показывает встроенные редакционные заглушки. Финальные фотографии хранятся в формате WebP в каталоге `public/images/`; необработанные исходники — в `assets/originals/` (в бандл не попадают).

## Текущие файлы

Все изображения подключаются в одном объекте `siteImages` в `content/site.ts`. Alt-текст и кадр утверждены и зафиксированы.

| Блок | Файл (desktop) | Файл (mobile) | Кадр |
| --- | --- | --- | --- |
| Главный экран | `Profile.webp` | `Profile-mobile.webp` | вертикальный портрет |
| AI-симулятор | `ai-simulator.webp` | `ai-simulator-mobile.webp` | 3:4 |
| «Эра фантастики» | `era-of-science-fiction.webp` | `era-of-science-fiction-mobile.webp` | 4:3 |
| «Единство поколений» | `unity-of-generations.webp` | `unity-of-generations-mobile.webp` | 4:3 |
| «Композиторы детям» | `composers-for-children.webp` | `composers-for-children-mobile.webp` | 4:3 |
| Ramona’s Ex | `ramonas-ex.webp` | `ramonas-ex-mobile.webp` | 3:4 |
| Город Москва | `Moscow.webp` | — | панорама |
| Город Токио | `tokyo.webp` | — | панорама |
| Город Белград | `belgrade.webp` | — | панорама |
| Город Подгорица | `podgorica.webp` | — | панорама |
| Город София | `sofia.webp` | — | панорама |
| Город Пафос | `nicosia.webp` | — | улица |

## Как заменить изображение

1. Положите исходник в `assets/originals/` (например `assets/originals/Profile.jpg`).
2. Сгенерируйте WebP-версии в `public/images/` скриптом:

   ```bash
   node scripts/optimize-images.mjs
   ```

3. Обновите пути и alt в `content/site.ts` (для городов — в `app/components/international-section.tsx`, объект `cities`).
4. Проверьте композицию на ширинах 360, 390, 768, 1024 и 1440 пикселей.
5. Прогоните визуальную регрессию (см. `docs/BASELINE.md`) и убедитесь, что новые кадры не ломают остальные состояния.

Alt-текст утверждается после выбора конкретного изображения и должен описывать именно видимый кадр.