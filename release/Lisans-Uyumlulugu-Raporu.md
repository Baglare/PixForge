# PixForge 1.0 RC2 Windows lisans uyumluluğu

14 Aralık 2026. İnceleme Windows x64 Lite, Standard ve Offline MSI ve taşınabilir ZIP dosyalarını kapsar. Uygulama Python dosyaları ve model arşivleri önceki RC2 ile bayt düzeyinde aynıdır. PixForge uygulaması MIT lisanslıdır. MSI ürün sürümü lisans düzeltmesini önceki RC2 kurulumundan ayırmak için 1.0.2 oldu. Uygulama sürümü ve GitHub etiketi 1.0 RC2 olarak kaldı.

## Qt, PySide6 ve Shiboken

Dağıtımda Qt 6.11.2 ve PySide6 Essentials/Shiboken6 6.11.2 için LGPLv3 seçildi. LGPLv3 §4, kütüphane bildirimiyle birlikte LGPLv3 ve GPLv3 metinlerinin verilmesini ve uyumlu değiştirilmiş kütüphanenin kullanılabilmesini gerektirir. GPLv3 §6(d), ağ üzerinden dağıtılan ikililerin karşılık gelen kaynağına ücretsiz ve eşdeğer erişimi düzenler. Sürüme sabit Qt arşivleri ve ilgili derleme girdileri aynı release’te sunulur. [Qt 6.11 lisansları](https://doc.qt.io/qt-6.11/licensing.html) · [LGPLv3](https://doc.qt.io/qtforpython-6/overviews/qtdoc-lgpl.html) · [GPLv3](https://doc.qt.io/qt-6.11/gpl.html) · [Qt yükümlülük rehberi](https://www.qt.io/development/open-source-lgpl-obligations)

| Korunan ikili veya eklenti | Kaynak | Seçilen lisans |
| --- | --- | --- |
| Qt6Core ve QtCore Python bağlayıcısı | qtbase ve pyside-setup 6.11.2 | LGPLv3 |
| Qt6Gui ve QtGui Python bağlayıcısı | qtbase ve pyside-setup 6.11.2 | LGPLv3 |
| Qt6Widgets ve QtWidgets Python bağlayıcısı | qtbase ve pyside-setup 6.11.2 | LGPLv3 |
| Qt6Svg, QtSvg bağlayıcısı, SVG görüntü ve simge eklentileri | qtsvg ve pyside-setup 6.11.2 | LGPLv3 |
| Windows, Direct2D, minimal ve offscreen platformları, modern Windows stili, GIF, ICO ve JPEG eklentileri | qtbase 6.11.2 | LGPLv3, kaynakta belirtilen üçüncü taraf koşullarıyla |
| ICNS, TGA, TIFF, WBMP ve WebP eklentileri | qtimageformats 6.11.2 | LGPLv3, libtiff ve libwebp gibi bileşenlerin ayrı bildirimleriyle |
| PySide6 ve Shiboken ABI3 DLL ve Python uzantıları | pyside-setup 6.11.2 | LGPLv3 |

Qt ve bağlayıcıların dosya düzeyindeki SPDX başlıkları, wheel metadatası ve PE içe aktarma tabloları karşılaştırıldı. Kullanılmayan GPLv3 Qt Virtual Keyboard ile lupdate, lrelease ve designer gibi geliştirme araçları ayıklandı. QML/Quick yığını, Designer/Help, SQL, PDF görüntü eklentisi, kullanılmayan Qt ağ eklentileri, Qt paketinden gelen Mesa yazılımsal OpenGL DLL’i ve OpenCV’nin kullanılmayan FFmpeg video DLL’i de çıkarıldı. OpenCV’nin uygulamanın kullandığı görüntü işleme yolları pakette kaldı. [Sürüm kaynakları](https://download.qt.io/official_releases/qt/6.11/6.11.2/submodules/) · [PySide Essentials](https://pypi.org/project/PySide6-Essentials/6.11.2/) · [Shiboken](https://pypi.org/project/shiboken6/6.11.2/)

Paket kökündeki `Oku.txt`, `LICENSE`, `THIRD_PARTY_NOTICES` ve `licenses/Windows/` dizinine yönlendirir. Dizin tam LGPLv3 ve GPLv3 metinlerini, kaynak arşivlerinden alınan lisans ve atıf kayıtlarını ve değiştirme talimatını içerir. Başlatıcı gömülü Python’u kullanır. Qt, PySide6 ve Shiboken ayrı DLL ve Python uzantılarıdır. Kullanıcı uyumlu ikilileri yazılabilir paket kopyasında aynı adlarla değiştirebilir. MSI onarımı özgün dosyaları geri yükleyebilir. [Qt for Python Windows derleme kılavuzu](https://doc.qt.io/qtforpython-6.11/building_from_source/windows.html)

## Diğer bağımlılıklar ve ağırlıklar

| Bileşen | Dağıtım kanıtı ve işlem |
| --- | --- |
| Python 3.14.3 | Gömülü dağıtımın PSF lisansı ve beraberindeki üçüncü taraf bildirimleri `runtime/LICENSE.txt` içinde. |
| ONNX Runtime DirectML 1.24.4 | MIT ve upstream üçüncü taraf bildirimleri korunur. DirectML.dll, Microsoft.AI.DirectML 1.15.4’ün Windows x64 NuGet dosyasından doğrudan alındı. Önceki DLL ile PE kod bölümü ve sürüm eşleşti. Microsoft DirectML lisansı ve üçüncü taraf bildirimleri eklendi. |
| Microsoft Visual C++ | Desteklenen x64 sürümün ikilileri yerel lisanslı Visual Studio Community 2026 REDIST ağacındaki 14.51.36231 paketinden değişikliğe uğramadan alındı. NumPy ve OCR’nin yükleyici takma adları korundu. DLL’ler uygulamayla birlikte sunulur. |
| NumPy 2.4.4, Pillow 12.2.0, psutil 7.2.2, OpenCV headless 4.13.0.92, flatbuffers 26.12.11, packaging 26.0, protobuf 7.37.0, SymPy 1.14.0, mpmath 1.3.0 | Wheel dağıtımlarındaki lisans ve üçüncü taraf metinleri korundu. OpenCV’nin video FFmpeg DLL’i ayıklandı. |
| tesserocr 2.13.0, Tesseract 5.5.4, Leptonica 1.87.0 | Wheel metadatası, upstream Windows derleme betiği ve DLL bildirimleri korundu. Libarchive, wheel tarifinin GPL/LZO varyantını dışlayan conda-forge derlemesinden gelir. |
| WiX 3.14.1 kurulum arayüzü | WiX araçları uygulamaya kurulmaz. MSI içindeki WiX arayüz kodu için tam sürüm kaynağı ve MS-RL metni ayrı release varlığında sunulur. [WiX kaynak ve lisans dosyası](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/PixForge-1.0-RC2-WiX-3.14.1-Installer-Source.zip) |
| GNU libiconv ve libcharset 1.18 | LGPL 2.1. conda-forge `hc1393d2_3` paketi ile eşleşen kod bölümleri ve tam delvewheel ad özetleri doğrulandı. GNU arşivi, sabit revizyon yamaları ve derleme tarifi karşılık gelen kaynak arşivinde. |
| Standard ve Offline model ağırlıkları | Sırasıyla 5 ve 11 model. Orijinal arşivlerin SHA-256 değerleri değişmedi. `MODELS.txt` ve model başına telif, dönüşüm atfı ve lisans metinleri korundu. Lite model ağırlığı içermez. |

[DirectML 1.15.4](https://www.nuget.org/packages/Microsoft.AI.DirectML/1.15.4) · [Visual Studio REDIST listesi](https://learn.microsoft.com/en-us/visualstudio/releases/2026/redistribution) · [tesserocr 2.13.0](https://github.com/sirfz/tesserocr/tree/v2.13.0) · [GNU libiconv](https://www.gnu.org/software/libiconv/) · [Model lisansları](Model-Katalogu-ve-Lisanslar.md)

## Hedefli doğrulama

- Üç taşınabilir ZIP arşivinde CRC, üç MSI dosya tablosunda uygulama sürümü ve lisans dosyaları doğrulandı. Lite MSI yönetimsel çıkartmasında lisansların kurulu dizin düzenindeki yolları ve kaynak bildiriminin baytları eşleşti.
- Beş kontrollü ABI uyumlu DLL değişikliği, Windows kaynak işaretçisiyle yüklendiği doğrulanarak denendi. QtSvg, PySide6, Shiboken, libiconv ve libcharset kullanıldı. Değiştirilmiş çalışma ortamında özgün taşınabilir RC2 testi açılış, 2× yeniden boyutlandırma ve PNG dışa aktarmayı tamamladı.
- Aynı Standard SPAN modeli, nihai çalışma ortamında CPU ve DirectML ile 32 × 24 girdiden 64 × 48 çıktı üretti.
- Paketlenen 24 Qt/PySide6 ikilisi ve iki Shiboken ikilisi ilgili resmî wheel’lerle eşleşti. Qt 6.11.2 ve PySide6 kaynak kopyaları, GNU libiconv ve sabit conda-forge Windows yamaları ayrı bir arşivde sunuldu.

## Sürüm dosyaları

[GitHub ön sürümü](https://github.com/Baglare/PixForge/releases/tag/v1.0.0-rc.2) · [SHA-256 manifesti](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/SHA256SUMS.txt) · [Karşılık gelen kaynak ve derleme girdileri](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/PixForge-1.0-RC2-Windows-Corresponding-Source.zip)

Windows MSI ve ZIP dosyaları imzasızdır. Bu çalışma paketleme ve lisans doğrulamasıyla sınırlıdır. Daha önce doğrulanan GPU ve test sonuçları ilk RC2 kabulüne aittir. Ayrı temiz Windows veya AMD kabulü ve uzun süreli dayanıklılık testi bu çalışma kapsamında yapılmadı.
