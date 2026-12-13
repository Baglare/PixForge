"""13 Aralık 2026 çalışmasının ölçüm dosyalarını okunabilir bir yerel raporda birleştirir."""

from html import escape
import shutil
import re
from .boards import DEST, OUT
from pixforge.files import load_json
from pixforge.catalog import CATALOG, location


def amount(v):
    return "—" if v is None else str(v).replace(".", ",")


def dims(v):
    return " × ".join(map(str, v))


def main():
    results = load_json(OUT / "measure.json")
    assert all("sec" in v for v in results.values())
    comfy = load_json(OUT / "live_gpu.json")
    repeat = load_json(OUT / "repeat.json")
    stress = load_json(OUT / "stress.json")
    folder = DEST / "ornekler"
    folder.mkdir(parents=True, exist_ok=True)

    def send(file):
        shutil.copyfile(OUT / file, folder / file)

    for file in (
        "measure",
        "live_gpu",
        "live",
        "stress",
        "repeat",
        "consistency",
        "api",
        "atlas",
        "face-dml-rejected",
    ):
        send(file + ".json")
    for name in (
        "astronaut",
        "camera",
        "brick",
        "anime_sample",
        "fantasy",
        "custom",
        "spandrel",
        "detail",
        "atlas",
        "hud-in",
        "hud-out",
        "pixel-in",
        "pixel-out",
        "hud-pack",
        "alpha-3840",
        "alpha-7680",
        "studio",
        "face-ui",
        "comfy-ui",
        "fidelity0",
        "fidelity100",
        "color-dml",
        "pbr_albedo",
        "pbr_normal",
        "pbr_height",
        "pbr_ao",
        "pbr_roughness",
        "pbr_orm",
    ):
        send(name + ".png")
    rows = []
    assessments = {
        "span": "Doğal 2×. Bu portrede Lanczos ile yakın.",
        "general": "Detay vurgusu artırırken referanstan uzaklaştı.",
        "two": "Doğal 2×. Bu örnekte SPAN daha sadık.",
        "plus": "Keskin çizgiler. İnce dokuda değişim var.",
        "swin": "Aynı 4× portrede en yüksek PSNR.",
        "anime": "Çizgi ve renk blokları. Tramvay sahnesi.",
        "art": "İllüstrasyon. Küçük ayrıntılar değişti.",
        "denoise": "Renk kumlanması azaldı. Düz alanlarda iz kalıyor.",
        "deblur": "Yedi piksellik yatay bulanıklıkta sınırlı kazanç.",
        "jpeg": "Bloklar azaldı. Ağır kayıpta ince doku da düzleşiyor.",
        "face": "Göz ve dişleri yeniden üretti. Kimlik garantisi yok.",
        "gentle": "YuNet ile bölgesel doku aktarımı. Geometri korunur.",
        "u2netp": "Sol altta arka planın bir kısmı kaldı.",
        "portrait": "Bu portrede kaskı da korudu.",
        "biref": "Saç sınırını ayırdı. Elde tutulan kaskı çıkardı.",
        "depth": "Yaklaşık göreli mesafe. Açık değerler yakın.",
        "color": "Renklendirme tahmini. CPU tercih edildi.",
        "lama": "Sadece seçilen alana yazıldı. Gökyüzünde yumuşama var.",
        "extend": "Merkez piksel piksel korundu. Kenarlarda iz var.",
        "normal": "Klasik eğim hesabı. Fiziksel yükseklik ölçülmedi.",
        "seam": "Yarım periyot geçişleri. Yinelenen örüntüler oluşabilir.",
    }
    for key, d in results.items():
        for suffix in ("-in", "-out", "-ref"):
            if (OUT / (key + suffix + ".png")).exists():
                send(key + suffix + ".png")
        mk = {"gentle": "general", "extend": "lama"}.get(key, key)
        model = CATALOG.get(mk)
        title = {
            "face": "YuNet + GFPGAN 1.4",
            "gentle": "YuNet + General",
            "extend": "LaMa · genişletme",
            "lama": "LaMa · dolgu",
            "normal": "Normal",
            "seam": "Dikişsiz doku",
        }.get(key, model.label if model else key)
        if model:
            mb = round(
                (
                    location(mk).stat().st_size
                    + (location("yunet").stat().st_size if key in ("face", "gentle") else 0)
                )
                / 1e6,
                1,
            )
            modelcell = f'<a href="{escape(model.source)}">{escape(title)}</a><small>{amount(mb)} MB · {escape(model.license)}</small>'
        else:
            modelcell = title
        device = "DirectML" if "DirectML" in d["backend"] else "CPU"
        score = (f'{amount(d["before"])} → <b>{amount(d["after"])}</b>') if "before" in d else "—"
        links = f'<a href="ornekler/{key}-in.png">Girdi</a> · <a href="ornekler/{key}-out.png">Çıktı</a>'
        if "before" in d:
            links += f' · <a href="ornekler/{key}-ref.png">Referans</a>'
        rows.append(
            f'<tr><td>{modelcell}</td><td>{device}<small>{dims(d["source"])} → {dims(d["size"])}</small></td><td>{amount(d["sec"])}</td><td>{amount(d["vram"]) if device!="CPU" else "—"}</td><td>{amount(d["ram"])}</td><td>{score}</td><td>{assessments[key]}<small>{links}</small></td></tr>'
        )

    def live(k, title):
        m = comfy[k]
        return f'<tr><td><a href="ornekler/{k}.png">{title}</a></td><td>{amount(m["seconds"])}</td><td>{amount(m["vram"])}</td><td>{amount(m["ram"])}</td></tr>'

    def figure(name, desc):
        return f'<figure><a href="{name}.png"><img loading="lazy" src="{name}.png" alt="{desc}"></a><figcaption>{desc}</figcaption></figure>'

    def pair(name, title, first=None, last=None):
        a = first or name + "-in"
        b = last or name + "-out"
        return f'<article><h3>{title}</h3><div class="compare"><img loading="lazy" src="ornekler/{b}.png" alt="Sonra"><img loading="lazy" class="original" src="ornekler/{a}.png" alt="Önce"><i></i><input aria-label="{title} karşılaştırması" type="range" min="0" max="100" value="50" oninput="this.parentElement.style.setProperty(\'--x\',this.value+\'%\')"></div><div class="legend"><a href="ornekler/{a}.png">Önce</a><a href="ornekler/{b}.png">Sonra</a></div></article>'

    html = """<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>PixForge 0.2 · Yerel test raporu</title><style>
:root{color-scheme:dark;--bg:#11141b;--t:#f4f6fa;--s:#b3bfd2;--h:#ff9b5f;--line:#343e4c}
*{box-sizing:border-box}body{background:var(--bg);color:var(--t);font:16px/1.65 'Segoe UI',sans-serif;margin:0 auto;max-width:1280px;padding:3vw}a{color:var(--h);text-decoration-thickness:1px;text-underline-offset:4px}a:hover{color:#ffe0bd}h1,h2,h3{line-height:1.17;letter-spacing:-.025em}h1{font-size:clamp(36px,5vw,68px);margin:28px 0 16px}h2{font-size:32px;margin:60px 0 16px}p,li,figcaption{color:var(--s);max-width:92ch}li+li{margin-top:12px}strong,b{color:white}header,nav,.legend{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:16px}header{padding-bottom:16px;border-bottom:1px solid var(--line);color:var(--h);font-weight:600;letter-spacing:.08em}nav,small,figcaption{font-size:14px}nav a{text-decoration:none;color:var(--s)}small{display:block;color:var(--s);font-size:12px;padding-top:4px}section{margin:32px 0}section,article{min-width:0}img{display:block;width:100%;height:auto}figure{margin:24px 0 36px}figure img{border:1px solid var(--line);border-radius:10px}figcaption{margin-top:10px}.grid,.nums{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:22px}.nums{grid-template-columns:repeat(4,1fr);gap:1px;background:var(--line);margin:34px 0}.nums div{padding:24px;background:#1a202b}.nums b{display:block;font-size:29px;line-height:1.2}.compare{position:relative;--x:50%;overflow:hidden;background:#244348;cursor:ew-resize}.original,.compare input,.compare i{position:absolute;inset:0;height:100%;width:100%;margin:0}.original{clip-path:inset(0 calc(100% - var(--x)) 0 0)}.compare i{width:2px;left:var(--x);background:white;box-shadow:0 0 8px black}.compare i::after{content:"↔";position:absolute;display:grid;place-items:center;top:50%;transform:translate(-50%,-50%);width:32px;height:32px;border-radius:50%;background:var(--bg);border:1px solid white}.compare input{cursor:ew-resize;opacity:0}.compare:focus-within{outline:3px solid var(--h)}.legend{font-size:14px;padding:8px 0}table{border-collapse:collapse;font-size:14px;width:100%;font-variant-numeric:tabular-nums}td,th{text-align:left;padding:12px;border-bottom:1px solid var(--line)}table:not(.audit) td:nth-child(-n+6),th{white-space:nowrap}td:last-child{min-width:200px}th{background:#202633}tr:hover{background:#1b2431}.scroll{overflow:auto}.accent{color:var(--h)}.box{background:#1a202b;border-left:3px solid var(--h);padding:18px 24px}.box p{margin:0}footer{margin-top:45px;border-top:1px solid var(--line);padding:20px 0;font-size:14px}@media(max-width:820px){.grid{grid-template-columns:1fr}.nums{grid-template-columns:1fr 1fr}.nums div{padding:16px}body{padding:20px}}@media print{body{background:white;color:black}p,small,li,b,strong,figcaption{color:#222}.scroll{overflow:visible}table{font-size:9px}figure,article{break-inside:avoid}}
</style><header>PIXFORGE &nbsp; / &nbsp; 0.2<nav><a href="#gorsel">Görseller</a><a href="#olcum">Performans</a><a href="#kapsam">Araçlar</a><a href="#model">Model seçimi</a></nav></header>"""
    html += f"""<main><h1>Yerel görüntü işleme<br><span class="accent">kalite ve hız sonuçları</span></h1>
<p>13 Aralık 2026 · Windows · RTX 4060 Laptop 8 GB · 32 GB RAM · Python 3.14.3 · Qt 6.11.2</p>
<p>Tek portrede 2× büyütme için SPAN, temiz 4× büyütme için SwinIR-S en iyi referans benzerliğini verdi. Kaskın korunması gereken portrede MODNet başarılı oldu. Çizim ve oyun arayüzlerinde aynı sonuçları beklememek gerekir.</p>
<section class="nums"><div><b>18 / 19</b><small>Doğrulanan model dosyası</small></div><div><b>{amount(stress['7680']['seconds'])} sn</b><small>SPAN · şeffaf 4K → 8K</small></div><div><b>19 / 19</b><small>Geçen motor ve varlık testi</small></div><div><b>250</b><small>Aynı pencerede GPU önizlemesi</small></div></section>
{figure('ornekler/studio','Uygulamanın gerçek Qt görünümü. Karşılaştırma sürgüsünün sağında MODNet ile değiştirilen arka plan var.')}
<div class="box"><p><strong>Çalıştırma</strong> &nbsp; Projects/PixForge klasöründe PixForge.cmd dosyasını aç. Kurulum.cmd Python 3.14 x64 ile ortamı denetler ve eksik paketleri proje ortamına kurar. PixForge.cmd --check değişiklik yapmadan kurulum denetimi çalıştırır. Bu makinede ikisi de geçti. Temiz makine veya bağımsız EXE kurulumu denenmedi.</p></div>
<h2 id="gorsel">Önce ve sonra</h2><p>Sürgüyü hareket ettir. Alttaki bağlantılar tam PNG dosyalarını açar. Büyütmede girdi ve çıktı aynı alanda gösterildiği için tarayıcının ölçeklemesi de görünümü etkiler.</p>
<section class="grid">{pair("swin","SwinIR-S · 4×")}{pair("plus","Real-ESRGAN Plus · 4×")}{pair("anime","AnimeVideo · tramvay")}{pair("art","Anime 6B · fantastik çizim")}{pair("deblur","NAFNet REDS · hareket")}{pair("denoise","NAFNet SIDD · gürültü")}{pair("jpeg","SRFormer · JPEG")}{pair("face","GFPGAN · yüz")}{pair("portrait","MODNet · ön plan")}{pair("color","DDColor · renk")}</section>
{figure("Restorasyon","Bütün yüzü kaplayan ağır JPEG bozulmasında önce DeJPG denenebilir. GFPGAN daha çok göz ve ağız çevresini değiştiriyor.")}
{figure("Secim","BiRefNet Lite ince kenarları takip etti, ancak kaskı dışarıda bıraktı. U²-Net P sol kenarda bayrağı kısmen tuttu. Bu örnek için tercih MODNet.")}
{figure("Renk","GPU ile CPU arasındaki ortalama mutlak kanal farkı 14,61 / 255. Modelin renkleri tahmindir.")}
<h2 id="olcum">Model ölçümleri</h2>
<p>Her satır yeni bir PixForge motoru ile tek koşudur. Süreye model dosyasının doğrulaması, oturum açılışı ve çıkarım dahildir. Diskten resim okuma ve PNG kaydetme hariçtir. Sıcak oturum, güç profili ve diğer uygulamaların GPU kullanımı süreyi değiştirir. Bu nedenle satırlar genel bir hız sıralaması vermez.</p>
<div class="scroll"><table><thead><tr><th>Model ve lisans</th><th>Aygıt ve piksel boyutu</th><th>sn</th><th>VRAM MiB</th><th>RAM MiB</th><th>PSNR dB</th><th>Gözlem ve dosyalar</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<p>Windows PDH, süreç başına ayrılmış GPU belleğini yaklaşık 80 ms aralıklarla örnekledi. RAM aynı süreçteki tepe çalışma kümesidir. Bellek değerleri oturumun tamamını kapsar. Mutlak donanım zirveleri örnekler arasında kalabilir. CPU satırları ve ölçülemeyen değerler çizgiyle gösterilir. DirectML seçili oturumlarda bazı düğümler CPU üzerinde çalışabilir. <a href="https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html">DirectML altyapısı</a>.</p>
<p>PSNR solda bozuk girdi veya Lanczos ile büyütülmüş girdi, sağda işlem sonucu ile temiz RGB referans arasında hesaplandı. Yüksek değer daha düşük piksel hatası gösterir. Algısal kaliteyi veya kişinin kimliğini ölçmez. Gürültü için σ 14, bulanıklık için yedi piksellik yatay çekirdek ve JPEG için kalite 14 kullanıldı. Tek örnekli ölçümlerde genelleme sınırlıdır. Maskeler ve derinlik için etiketli zemin doğrusu yok.</p>
<p><strong>Yüz sadakati.</strong> YuNet beş nokta üzerinden yüzü hizalar. GFPGAN 512 px restorasyon uygular. Sadakat, düşük frekanslı değişimin ne kadarının özgün yüze döndürüldüğünü kontrol eder. %90 işlem yoğunluğunda <a href="ornekler/fidelity0.png">%0</a> ve <a href="ornekler/fidelity100.png">%100</a> arasında tüm karedeki ortalama düşük frekans değişimi 0,175’ten 0,013’e düştü. Kimlik korunumu için biyometrik test yapılmadı. Bu makinede DirectML ile GFPGAN 2,04 sn ve 1.277,7 MiB ölçüldü, ancak yüz koyulaştı. DDColor DirectML 1,86 sn ve 1.257,6 MiB ile yeşile kaydı. İki modelde de CPU seçildi.</p>
<h2>Çözünürlük, bellek ve hata kurtarma</h2>
<div class="scroll"><table><tr><th>Deneme</th><th>sn</th><th>VRAM MiB</th><th>RAM MiB</th><th>Doğrulama</th></tr>
<tr><td>1920 × 1080 → 3840 × 2160</td><td>{amount(stress['3840']['seconds'])}</td><td>{amount(stress['3840']['peak'])}</td><td>{stress['3840']['ram']}</td><td><a href="ornekler/alpha-3840.png">SPAN · 4K kesit</a></td></tr>
<tr><td>3840 × 2160 → 7680 × 4320</td><td>{amount(stress['7680']['seconds'])}</td><td>{amount(stress['7680']['peak'])}</td><td>{stress['7680']['ram']}</td><td><a href="ornekler/alpha-7680.png">SPAN · 8K kesit</a></td></tr>
<tr><td>9600 × 9600 · PNG</td><td>{amount(stress['large']['seconds'])}</td><td>—</td><td>{stress['large']['ram']}</td><td>Kayıt ve okuma, alfa 143</td></tr>
<tr><td>100 × SPAN · 96 px girdi</td><td>{amount(stress['repeat']['seconds'])}</td><td>{amount(stress['repeat']['peak'])}</td><td>{stress['repeat']['ram']}</td><td>Çıktı baytları aynı</td></tr></table></div>
<ul><li>4K ve 8K, gradyan alfa içeren illüstrasyonla aynı oturumda çalıştı. İki alfa düzlemi de Lanczos beklentisiyle birebir eşleşti. 100 tekrar ölçümüne oturumu bırakma ve bir saniye bekleme dahildir. Süreç GPU belleği 178,5’ten 48,4 MiB’a indi.</li>
<li>Üst sınır 120 MP ve eksen başına 65.500 px. 86 MP üstünde piksel başına en az 48 bayt ve kullanılabilir RAM’in en fazla %70’i esas alınır. 92,16 MP PNG okuma ve yazma geçti. Pillow bu boyutta koruma uyarısı verdi. 120 MP’de tüm modeller ve araçlar doğrulanmadı.</li>
<li>Otomatik parça boyutu boş VRAM’e ve modele göre 64–384 px arasında seçilir. Bellek hatasında daha küçük parça ve otomatik aygıtta CPU yeniden denemesi vardır. REDS sabit 384 px bağlam kullanır. Bellek yetersizliği yolu kontrollü hata ile test edildi. Sistem belleği kasıtlı olarak tüketilmedi.</li>
<li>Qt penceresinde {amount(repeat['elapsed'])} saniyede 250 önizleme, beş tema değişimi, sabit 741 Windows tanıtıcısı. 25 işlem aralıklı örneklerde RAM 339–350 MiB. Boşta {amount(repeat['idle'])} sn sonra oturum bırakıldı. Çok saatlik sızıntı testi yapılmadı.</li>
<li>32 PNG arasında bir bozuk dosya atlandı. 31 çıktı korundu ve düzeltilen tek dosya yeniden işlendi. İptal ve duraklatma işçi kontrol noktalarında geçerlidir. Çalışan tek bir ONNX çağrısı bitene kadar beklenebilir.</li></ul>
<h2>Yerel ComfyUI ve üretken işlemler</h2>
<p>ComfyUI aracında Başlat ile ComfyUI_windows_portable klasörünü seç. PixForge geçici veri dizini ve ayrı bir 127.0.0.1 portuyla sunucu açar. Özel düğümler ve API düğümleri bu süreçte kapalıdır. Mevcut bir sunucu için portu girip Bağlan seçeneğini kullan. Durdur yalnızca PixForge’un başlattığı süreci kapatır. Harici ComfyUI yüklenen girdileri saklayabilir.</p>
<div class="scroll"><table><tr><th>ComfyUI 0.15.1 · sunucu süreci</th><th>sn</th><th>VRAM MiB</th><th>RAM MiB</th></tr>
{live("custom","Özel API JSON · 128 × 128 → 200 × 160")}{live("spandrel","Spandrel · RealESRGAN x4plus · 128 → 512 px")}{live("detail","SDXL Lightning · 4 adım · 768 × 640")}</table></div>
<p>Üç gerçek sunucu akışı iki kez çalıştı. İkinci koşuda sunucu sürecinin belleği izlendi. İlk SDXL düzenlemesi 16,334 sn sürdü. Süre sunucu başlangıcını içermez. <a href="ornekler/api.json">Test grafiği</a> · <a href="ornekler/comfy-ui.png">Qt üzerinden canlı 4×</a> · <a href="https://docs.comfy.org/development/comfyui-server/comms_routes">Yerel sunucu API’si</a> · <a href="https://huggingface.co/ByteDance/SDXL-Lightning">SDXL Lightning</a>.</p>

{figure("Uretken","LaMa dolgu maskesi dışında değişim görülmedi. Genişletmede merkez baytları aynı kaldı. Kenarlar koyulaşabilir. Metinle düzenleme sahneyi değiştirdi.")}
<p>LaMa’nın <a href="https://huggingface.co/g-ronimo/lama">512 px ONNX sürümlerinde</a> INT8 ve FP16 ile DirectML uyumluluğu sağlanamadı. INT8 CPU yolunda tutuldu. SDXL işleminde en uzun kenar 1024 piksele kadar işlenip özgün boyut ve alfa geri yüklenir. API JSON içe aktarımı izinli yerel düğümler ve son görüntü çıkışıyla sınırlıdır. Kartta görülen Spandrel, ComfyUI üzerinden çalışır.</p>
<h2 id="kapsam">İlk hedeflerle karşılaştırma</h2>
<div class="scroll"><table class="audit"><tr><th>Alan</th><th>Çalışan yol ve doğrulama sınırı</th></tr>
<tr><td>Büyütme</td><td>2×, 4× ve iki aşamalı 8× gerçek çıkarım. Özel ölçü için Boyutlandır adımı eklenir. Lanczos ile en yakın komşu klasik işlemlerdir. Otomatik öneri renk ve kenar istatistiklerine dayanır. Her türe ayrı eğitilmiş model yok.</td></tr>
<tr><td>Onarım</td><td>AI iyileştirme yerel kontrast ile öğrenilmiş detay işlemini birleştirir. Sensör gürültüsü, hareket ve JPEG için ayrı modeller var. Klasik onarım grubunda filtreler, düşük ışık ve eski fotoğraf ayarları bulunur. Çizik tespiti için özel ağ yok.</td></tr>
<tr><td>Seçim ve dolgu</td><td>Nesne ve insan seçimi, dosya maskesi, maske fırçası, silgi, kenar iyileştirme, arka plan ve alfa. Telea klasik, LaMa öğrenilmiş dolgu. Tek tek nesne kimliklerini takip etmez.</td></tr>
<tr><td>Temel düzenleme</td><td>Ton, kontrast, renk, üç noktalı RGB eğrisi, filtreler, histogram, palet, kırpma, oran ve akıllı kadraj. U²-Net P akıllı kırpmada kullanılır.</td></tr>
<tr><td>Oyun araçları</td><td>PBR, doku geçişi, kanal paketleme ve ayırma, sprite ve atlas. Piksel çoğaltma örneklerinde RGBA birebir korundu. PBR parlaklık tabanlıdır.</td></tr>
<tr><td>Dosya araçları</td><td>PNG, JPEG, WebP, AVIF, BMP ve TIFF. Kalite, hazır ölçüler, alfa dolgusu, uygun biçimlerde isteğe bağlı EXIF ve ICC aktarımı. Tüm metadata alanları için kayıpsız taşıma garantisi yok. Çalışma yüzeyi tek kare 8 bit RGBA.</td></tr>
<tr><td>Toplu işlem</td><td>Çoklu seçim, klasör, ortak sıralı zincir, profil, duraklatma, iptal ve hatalı dosyaları yeniden deneme. Klasör taraması tek seviyelidir. Aynı zincir tüm kuyruğa uygulanır.</td></tr>
<tr><td>Projeler ve arayüz</td><td>.pixforge kaynak yollarını, uygulanmış adımları ve ileri geçmişini tutar. .pixchain zinciri taşır. Zincir değiştiğinde kurtarma kopyası yenilenir. Yeniden açılışta Dosya menüsünden seçilir. Uygulanmamış önizleme ve fırça taslakları kurtarmaya dahil değildir. Kaynak, model ve iş akışı dosyaları yerinde olmalıdır. Rastlantısal işlemler yeniden hesaplanır.</td></tr>
<tr><td>Modeller ve kaynaklar</td><td>Kurulu 18 dosya SHA-256 ile doğrulandı. 19. seçenek tam U²-Net isteğe bağlı ve denenmedi. İndirme seçime bağlı. Katalogdaki sabit sürüm yeniden kurulabilir. Otomatik yeni sürüm araması yok. Özel ONNX desteği tek dosya, RGB, float32, dinamik NCHW, doğal 2× veya 4×.</td></tr>
<tr><td>Entegrasyon</td><td>Önceden kurulu yerel ComfyUI, Spandrel ve SDXL ile doğrulandı. Model ağırlıkları ve ComfyUI kurulum paketine gömülmez. Uygulama bir ücretli API anahtarı istemez.</td></tr></table></div>
{figure('Oyun','Referans tuğla, yükseklik ve yüzey haritaları ile bu test için oluşturulan oyun arayüzü. Parlak derzler yükseklik tahminini ters çevirebilir.')}
<p>Normal vektörünün birim uzunluktan azami sapması 0,006093. DirectX Y terslemesi bir kod değeri içinde doğrulandı. ORM kırmızı kanalda ortam gölgeleme, yeşilde pürüzlülük, mavide sabit metal değerini taşıdı. Haritalar doku kenarlarında karşı kenarı örnekler. 13 piksel döngüsel kaydırmada fark en fazla bir kod değeriydi. <a href="ornekler/atlas.png">Atlas</a> ve <a href="ornekler/atlas.json">kare koordinatları</a> birlikte üretilip dört ikon yeniden ayrıldı. RGBA baytları ve kanal sırası doğrulandı. <a href="ornekler/hud-out.png">Arayüz</a> · <a href="ornekler/hud-pack.png">Kanal paketi</a>.</p>
<h2 id="model">Neden bu modeller?</h2>
<p>Hızlı profil SPAN 2×, dengeli profil Real-ESRGAN General, yüksek ayrıntı Plus 4×, orijinale sadık profil SwinIR-S ve Lanczos harmanı kullanır. Tabloda büyütme modelleri %100 yoğunluktadır. Profil karışımları ayrıca puanlanmadı.</p>
<ul><li><a href="https://github.com/XPixelGroup/HAT">HAT</a> ve <a href="https://github.com/JingyunLiang/SwinIR">SwinIR</a> dikkat tabanlı büyütme seçenekleri. Küçük SwinIR-S ve <a href="https://huggingface.co/kortique/photoview-ai-models">NomosUni SPAN</a> yerel ONNX olarak ölçüldü. HAT için ayrı ağırlık ve 8 GB üzerinde çalışma doğrulaması yok. <a href="https://github.com/chaiNNer-org/spandrel">Spandrel</a> desteklenen PyTorch büyütücüler için ComfyUI üzerinden kullanılıyor.</li>
<li><a href="https://github.com/megvii-research/NAFNet">NAFNet</a> için SIDD ve <a href="https://huggingface.co/opencv/deblurring_nafnet">REDS</a> görevleri ayrı. JPEG için <a href="https://huggingface.co/notaneimu/onnx-image-models">DeJPG SRFormer Light</a> kullanıldı. <a href="https://github.com/swz30/Restormer">Restormer</a> benzer amaçlar için değerlendirildi. Doğrulanmış iki NAFNet yoluyla aynı işleri tekrarlayacağı için bu sürüme alınmadı.</li>
<li><a href="https://github.com/ZhengPeng7/BiRefNet">BiRefNet Lite</a> yüksek çözünürlüklü ek seçenek. Denemede süreç RAM’i 8.589 MiB’a çıktı. Yeni kontrol en az 10 GiB kullanılabilir sistem RAM’i ister. <a href="https://github.com/xuebinqin/DIS">IS-Net</a> alternatif nesne ayırıcı olarak incelendi. Bu deneyde karşılaştırılan üç model dışında bir maske ağı çalıştırılmadı.</li>
<li><a href="https://huggingface.co/sidkonduru/gfpgan-v1.4-onnx">GFPGAN</a> yerel yüz onarımı için eklendi. FFHQ ve StyleGAN2 dahil üçüncü taraf koşulları ticari kullanım öncesi incelenmeli. <a href="https://github.com/sczhou/CodeFormer">CodeFormer</a> özel NTU S-Lab lisansı nedeniyle kataloğa alınmadı. Sadakat ayarı PixForge’daki görüntü harmanlamasıdır.</li>
<li><a href="https://github.com/DepthAnything/Depth-Anything-V2">Depth Anything V2 Small</a> yaklaşık 99 MB ve Apache-2.0. Daha büyük Base, Large ve Giant ağırlıklarının CC BY-NC koşulları nedeniyle Small korundu. Nesneler arası göreli derinliği tahmin eder.</li></ul>
<p>Bu listede çalıştırılmayan alternatiflerin süre veya kalite sıralaması yapılmadı. SPAN ile DeJPG için Helaman ve ONNX dönüşümlerinin atıfları proje içindeki licenses/CC-BY-4.0.txt dosyasında. Model kartlarının işaret ettiği lisanslar, bağımsız ticari kullanım onayı sağlamaz.</p>
<h2>Doğrulama kapsamı</h2>
<p>19 motor ve bütünleşme testi geçti. Ayrı Windows test masaüstünde Qt offscreen ile 18 araçta gerçek önizleme, Türkçe ve İngilizce için 91’er alan, model tablosu, iki tema, sürgü, yan yana görünüm, yakınlaştırma, tam ekran, profil ve geçmiş, kurtarma kopyasından yeniden açma, iki dosyalı dışa aktarma, altı haritalı PBR çıktısı, iptal ve canlı Spandrel sınandı. Dosya seçimleri kontrollü geçici yollarla sağlandı. Dil kontrolü görünür alan ve seçeneklerdeki eksikleri tarar. Tüm hata metinleri ve her düğme kombinasyonu için insan kabulü yapılmadı. İlk yalıtılmış koşularda odak sabitti. Sonraki bazı koşularda başka süreçlere geçiş gözlendi. Test işlemi odak almadı ve giriş masaüstü değişmedi.</p>
<p>Portre, gri fotoğraf ve tuğla <a href="https://scikit-image.org/docs/0.25.x/api/skimage.data.html">scikit-image örneklerinden</a> alındı. Portrede NASA astronotu Eileen Collins yer alır. Fantastik sahne ve anime tramvay bu çalışma için yerel SDXL ile üretildi. Oyun örnekleri test kodunda çizildi. Kullanıcı arşivleri kullanılmadı.</p>
<footer><strong>Ham veriler</strong> &nbsp; <a href="ornekler/measure.json">Model ölçümleri</a> · <a href="ornekler/live_gpu.json">ComfyUI</a> · <a href="ornekler/stress.json">Büyük dosyalar</a> · <a href="ornekler/repeat.json">250 önizleme</a> · <a href="ornekler/consistency.json">CPU ve GPU mutlak farkı</a> · <a href="ornekler/face-dml-rejected.json">Elenen yüz sonucu</a></footer></main></html>"""
    for href in re.findall(r'(?:src|href)="([^"]+)"', html):
        if not href.startswith(("#", "https://")):
            assert (DEST / href).is_file(), href
    report = DEST / "index.html"
    report.write_text(html, encoding="utf8")
    print(report, len(rows), "rows", len(list(folder.iterdir())), "files")


if __name__ == "__main__":
    main()
