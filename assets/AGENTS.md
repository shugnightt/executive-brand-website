# Исходные материалы

- `source/` хранит редакционный пакет для справки; CV может находиться там только локально и не должен попадать в Git. Текущий контент сайта описан в [content/AGENTS.md](../content/AGENTS.md).
- `originals/` хранит исходные фотографии. `scripts/optimize-images.mjs` обновляет WebP в `public/images/`. После генерации проверьте список изменившихся файлов и видимый кадр. Карта файлов и зависимости указаны в [docs/PHOTO_GUIDE.md](../docs/PHOTO_GUIDE.md).
- `globe/source/` хранит исходник Natural Earth. [globe/README.md](globe/README.md) содержит источник, лицензию и контрольную сумму. `scripts/generate-globe-map.mjs` собирает `public/globe/world-light.svg`.
- Пути в `public/` становятся URL в корне сайта. Linux учитывает регистр. Сохраняйте соответствие вроде `Profile.webp` и `Moscow.webp` во всех ссылках. Перед публикацией проверяйте набор файлов в `out/`.
