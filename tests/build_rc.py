"""Build Windows x64 release candidates without reading user projects or settings."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest, sha256
from pathlib import Path
import os
import shutil
import subprocess
import uuid
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

from . import build03
from pixforge import __version__, catalog, model_store

ROOT = build03.ROOT
DEST = Path(os.environ['PIXFORGE_RELEASE_OUTPUT']) if os.environ.get('PIXFORGE_RELEASE_OUTPUT') else ROOT.parents[1] / "Artifacts/PixForge-1.0-RC2"
STAGE = catalog.HOME / "rc-build"
PAYLOAD = STAGE / "portable"
PREFIX = "PixForge-1.0-RC2"
MSI_VERSION = "1.0.1"
EDITIONS = {"Lite": (), "Standard": model_store.STANDARD, "Offline": tuple(model_store.REDISTRIBUTABLE)}
WIX_SHA = "6ac824e1642d6f7277d0ed7ea09411a508f6116ba6fae0aa5f2c7daa2ff43d31"
NS = "http://schemas.microsoft.com/wix/2006/wi"
UPGRADE = "80d16f49-77a3-44e5-9473-bc770cb3333b"


def build_core():
    PAYLOAD.mkdir(parents=True, exist_ok=True)
    build03.BUILD = PAYLOAD
    build03.runtime()
    build03.copy_sources()
    for path in (ROOT / "pixforge").glob("*.json"):
        shutil.copyfile(path, PAYLOAD / "pixforge" / path.name)
    shutil.copyfile(ROOT / "tests/rc_acceptance.py", PAYLOAD / "tests/rc_acceptance.py")
    guide = ROOT / "release"
    if guide.is_dir():
        for path in guide.glob("*.md"):
            shutil.copyfile(path, PAYLOAD / path.name)
    write_readme()


def write_readme():
    (PAYLOAD / "Oku.txt").write_text(
        f"PixForge {__version__} · Windows x64\n"
        "PixForge.exe dosyasını aç. Bu dağıtım imzasızdır.\n"
        "Launch PixForge.exe. This distribution is unsigned.\n"
        "Microsoft Visual C++ x64: https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist\n",
        encoding="utf-8-sig",
    )


def files():
    # Widgets and QtSvg are the application UI. Qt Quick source, headers and
    # wheel test fixtures are not used by the Windows runtime.
    skip = ("runtime/site-packages/PySide6/qml/", "runtime/site-packages/PySide6/include/",
            "runtime/site-packages/PySide6/doc/")
    selected = []
    for path in sorted(PAYLOAD.rglob("*")):
        rel = path.relative_to(PAYLOAD)
        name = rel.as_posix()
        if not path.is_file() or path.is_symlink() or name.startswith(skip):
            continue
        if set(rel.parts) & {".local", "__pycache__", "portable-check.txt", ".installed"}:
            continue
        if name.startswith("runtime/site-packages/numpy/") and "tests" in rel.parts:
            continue
        selected.append((name, path))
    return selected


def zip_exact(target, sources, prefix=""):
    with ZipFile(target, "w", ZIP_DEFLATED, compresslevel=3) as z:
        for name, path in sources:
            z.write(path, prefix + name)
    with ZipFile(target) as z:
        bad = z.testzip()
        if bad:
            raise ValueError(bad)


def wix_binaries():
    path = STAGE / "wix314-binaries.zip"
    if model_store.file_sha(path) != WIX_SHA:
        raise ValueError("WiX archive SHA-256")
    return STAGE / "wix"


def token(prefix, text):
    return prefix + sha256(text.encode("utf8")).hexdigest()[:26]


def guid(text):
    return str(uuid.uuid5(uuid.UUID(UPGRADE), text)).upper()


def node(parent, tag, **attrs):
    return ET.SubElement(parent, tag, attrs)


def product_id(edition):
    return guid(__version__ + "/" + edition)


def msi(edition, sources, wix, validate):
    work = STAGE / (DEST.name + '-' + edition)
    work.mkdir(exist_ok=True)
    marker = work / ".installed"
    marker.write_text(f"PixForge {__version__}\n", encoding="ascii")
    ET.register_namespace("", NS)
    root = ET.Element("Wix", xmlns=NS)
    prod = node(root, "Product", Id=product_id(edition), UpgradeCode=UPGRADE,
                Language="1033", Manufacturer="PixForge", Name="PixForge " + edition,
                Version=MSI_VERSION)
    node(prod, "Package", InstallerVersion="500", Platform="x64", InstallScope="perUser",
         InstallPrivileges="limited", Compressed="yes")
    node(prod, "MajorUpgrade", Schedule="afterInstallInitialize",
         DowngradeErrorMessage="A newer version of PixForge is already installed.")
    node(prod, "MediaTemplate", EmbedCab="yes", CompressionLevel="low")
    node(prod, "Icon", Id="ProductIcon", SourceFile=str(build03.CACHE / "pix.ico"))
    node(prod, "Property", Id="ARPPRODUCTICON", Value="ProductIcon")
    node(prod, "Property", Id="WIXUI_INSTALLDIR", Value="INSTALLFOLDER")
    node(prod, "Property", Id="DESKTOPSHORTCUT", Value="1", Secure="yes")
    node(prod, "Property", Id="STARTMENUSHORTCUT", Value="1", Secure="yes")
    node(prod, "UIRef", Id="WixUI_InstallDir")
    info = work / "Setup.rtf"
    info.write_text(
        r"{\rtf1\ansi PixForge 1.0 RC - Windows x64\par This release candidate is unsigned."
        r"\par Python is embedded. License notices are included with the application and model packs.}",
        encoding="ascii",
    )
    node(prod, "WixVariable", Id="WixUILicenseRtf", Value=str(info))
    target = node(prod, "Directory", Id="TARGETDIR", Name="SourceDir")
    local = node(target, "Directory", Id="LocalAppDataFolder")
    programs = node(local, "Directory", Id="LocalPrograms", Name="Programs")
    app = node(programs, "Directory", Id="INSTALLFOLDER", Name="PixForge")
    start_menu = node(target, "Directory", Id="ProgramMenuFolder")
    shortcuts = node(start_menu, "Directory", Id="PixForgeMenu", Name="PixForge")
    desktop = node(target, "Directory", Id="DesktopFolder")
    feature = node(prod, "Feature", Id="ProductFeature", Title="PixForge", Level="1")
    app_dirs = {"": app}
    for name, source in [*sources, (".installed", marker)]:
        parts = Path(name).parts
        for i in range(1, len(parts)):
            parent = "/".join(parts[:i-1])
            key = "/".join(parts[:i])
            if key not in app_dirs:
                app_dirs[key] = node(app_dirs[parent], "Directory", Id=token("D", key), Name=parts[i-1])
        component = token("C", name)
        item = node(app_dirs["/".join(parts[:-1])], "Component", Id=component, Guid=guid(name), Win64="yes")
        node(item, "File", Id=token("F", name), Name=parts[-1], Source=str(source), KeyPath="yes")
        node(feature, "ComponentRef", Id=component)
    for folder, ident, opt in ((shortcuts, "Start", "STARTMENUSHORTCUT"), (desktop, "Desktop", "DESKTOPSHORTCUT")):
        comp = node(folder, "Component", Id=ident, Guid=guid(ident))
        node(comp, "Condition").text = opt + ' = "1"'
        node(comp, "Shortcut", Id="Shortcut" + ident, Name="PixForge", Target="[INSTALLFOLDER]PixForge.exe",
             WorkingDirectory="INSTALLFOLDER")
        if ident == "Start":
            node(comp, "RemoveFolder", Id="RemoveMenu", On="uninstall")
        node(comp, "RegistryValue", Root="HKCU", Key="Software\\PixForge\\Installer",
             Name=ident, Type="integer", Value="1", KeyPath="yes")
        node(feature, "ComponentRef", Id=ident)
    ET.ElementTree(root).write(work / "PixForge.wxs", encoding="utf-8", xml_declaration=True)
    subprocess.run([str(wix / "candle.exe"), "-nologo", "-arch", "x64", "-out", "PixForge.wixobj", "PixForge.wxs"],
                   cwd=work, check=True)
    output = DEST / f"{PREFIX}-{edition}-Windows-x64.msi"
    subprocess.run(
        [str(wix / "light.exe"), "-nologo", "-sice:ICE38", "-sice:ICE64", "-sice:ICE91", "-sice:ICE61", "-spdb", *([] if validate else ["-sval"]),
         "-ext", str(wix / "WixUIExtension.dll"), "-out", str(output), "PixForge.wixobj"],
        cwd=work, check=True,
    )
    return output


def release_checksums():
    sums = []
    for path in sorted(DEST.iterdir()):
        if path.is_file() and path.name != "SHA256SUMS.txt":
            with path.open("rb") as stream:
                sums.append(file_digest(stream, "sha256").hexdigest() + "  " + path.name)
    (DEST / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="ascii")


def source_archive():
    manifest = ("PixForge.cmd", "Kurulum.cmd", "LaMa-CUDA.cmd", "OCR-Kur.cmd", "preflight.py", "requirements.txt", ".gitignore")
    paths = [ROOT / name for name in manifest]
    for folder, exts in (
        ("pixforge", ("*.py", "*.json")), ("tests", ("*.py", "*.cs", "*.html")),
        ("licenses", ("*.txt",)), ("release", ("*.md",)),
    ):
        for ext in exts:
            paths.extend(sorted((ROOT / folder).glob(ext)))
    zip_exact(DEST / (PREFIX + "-Source.zip"), [(f.relative_to(ROOT).as_posix(), f) for f in paths], "PixForge/")


def main():
    parser = ArgumentParser()
    parser.add_argument("--core", action="store_true")
    parser.add_argument("--edition", choices=EDITIONS)
    parser.add_argument("--offline-model", action="append", choices=model_store.REDISTRIBUTABLE)
    parser.add_argument("--parallel", action="store_true")
    args = parser.parse_args()
    DEST.mkdir(parents=True, exist_ok=True)
    if args.core or not (PAYLOAD / "PixForge.exe").is_file():
        build_core()
    if args.core and not args.edition:
        return
    build03.BUILD = PAYLOAD
    build03.copy_sources()
    for path in (ROOT / "pixforge").glob("*.json"):
        shutil.copyfile(path, PAYLOAD / "pixforge" / path.name)
    shutil.copyfile(ROOT / "tests/rc_acceptance.py", PAYLOAD / "tests/rc_acceptance.py")
    for path in (ROOT / "release").glob("*.md"):
        shutil.copyfile(path, PAYLOAD / path.name)
    write_readme()
    sources = files()
    wix = wix_binaries()
    def assemble(edition):
        keys = args.offline_model if edition == "Offline" and args.offline_model else EDITIONS[edition]
        selected = list(sources)
        if keys:
            pack = STAGE / (edition + (".final" if args.parallel else "") + ".pixmodels")
            model_store.export_pack(pack, keys, lambda *_: None)
            shutil.copyfile(pack, DEST / f"{PREFIX}-{edition}.pixmodels")
            selected.append(("PixForge-models.pixmodels", pack))
        target = DEST / f"{PREFIX}-{edition}-Portable-x64.zip"
        zip_exact(target, selected, "PixForge/")
        print(edition, "portable", target.stat().st_size, flush=True)
        packaged = msi(edition, selected, wix, validate=not args.parallel)
        print(edition, "MSI", packaged.stat().st_size, flush=True)

    editions = [args.edition] if args.edition else EDITIONS
    if args.parallel:
        with ThreadPoolExecutor(max_workers=3) as pool:
            for _ in pool.map(assemble, editions):
                pass
    else:
        for edition in editions:
            assemble(edition)
    source_archive()
    release_checksums()


if __name__ == "__main__":
    main()
