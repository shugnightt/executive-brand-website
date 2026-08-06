# Globe map source

The globe texture is generated from Natural Earth `ne_110m_land` data.

- Source: https://github.com/nvkelso/natural-earth-vector/blob/master/geojson/ne_110m_land.geojson
- Retrieved: 2026-08-06
- Source SHA-256: `9E0729EE253CA7D7A5C4AE9395FB1902264C5377C52E224D13DD85010E2835D9`
- License: public domain, per https://www.naturalearthdata.com/about/terms-of-use/
- Generated asset: `public/globe/world-light.svg`

Run `node scripts/generate-globe-map.mjs` after replacing the source file.
