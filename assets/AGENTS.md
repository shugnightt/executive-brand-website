# Исходные материалы

- `source/` хранит редакционный пакет для справки; CV может находиться там только локально и не должен попадать в Git. Текущий контент сайта описан в [content/AGENTS.md](../content/AGENTS.md).
- `originals/` хранит исходные фотографии; 12 используемых сайтом JPEG/PNG скопированы без изменений в `public/images/`. `scripts/optimize-images.mjs` также может сгенерировать WebP, но эти варианты сейчас не используются в карте сайта. Карта файлов и зависимости указаны в [docs/PHOTO_GUIDE.md](../docs/PHOTO_GUIDE.md).
- `globe/source/` хранит исходник Natural Earth. [globe/README.md](globe/README.md) содержит источник, лицензию и контрольную сумму. `scripts/generate-globe-map.mjs` собирает `public/globe/world-light.svg`.
- Пути в `public/` становятся URL в корне сайта. Linux учитывает регистр. Сохраняйте соответствие вроде `Profile.jpg` и `Moscow.jpg` во всех ссылках. Перед публикацией проверяйте набор файлов в `out/`.
