# PixForge 1.0 RC2 · Kullanıcı rehberi

## Windows’a kur

Windows 10 veya 11 x64 kullan. **Lite** model gerektirmeyen araçlarla başlar. **Standard** SPAN, YuNet, U²-Net P, DeJPG ve Depth Anything V2 Small içerir. **Offline** ayrıca RealPLKSR, MoSR, DAT2, Real-ESRGAN Plus 4×, NAFNet REDS ve MODNet içerir. Her sürümün MSI ve taşınabilir ZIP seçeneği vardır. Kurucular ve çalıştırıcılar imzasızdır. Dağıtım kaynağını ve verilen SHA-256 özetini doğrula.

MSI’yi aç ve kurulumu tamamla. Başlat menüsünden veya masaüstü kısayolundan PixForge’u çalıştır. Taşınabilir kullanımda ZIP’in tamamını yazılabilir bir klasöre çıkar ve PixForge.exe’yi aç. Python ve temel araçlar gömülüdür. Yerel DLL hatasında Microsoft’un güncel [Visual C++ x64 çalışma zamanını](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) denetle.

## İlk açılış ve modeller

Dilini ve model deposunu seç. Önerilen kurulum hafif büyütme, maskeleme ve yüz algılamayı hazırlar. Minimal, temel araçları ve varsa paket içindeki ağırlıkları hazırlar. Özelleştir bölümünde model paketlerini ve tahmini boyutlarını görebilirsin. DirectML gerçek çıkarım sınamasından sonra önerilir. Aygıtı ana ekrandan değiştirebilirsin.

Yarım kalan kuruluma **Dosya → İlk kurulum** üzerinden dön. Aynı seçimi yedi gün içinde yeniden çalıştırınca kısmi indirmeler kullanılabilir. Modeller ekranında **Bütünlüğü denetle** ile kurulu dosyaları kontrol et. Bir araç eksik veya hatalı katalog ağırlığına ihtiyaç duyduğunda indirmeyi onayla. Doğrulama tamamlanınca işlem yeniden başlar.

**Modeller → Paketler ve bileşenler** menüsünde çevrimdışı paketleri, Türkçe/İngilizce OCR verilerini ve ayrı PyTorch/Spandrel işçisini bulabilirsin. NVIDIA CUDA 13 ve LaMa CUDA seçenekleri uyumlu NVIDIA sürücüsü ister. Kurulum ekranı indirme ve disk gereksinimini onaydan önce gösterir. Başarısız kurulumda aynı seçimi yeniden açabilirsin. Üretken düzenleme için isteğe bağlı **PixForge ComfyUI kurulumu** ve **SDXL Lightning ağırlığı** adımları vardır. Mevcut güvenilir ComfyUI Portable klasörünü veya yerel sunucunu da kullanabilirsin. PixForge’un açtığı sunucu 127.0.0.1’de çalışır ve özel düğümleri kapatır. OCR dil dosyaları, LaMa ve üretken modeller üç dağıtımda da isteğe bağlıdır. Klasik görüntü düzenleme ve paketle gelen ONNX modelleri ayrı AI ortamı istemez.

## 0.4’ten geç

İlk kurulumda **0.4 verilerini bul** ile eski klasörü göster. PixForge önceki model deposunu kullanabilir ve mevcut ağırlıkları yeni bir konuma kopyalayabilir. Çalışır durumdaki izole ortamlar aynı konumdan erişilebilir kalır. 0.4 proje dosyalarını açabilir, taşınan kaynakları dosya seçiciden yeniden bağlayabilirsin. Kaynak değişirse **Dosya → Sonucu yeniden hesapla** yolunu kullan. Eski PixPack’teki kaydedilmiş sonucu gerektiğinde arşivin render.png dosyasından çıkarabilirsin. Katalog ağırlığı değişirse açılışta model adı gösterilir. Projeyi eski çıktısıyla karşılaştırmak için kaydedilmiş PixPack render’ını kullan.

MSI kurulumunun verileri %LOCALAPPDATA%\PixForge altında saklanır. Taşınabilir sürüm kendi .local klasörünü kullanır. Kurucu onarımı uygulama dosyalarını yeniden kurar. Kaldırma sırasında proje ve veri klasörleri korunur. Güncellemeden önce çalışmanı kaydet ve PixForge’u kapat.

## Düzenle ve dışa aktar

Görseli aç, aracı seç, önizle ve uygula. Projeyi Ctrl+S ile kaydet. Ctrl+E ile dışa aktar. Dışa aktarım varsayılan sRGB’dir. Desteklenen özgün RGB ICC profiline dönmek için Kaynak RGB profili seçeneğini kullan. Metadata koruma ayrı bir seçenektir. JPEG ve BMP alfayı dolgu rengine dönüştürür. Kaynaktan 16 bit PNG boyutlandırma için Dosya menüsünü kullan. Diğer düzenleme araçları 8 bit RGBA çalışır.

**Dosya → Disk önbelleği sınırı** yeniden üretilebilir render’lara MiB cinsinden sınır koyar. 0 MiB yeni render önbelleği yazımını kapatır. Proje kaynakları ile PixPack’ten çıkarılan medya bu sınırın dışında tutulur. Gri PNG’ye yanlışlıkla eklenmiş bir RGB profili atılır ve piksel örnekleri korunur.

**Dosya → Tanılama raporu** aygıt ve sağlayıcı bilgilerini çıkarır. Uygulama günlüğü veri klasöründeki pixforge.log dosyasındadır. PixForge.exe --safe-mode seçeneği uygulamayı CPU ile başlatır.
