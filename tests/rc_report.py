import base64
from html import escape
import json
from pathlib import Path
import re
import shutil
from zipfile import ZIP_DEFLATED, ZipFile

from pixforge import catalog, model_store
from .build_rc import DEST, PREFIX, ROOT, STAGE, release_checksums

CHECK = ROOT / ".local/rc-check"
DOCS = ROOT / "release"


def read(path, default):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else default


def catalogue():
    lines = ["# PixForge 1.0 RC · Model kataloğu ve lisanslar", "",
             "Sabit kaynak ve SHA-256, indirilen ağırlığın tam kimliğini gösterir. "
             "Kaynak kodunun lisansı tek başına ağırlıkların ticari kullanım veya dağıtım iznini kanıtlamaz.", ""]
    for label, keys in model_store.GROUPS.items():
        ids = model_store.expand(keys)
        size = sum(catalog.CATALOG[k].mb for k in ids)
        lines.append(f"- **{label.split('|')[0]}** · {size:.1f} MB · " + ", ".join(ids))
    lines.extend(["", "Üretken işlem, kullanıcı tarafından seçilen güvenilir yerel ComfyUI ve desteklenen checkpoint ile çalışır. SDXL ağırlıkları dağıtıma dahil değildir.", ""])
    for key, model in catalog.CATALOG.items():
        verified = model_store.REDISTRIBUTABLE.get(key)
        commercial = "Doğrulandı" if verified else "Ağırlık koşulları ayrıca incelenmeli"
        if key in ("parse", "garment", "pixlrelight_renderer_int4", "pixldata"):
            commercial = "Kısıtlı veya belirsiz"
        lines.extend([
            "## " + model.label, "",
            f"- İşlem ve boyut · {model.kind}, yaklaşık {model.mb:.2f} MB",
            f"- Lisans · {model.license}",
            f"- Ticari kullanım · {commercial}",
            "- Yeniden dağıtım · " + ("İzinli, atıf gerekli" if verified else "RC paketlerine alınmaz"),
            "- Atıf · " + (verified[1] if verified else "Kaynağın bildirimini incele"),
            f"- {catalog.DESCRIPTIONS[key].split('|')[0]}",
            f"- [Kaynak]({model.source}) · [Sabit ağırlık sürümü]({model.url})",
            f"- SHA-256 · {model.sha}", "",
        ])
    DOCS.mkdir(exist_ok=True)
    (DOCS / "Model-Katalogu-ve-Lisanslar.md").write_text("\n".join(lines), encoding="utf8")


def add_assets():
    assets = {}
    for folder, files in {
        "evidence-c": ("acceptance.json", "Source.png", "SPAN.png", "Source-CPU.png"),
        "compare": ("comparison.json", "0.4-SPAN.png", "RC-SPAN.png"),
        "measure": ("transfer.json", "imaging.json", "4K-SPAN.png", "8K-SPAN.png"),
    }.items():
        assets.update({f"kanit/{name}": CHECK / folder / name for name in files if (CHECK / folder / name).is_file()})
    for path in sorted(CHECK.glob("msi-*/msi-proof.json")):
        assets[f"kanit/{path.parent.name}.json"] = path
        other = path.parent / "evidence/acceptance.json"
        if other.is_file():
            assets[f"kanit/{path.parent.name}-ilk-kullanim.json"] = other
    for name in ("runtime-cpu.log", "spandrel-warm.log", "unit-final.txt", "qt-isolated-c.log", "comfy-reuse.json", "missing-auto.json", "lean-portable-proof.txt", "ocr-proof.json"):
        path = CHECK / name
        if path.is_file():
            assets[f"kanit/{name}"] = path
    portable = CHECK / "offline-final-evidence/acceptance.json"
    if portable.is_file():
        assets["kanit/offline-portable.json"] = portable
    for name in ("perf.json", "scores.json", "gen.json", "lighting.json", "segmentation.json"):
        path = ROOT / ".local/lab04" / name
        if path.is_file():
            assets[f"0.4-tarihsel/{name}"] = path
    return assets


def main():
    catalogue()
    pack = STAGE / "Offline.final.pixmodels"
    if pack.is_file():
        shutil.copyfile(pack, DEST / (PREFIX + "-Offline.pixmodels"))
    assets = add_assets()
    files = sorted(path for path in DEST.iterdir()
                   if path.suffix in (".msi", ".zip", ".pixmodels") and "Rapor" not in path.name)
    rows = "".join(f"<tr><td>{escape(f.name)}</td><td>{f.stat().st_size/1e6:.1f} MB</td></tr>" for f in files)
    guides = sorted(DOCS.glob("*.md"))
    nav = "".join(f'<li><a href="{escape(p.name)}">{escape(p.stem.replace("-", " "))}</a></li>' for p in guides)
    links = "".join(f'<li><a href="{escape(name)}">{escape(name)}</a></li>' for name in assets)
    figures = "".join(
        f'<figure><img src="{escape(name)}" alt="{escape(Path(name).stem)}"><figcaption>{escape(Path(name).stem)}</figcaption></figure>'
        for name in assets if name.endswith(".png") and "Source" not in name
    )
    tested = read(CHECK / "evidence-c/acceptance.json", {})
    large = read(CHECK / "measure/imaging.json", [])
    transfer = read(CHECK / "measure/transfer.json", {})
    diff = read(CHECK / "compare/comparison.json", {})
    msi = sorted(CHECK.glob("msi-*/msi-proof.json"))
    msi_text = ("MSI kurulumu, onarım, kaldırma ve veri koruma izole test yolunda geçti."
                if msi else "Tamamlanmış MSI yaşam döngüsü kanıtı bulunmuyor.")
    checks = [
        ("İlk kullanım", "Boş veri klasörü, iki dil, erteleme ve yeniden açma, CPU/DirectML ve gerçek SPAN. Ortam depoları model konumuyla ortak kök kullanır."),
        ("Model yönetimi", "HTTPS 206 ile devam, bozuk ağırlığı onarma, indirme sonrası işlemi tamamlama ve çevrimdışı paket. Model geri alma ve uzaktan sürüm kontrolü açık."),
        ("Windows", "Üç MSI ve üç taşınabilir ZIP üretildi. Lite üzerinde kurulum ve ilk kullanım koşuldu. Offline ZIP üzerinde ilk kullanım koşuldu. Standard paketin içerik ve SHA-256 denetimi yapıldı. Temiz VM ve kısayolların görünür kabulü açık."),
        ("Projeler", "0.4 örnek projesi ve ayarları, PixPack ve içerik değişiminde geçersizleştirme geçti. Kullanıcının bütün eski proje arşivi üzerinde geçiş kampanyası yapılmadı."),
        ("Renk ve alfa", "ICC etiketleme, sRGB çalışma alanı, EXIF yönü, alfa, metadata ve 16 bit PNG hedefli otomatik testlerde kapsandı. Farklı ekran ICC profilleriyle görsel kabul açık."),
        ("Kararlılık", "4K/8K DirectML, izole CPU PyTorch, sıcak Spandrel ve bağımsız ComfyUI denendi. CUDA 13 kurulumu, gerçek AMD/Intel ve saatlerce dayanıklılık açık."),
        ("Görüntü kalitesi", "Aynı SPAN girdisi için piksel farkı raporlandı. Outpainting dikişi, PIXLRelight halesi ve ayrıntılı maske kenarlarında yeni bir kalite kabulü yapılmadı."),
        ("Arayüz", "Qt offscreen bağlamında iki dil ve normal işlem yolları denendi. Görünür Windows DPI, erişilebilirlik ve bütün araçların uçtan uca kabulü açık."),
        ("Güvenlik ve lisans", "Sabit SHA-256, HTTPS, izinli ZIP girdileri, ayrı işçi ve bilinen lisans bildirimleri. İmza ve bağımsız üretim güvenlik incelemesi açık."),
        ("Çevrimdışı çalışma", "Yerel model paketi ile ağ isteği gerektirmeyen işlem akışı ve çıkış sınandı. İşletim sistemi seviyesinde interneti kesen bir kabul koşusu yapılmadı."),
    ]
    acceptance = "".join(f"<tr><th scope='row'>{escape(area)}</th><td>{escape(result)}</td></tr>" for area,result in checks)
    sizes = "".join(f'<li>{job["case"]} · {job["seconds"]} sn · RGBA alfa korundu</li>' for job in large)
    download = (f'<p>SPAN 262.144 baytta durduruldu. İkinci istek HTTP {transfer["requests"][1]["status"]} ile '
                'kaldığı yerden devam etti. Bozuk ağırlık onarıldı.</p>' if transfer else "")
    if (CHECK / "missing-auto.json").is_file():
        download += "<p>Modeli hiç kurulu olmayan bir düzenleme oturumu onaydan sonra SPAN’ı indirdi ve işlem 64 × 64 çıktıyla otomatik tamamlandı.</p>"
    if (CHECK / "comfy-reuse.json").is_file():
        download += "<p>Mevcut ComfyUI 0.15.1 ayrı yerel süreçte yeniden kullanıldı. RealESRGAN 4× çıkarımı 192 × 192 çıktı verdi ve alfa korundu.</p>"
    if (CHECK / "ocr-proof.json").is_file():
        download += "<p>Gömülü OCR işçisi Türkçe ve İngilizce dil verilerini kurdu ve İngilizce test görselinden PIXFORGE OCR metnini okudu.</p>"
    comparison = (f'<p>Aynı kontrollü UI girdisi ve SPAN ile 0.4 ve RC arasındaki en büyük kanal farkı '
                  f'{diff["max_channel_delta"]}. Alfa eşleşti. Bu deney genel kalite kıyaslaması değildir.</p>' if diff else "")
    unit = CHECK / "unit-final.txt"
    raw = unit.read_bytes() if unit.is_file() else b""
    unit_text = raw.decode("utf-16" if raw.startswith(b"\xff\xfe") else "utf8", errors="replace")
    n = re.search(r"Ran (\d+) tests in ([\d.]+)s", unit_text)
    unit_result = f"{n[1]} otomatik test geçti ({n[2]} sn)." if n and "\nOK" in unit_text else "Otomatik test kaydı aşağıda."
    rt = CHECK / "runtime-cpu.log"
    runtime = rt.read_bytes() if rt.is_file() else b""
    runtime_note = runtime.decode("utf-16" if runtime.startswith(b"\xff\xfe") else "utf8", errors="replace").strip()
    torch = ('<p>İzole PyTorch doğrulandı · ' + escape(runtime_note) + '</p>') if runtime_note.startswith("2.10.0+cpu") else ""
    html = f'''<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PixForge 1.0 RC · Sürüm raporu</title>
<style>:root{{color-scheme:dark;background:#131a27;color:#ecf1f9;font:16px/1.55 system-ui,sans-serif}}
body{{max-width:960px;margin:auto;padding:40px 22px}}h1{{font-size:clamp(2.4rem,7vw,4.2rem);margin:0}}h2{{margin:2em 0 .5em;color:#ff955c}}
a{{color:#ffb685}}a:focus-visible{{outline:2px solid}}table{{border-collapse:collapse;width:100%}}td,th{{padding:.55rem;border-bottom:1px solid #34405a;text-align:left}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:1rem}}figure{{margin:0;padding:8px;background:#202b3f}}img{{width:100%}}</style>
<main><h1>PixForge 1.0 RC</h1><p>Windows x64 · 14 Aralık 2026 · imzasız dağıtım</p>
<h2>Dağıtım</h2><table><thead><tr><th>Dosya</th><th>Boyut</th></tr></thead><tbody>{rows}</tbody></table>
<p>Lite modelleri isteğe bağlı indirir. Standard SPAN ve YuNet içerir. Offline ayrıca RealPLKSR, MoSR ve DAT2 içerir.</p>
<h2>Kabul sonuçları</h2>
<p>{escape(unit_result)} {escape(tested.get("setup_proof", ""))}. {escape(msi_text)}</p>
<p>İlk zorlamalı MSI onarımı 360 saniye sınırına ulaştı. Yeniden sınamada yalnız eksik dosyaları geri yükleyen onarım modu kullanıldı.</p>
<p>Test bilgisayarı RTX 4060 Laptop ve yaklaşık 32 GB RAM içeriyor. Uygulama yeni veri klasöründe ve ayrı Windows masaüstünde Qt offscreen ile sınandı. Temiz bir Windows VM kullanılmadı.</p>
{download}{torch}<ul>{sizes}</ul>
<h2>Görsel karşılaştırma</h2>{comparison}<div class="grid">{figures}</div>
<p>0.4 tarihsel ölçümleri kendi klasöründedir. RC’ye ait yeni ölçümler kanıt klasöründedir.</p>
<h2>Kabul kapsamı</h2><table><thead><tr><th>Alan</th><th>Kanıt ve kapsam</th></tr></thead><tbody>{acceptance}</tbody></table>
<h2>Final için açık işler</h2><ul>
<li>Temiz Windows, gerekli Visual C++ dosyaları, kod imzalama ve AMD/Intel model çıkarımı.</li>
<li>Otomatik ComfyUI/SDXL ve LaMa CUDA kurulumu. NVIDIA CUDA 13 PyTorch paketinin uçtan uca kurulumu.</li>
<li>Model sürümü geri alma ve uzaktan imzalı sürüm güncellemesi.</li>
<li>Outpainting dikişleri, relight halesi ve ince maske kenarları için gerçek fotoğraf karşılaştırması. Görünür DPI ve klavye kabulü, çok saatli dayanıklılık.</li></ul>
<h2>Belgeler ve ham sonuçlar</h2><ul>{nav}{links}</ul>
<p><a href="https://openmodeldb.info/models/2x-NomosUni-span-multijpg">SPAN ağırlığı</a> · <a href="https://huggingface.co/kortique/photoview-ai-models">ONNX dönüşümlerinin lisans kaynakları</a></p>
</main></html>'''
    report = DEST / (PREFIX + "-Rapor.html")
    standalone = html.replace(nav + links, f'<li>Belgeler ve ham sonuçlar <a href="{PREFIX}-Rapor.zip">çevrimdışı rapor ZIP’inde</a>.</li>')
    for name, path in assets.items():
        if name.endswith(".png"):
            data = base64.b64encode(path.read_bytes()).decode("ascii")
            standalone = standalone.replace(f'src="{escape(name)}"', f'src="data:image/png;base64,{data}"')
    report.write_text(standalone, encoding="utf8")
    archive = DEST / (PREFIX + "-Rapor.zip")
    with ZipFile(archive, "w", ZIP_DEFLATED) as z:
        z.writestr("index.html", html)
        for path in guides:
            z.write(path, path.name)
        for name, path in assets.items():
            z.write(path, name)
        for path in (ROOT / "licenses").glob("*.txt"):
            z.write(path, "licenses/" + path.name)
        source = DEST / (PREFIX + "-Source.zip")
        if source.is_file():
            z.write(source, source.name)
    with ZipFile(archive) as z:
        assert z.testzip() is None
        for href in re.findall(r'(?:href|src)="([^"]+)"', html):
            assert href.startswith("https://") or href in z.namelist(), href
    release_checksums()


if __name__ == "__main__":
    main()
