"""İmzalanmamış x64 klasör paketi. Yalnız doğrulanmış wheel kayıtları ve gömülü Python."""

import base64
from hashlib import sha256
from importlib.metadata import distribution, distributions
from pathlib import Path
import os
import shutil
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED
from PIL import Image, ImageDraw
from pixforge.catalog import HOME

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT.parents[1] / "Artifacts/PixForge-0.4"
BUILD = DEST / "PixForge-x64"
CACHE = HOME / "lab03"
DIGEST = "ad4961a479dedbeb7c7d113253f8db1b1935586b73c27488712beec4f2c894e6"


def install(d, site):
    print(d.name, d.version, flush=True)
    for f in d.files:
        if not f.hash or "__pycache__" in f.parts or f.name in {"direct_url.json", "INSTALLER", "REQUESTED"}:
            continue
        if ".." in f.parts or f.is_absolute():
            continue
        src = Path(d.locate_file(f))
        dest = site / str(f)
        assert dest.resolve().is_relative_to(site) and src.is_file() and not src.is_symlink(), src
        data = src.read_bytes()
        assert (
            f.hash.mode == "sha256"
            and base64.urlsafe_b64encode(sha256(data).digest()).rstrip(b"=").decode() == f.hash.value
        ), str(f)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)


def runtime():
    runtime = BUILD / "runtime"
    embed = CACHE / "python314.zip"
    if not embed.exists():
        from urllib.request import urlopen

        CACHE.mkdir(exist_ok=True, parents=True)
        with urlopen(
            "https://www.python.org/ftp/python/3.14.3/python-3.14.3-embed-amd64.zip", timeout=60
        ) as r:
            raw = r.read(20_000_000)
        assert sha256(raw).hexdigest() == DIGEST
        embed.write_bytes(raw)
    assert sha256(embed.read_bytes()).hexdigest() == DIGEST
    with ZipFile(embed) as z:
        z.extractall(runtime)
    (runtime / "python314._pth").write_text("python314.zip\n.\nsite-packages\n..\n", encoding="ascii")
    reqs = (ROOT / "requirements.txt").read_text().splitlines()
    for line in reqs + ["shiboken6==6.11.2", "flatbuffers", "protobuf", "mpmath", "sympy", "packaging"]:
        name, _, version = line.partition("==")
        d = distribution(name)
        assert not version or d.version == version
        install(d, runtime / "site-packages")
    ocr = next(d for d in distributions(path=[str(HOME / "ocr/engine")]) if d.name.lower() == "tesserocr")
    assert ocr.version == "2.13.0"
    install(ocr, runtime / "site-packages")
    (BUILD / "OCR-Kur.cmd").write_text(
        '@echo off\ncd /d "%~dp0" || exit /b 1\n"runtime\\python.exe" -B -c "from pixforge.letters import install_data;install_data()" || pause\n',
        encoding="ascii",
    )
    icon = Image.new("RGBA", (256, 256), "#171b23")
    draw = ImageDraw.Draw(icon)
    for color, pts in (
        ("#ff854a", [(2, 3), (15, 3), (22, 10), (9, 10), (9, 21), (2, 21)]),
        ("#ffb871", [(11, 12), (22, 12), (16, 18), (11, 18)]),
    ):
        draw.polygon([(round(x * 256 / 24), round(y * 256 / 24)) for x, y in pts], fill=color)
    icon.save(CACHE / "pix.ico")
    csc = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    subprocess.run(
        [
            str(csc),
            "/nologo",
            "/target:winexe",
            "/platform:x64",
            "/optimize+",
            "/win32icon:" + str(CACHE / "pix.ico"),
            "/out:" + str(BUILD / "PixForge.exe"),
            str(ROOT / "tests/launcher.cs"),
        ],
        check=True,
    )


def copy_sources():
    for path in [
        *(ROOT / "pixforge").glob("*.py"),
        *(ROOT / "licenses").glob("*.txt"),
        ROOT / "tests/__init__.py",
        ROOT / "tests/portable03.py",
    ]:
        dst = BUILD / path.relative_to(ROOT)
        dst.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(path, dst)
    target = BUILD / "pixforge/measurements.json"
    if (ROOT / "pixforge/measurements.json").is_file():
        shutil.copyfile(ROOT / "pixforge/measurements.json", target)
    (BUILD / "Oku.txt").write_text(
        """PixForge 0.4 · Windows x64
ZIP'i yazılabilir bir klasöre çıkart. PixForge.exe ile başlat. Uygulama imzasızdır.
Çekirdek, Qt ve DirectML bu pakettedir. Windows'un Visual C++ x64 çalışma zamanı ve .NET Framework 4.x gerekir.
Modelleri Modeller menüsünden ayrı indir. İsteğe bağlı Türkçe ve İngilizce OCR dil verilerini OCR-Kur.cmd ile kur.
Serbest modeller için PIXFORGE_TORCH_PYTHON değişkeni PyTorch ve Spandrel kurulu güvenilir bir python.exe yolunu gösterebilir.
LaMa için isteğe bağlı hızlandırma: PIXFORGE_CUDA_PYTHON değişkenini kendi güvenilir Python x64 çalıştırıcınıza ayarlayın.
Sınanan ortam Python 3.13, CUDA 13, torch 2.10 ve onnxruntime-gpu 1.32.0. Ayrı pip --target kurulumu için PIXFORGE_CUDA_ORT mutlak dizinini de belirtin.
CPU seçimi işçiyi devre dışı bırakır. CUDA başlatılamazsa LaMa CPU ile çalışır. Bu isteğe bağlı paketleri gömülü Python ortamına kurmayın.
Üretken işlemler kendi yerel ComfyUI kurulumunu ve uyumlu ağırlıkları gerektirir.
Projeleri taşımak için PixPack kullan. Model arşivleri ve diğer sekmelerin işlenmiş önbellekleri pakete girmez.
Ayarlar, önbellek ve model dosyaları bu klasördeki .local altında tutulur. Kullanılan paketlerin lisansları runtime içinde, model bildirimleri licenses altındadır.
""",
        encoding="utf-8-sig",
    )


def package():
    zipfile = DEST / "PixForge-0.4-Windows-x64.zip"
    assert "PNG OK" in (BUILD / "portable-check.txt").read_text(encoding="utf8")
    with ZipFile(zipfile, "w", ZIP_DEFLATED, compresslevel=5) as z:
        for path in sorted(BUILD.rglob("*")):
            if (
                not path.is_file()
                or path.name == "portable-check.txt"
                or ".local" in path.parts
                or "__pycache__" in path.parts
            ):
                continue
            assert not path.is_symlink() and path.resolve().is_relative_to(BUILD)
            z.write(path, path.relative_to(DEST))
    with ZipFile(zipfile) as z:
        assert not z.testzip()
        assert z.read("PixForge-x64/pixforge/window.py") == (ROOT / "pixforge/window.py").read_bytes()
        print(len(z.namelist()), zipfile.stat().st_size, sha256(zipfile.read_bytes()).hexdigest())


if __name__ == "__main__":
    BUILD.mkdir(exist_ok=True, parents=True)
    if "--zip" in sys.argv:
        package()
    else:
        if "--code" not in sys.argv:
            runtime()
        copy_sources()
