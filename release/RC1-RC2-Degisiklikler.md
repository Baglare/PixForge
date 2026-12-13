# PixForge 1.0 RC1 → RC2

- **Önbellek** · Dosya menüsündeki eksik çağrı giderildi. Yeniden üretilebilir render’lar gerçek bayt toplamına göre ve en eski erişimden başlayarak temizlenir. Etkin PixPack medyası ve çıkarılan proje girdileri korunur. Eski ve boşta kalan indirme parçaları ayrı saklama süresine tabidir.
- **Renk ve alfa** · Gri PNG’ye eklenmiş uyumsuz RGB profili aktarılmaz. 16 bit gri-alfa PNG’nin renk türü ve örnekleri korunur. Geçerli 16 bit RGB profili ve önceki renk yönetimi akışı sürer.
- **Model paketleri** · Standard’a hafif arka plan ayırma, JPEG onarımı ve göreli derinlik eklendi. Offline ayrıca portre maskeleme, bulanıklık onarımı ve dört ek büyütücü sunar. Eşlik eden bildirimler tam ağırlık sürümleriyle ilişkilendirildi. [Ağırlık lisansı denetimi](RC2-Agirlik-Lisans-Denetimi.md)
- **Çalışma ortamları** · CPU ve CUDA 13 PyTorch/Spandrel için onay ekranı, LaMa CUDA ve ayrı NVIDIA ComfyUI kurulumu için isteğe bağlı akışlar eklendi. SDXL Lightning ayrı onay ister. Kurulumlar doğrulanmış girdilerden geçici dizinde hazırlanır. Önceki geçerli ortam ancak yeni ortamın sınaması geçtikten sonra değiştirilir.
- **Proje bütünlüğü** · Katalog model sürümü uyarısı bağımsız sekmelerin ve yeniden uygulama geçmişinin sürüm bilgilerini de kullanır. Katalog SHA-256 sabit kalır. Eski ağırlıklara otomatik geri dönüş sağlanmaz.
- **Görüntü kalitesi** · Genişletmede renk dengesi özgün kenara göre ve alfa kapsamı hesaba katılarak düzeltilir. Derinlik sıçramalarının relighting sırasında yüzey eğimi gibi işlenmesi azaltıldı.
- **Windows** · Uygulama sürümü 1.0.0rc2, MSI yükseltme sırası 1.0.1’dir. MSI ve taşınabilir çalıştırıcı imzasızdır. Kabul sonuçları ve açık yayın engelleri teslim raporunda yer alır.
