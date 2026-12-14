<img src="docs/images/pixforge-logo.png" width="72" height="72" alt="PixForge logosu">

# PixForge

PixForge, Windows için görüntüleri yerelde düzenleyen, iyileştiren ve büyüten yapay zekâ destekli bir masaüstü stüdyosudur. Temel düzenleme ve yerel çıkarım için ücretli API gerekmez.

[1.0 RC2 indirmeleri](https://github.com/Baglare/PixForge/releases/tag/v1.0.0-rc.2) · [Kullanıcı rehberi](release/Kullanici-Rehberi-TR.md) · [English](README.md)

![PixForge 1.0 RC2 sürgülü karşılaştırma ekranı](docs/images/studio-split.png)

## Özellikler

- Yerel modellerle büyütme, JPEG sıkıştırma izlerini azaltma ve bulanıklık onarımı. İsteğe bağlı yüz onarımı ve renklendirme.
- Sürgülü veya yan yana karşılaştırma, maske, bölgesel düzenleme ve seçili alanları koruma.
- Kırpma, yeniden boyutlandırma, renk ve ışık ayarı, yerel dışa aktarma. Düzenlenebilir projeler ve kaynak varlıklarla etkin sonucu taşıyan PixPack.
- Modeller panelinden ağırlık indirme ve doğrulama veya çevrimdışı `.pixmodels` içe aktarma. İsteğe bağlı çalışma ortamları için indirme ve disk tahmini.
- Güvenilir yerel ComfyUI ve uyumlu ağırlıklarla isteğe bağlı üretken dolgu ve dışa doğru genişletme.

## Önce ve sonra

| Sıkıştırılmış JPEG, 400 × 260 | NomosUni SPAN 2×, 800 × 520 |
| --- | --- |
| ![Sentetik dağ illüstrasyonu](docs/images/alpine-before.jpg) | ![PixForge RC2 ile alınmış gerçek SPAN çıktısı](docs/images/alpine-after.png) |

Görseller, yayın için hazırlanan sentetik örneği ve RC2’nin gerçek CPU çıktısını gösterir. [Sonuç uygulanmış düzenleyiciyi gör](docs/images/studio.png).

## İndirme ve kurulum

**Genel kullanım için önerilen Windows paketi Standard’dır.** MSI ile kurabilir veya taşınabilir ZIP’i yazılabilir bir klasöre açıp `PixForge.exe` dosyasını çalıştırabilirsin. Paketler imzasızdır. SHA-256 değerini indirme sonrasında doğrula.

| Windows x64 paketi | Dağıtıma dahil özellikler | MSI / taşınabilir ZIP |
| --- | --- | --- |
| Lite | Temel düzenleme, sonradan model indirme | [MSI · 113 MiB](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/PixForge-1.0-RC2-Lite-Windows-x64.msi) / [Taşınabilir ZIP · 133 MiB](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/PixForge-1.0-RC2-Lite-Portable-x64.zip) |
| **Standard (önerilen)** | Lite, SPAN 2×, yüz tespiti, arka plan maskesi, JPEG onarımı ve göreli derinlik | [MSI · 210 MiB](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/PixForge-1.0-RC2-Standard-Windows-x64.msi) / [Taşınabilir ZIP · 230 MiB](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/PixForge-1.0-RC2-Standard-Portable-x64.zip) |
| Offline | Standard, dört ek büyütücü, NAFNet REDS bulanıklık onarımı ve MODNet portre maskesi | [MSI · 454 MiB](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/PixForge-1.0-RC2-Offline-Windows-x64.msi) / [Taşınabilir ZIP · 474 MiB](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/PixForge-1.0-RC2-Offline-Portable-x64.zip) |

[Standard model paketi](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/PixForge-1.0-RC2-Standard.pixmodels) · [Offline model paketi](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/PixForge-1.0-RC2-Offline.pixmodels) · [SHA-256 sağlama toplamları](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/SHA256SUMS.txt)

Model paketi içe aktarmak için **Modeller → Paketler ve bileşenler** bölümünü aç. [Kullanıcı rehberi](release/Kullanici-Rehberi-TR.md) kurulum ve taşınabilir kullanım adımlarını içerir. [Windows lisans raporu](release/Lisans-Uyumlulugu-Raporu.md) · [Karşılık gelen LGPL kaynakları](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/PixForge-1.0-RC2-Windows-Corresponding-Source.zip)

## Sistem, CPU ve GPU

- Hedef Windows 10 veya 11 x64’tür. Altı RC2 dağıtım kabulü Windows 11 x64 ana makinesinde tamamlandı. Ayrı temiz Windows ve AMD çıkarımı henüz doğrulanmadı.
- Kaynak kurulumu için Python 3.14 x64, [Microsoft Visual C++ x64 çalışma zamanı](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) ve ilk bağımlılık kurulumu için internet gerekir.
- Temel işlemler ve desteklenen bazı AI yolları CPU’da çalışır. PyTorch/Spandrel CPU çıkarımı doğrulandı. Süre, modele ve görüntü boyutuna bağlıdır.
- RTX 4060 Laptop GPU üzerinde DirectML, CUDA 13 PyTorch/Spandrel, LaMa CUDA ve yerel ComfyUI/SDXL Lightning doğrulandı. Intel Iris Xe, temel SPAN DirectML testini geçti. CUDA uyumlu NVIDIA sürücüsü gerektirir. Her model aynı GPU yolunu kullanmaz.
- Kullanılabilir RAM, VRAM ve disk alanı büyük görselleri ve isteğe bağlı ortamları etkiler. Uygulama, ek bileşenleri kurmadan önce disk gereksinimini gösterir.

## Gizlilik ve çevrimdışı kullanım

Görseller, proje verileri ve render çıktıları yerel diskte kalır. İlk bağımlılık kurulumu ve onaylanan model veya çalışma ortamı indirmeleri ağ erişimi kullanır. Kurulu çekirdek araçlar ve uyumlu ağırlıklar çevrimdışı çalışır. Bağlandığın ComfyUI kurulumunun güvenilir olduğundan emin ol. Harici kurulumlar kendi girdi, çıktı ve günlüklerini yönetir.

## Kaynak koddan çalıştırma

x64 önkoşullarını kur ve PowerShell’i kaynak arşivini açtığın klasörde çalıştır veya depoyu klonla.

```powershell
git clone https://github.com/Baglare/PixForge.git
cd PixForge
.\PixForge.cmd --setup
.\PixForge.cmd
```

Başlatıcı yerel bir sanal ortam oluşturur ve sabitlenmiş bağımlılıkları kurar. İlk çalıştırmada model deposunu seç, ağırlıkları Modeller panelinden ekle veya doğrula.

## Bilinen sınırlamalar

Büyütme ince dokuları yumuşatabilir veya sıkıştırma izlerini büyütebilir. Maskeleme saç ve ince kenarları kaçırabilir. Üretken genişletmede birleşim izi kalabilir. RC2 örneğinde alt birleşim izi görünürdü. Düzenleme tuvali 8 bit RGBA işler. Desteklenen 16 bit PNG yeniden boyutlandırma işlemi kaynağa doğrudan uygulanır. OCR, gelişmiş AI işlemleri, CUDA işçileri ve üretken düzenleme ek model ve çalışma ortamı gerektirebilir.

[Model kataloğu ve lisanslar](release/Model-Katalogu-ve-Lisanslar.md) · [Üçüncü taraf bildirimleri](THIRD_PARTY_NOTICES) · [MIT uygulama lisansı](LICENSE)

[Hata bildir](https://github.com/Baglare/PixForge/issues/new?template=bug_report.md) · [Özellik iste](https://github.com/Baglare/PixForge/issues/new?template=feature_request.md) · [Katkı rehberi](CONTRIBUTING.md) · [Güvenlik bildirimi](SECURITY.md)
