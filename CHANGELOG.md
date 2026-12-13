# Changelog

## 1.0.0-rc.2 · First public release

- Added a byte-limited LRU render cache and a 0 MiB option. Project assets and extracted PixPack media remain outside the render cache budget.
- Preserved valid RGB ICC profiles and 16-bit grayscale/alpha samples in supported source exports. Dropped incompatible RGB profiles from grayscale images.
- Retained resumable partial downloads for seven days and protected active writers during cleanup.
- Expanded the Standard and Offline model sets using weights with redistribution documentation.
- Improved SDXL outpainting continuity while preserving source-area pixels in the recorded example. A visible lower seam remains.
- Recorded 51 passing automated tests and six passing distribution acceptance checks on the Windows test host. See the [RC1-to-RC2 changes](release/RC1-RC2-Degisiklikler.md) and [public release notes](https://github.com/Baglare/PixForge/releases/tag/v1.0.0-rc.2).
