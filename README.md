# Ольга Белкова · Executive Brand Website

Одностраничный сайт личного бренда на Next.js App Router, React, TypeScript и Three.js. Публичный адрес указан в метаданных сайта. [olgabelkova.ru](https://olgabelkova.ru/)

## Локальная разработка

Нужны Node.js 22.13 или новее и npm.

```bash
npm ci
npm run dev
```

Режим разработки доступен на [localhost:3000](http://localhost:3000/). Для проверки готового экспорта используйте `npm run build`, затем `npm start`. Предпросмотр открывается на [127.0.0.1:4173](http://127.0.0.1:4173/).

## Проверки

```bash
npm run lint
npm test
npm run build
npx playwright install chromium
npm run test:e2e
```

ESLint проверяет код, Vitest проверяет данные секций, Playwright открывает статическую сборку в Chromium с WebGL и принудительно без WebGL. Playwright сам запускает предпросмотр. Сравнение скриншотов описано в [docs/BASELINE.md](docs/BASELINE.md).

## Структура проекта

| Каталог | Назначение |
| --- | --- |
| `app/` | Маршрут `/`, метаданные, глобальные стили, секции и интерактивные сцены. См. [app/AGENTS.md](app/AGENTS.md). |
| `content/` | Структурированные данные секций. Утверждённый текст также хранится в компонентах. См. [content/AGENTS.md](content/AGENTS.md). |
| `assets/` | Редакционный пакет, исходники фотографий и карты; CV может храниться только локально. См. [assets/AGENTS.md](assets/AGENTS.md). |
| `public/` | Файлы, которые выдаются из корня сайта. Сюда входят WebP, текстура глобуса, favicon, robots.txt и sitemap.xml. |
| `scripts/` | Локальный предпросмотр, подготовка медиа и инструменты доставки статической сборки. Замена медиа описана в [docs/PHOTO_GUIDE.md](docs/PHOTO_GUIDE.md). |
| `tests/` | Vitest, Playwright, визуальные сценарии и эталоны. См. [tests/AGENTS.md](tests/AGENTS.md). |
| `docs/` | Технический отчёт, визуальная методика и карта фотографий. См. [аудит проекта](docs/TECHNICAL_REPORT.md). |

Для редизайна сверяйте содержимое с текущим сайтом и его реализацией. [Редакционный пакет](assets/source/Belkova_Website_Text_Package.md) и локальный CV, если он доступен, дают справочный контекст. CV хранится только локально и не должен попадать в Git. Согласуйте новую подачу и обновляйте инструкции из [AGENTS.md](AGENTS.md) вместе с затронутым кодом.

## Сборка и публикация

`npm run build` создаёт готовый статический сайт в `out/`. [CI/CD](.github/workflows/ci.yml) запускается при push в `develop`, выполняет проверки и сохраняет сборку и отчёт Playwright как артефакты. Автоматический выпуск выключен по умолчанию: его включают только после настройки и проверки хостинга и секретов. Устройство выпуска, настройки GitHub и восстановление описаны в [docs/CD_SETUP.md](docs/CD_SETUP.md).
