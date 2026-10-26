# Olga Belkova — Executive Brand Website

Персональный сайт Ольги Белковой на Next.js, React и TypeScript.

## Локальная разработка

Требуется Node.js 22.13 или новее.

```bash
npm ci
npm run dev
```

Сайт будет доступен по адресу `http://localhost:3000`.

## Проверка

```bash
npm run lint
npm run build
```

После production-build готовая статическая версия находится в директории `out/`.
Её содержимое можно разместить в корне обычного веб-хостинга; запуск Node.js или
`next start` в production не требуется.

Тексты и профессиональные сведения берутся только из
`Belkova_Website_Text_Package.md` и резюме `assets/source/olga-belkova-cv.pdf`.
