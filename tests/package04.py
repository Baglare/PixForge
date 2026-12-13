"""Create a clean source archive, verify Windows payloads and generate SHA-256 checksums."""

import hashlib, json
from zipfile import ZipFile, ZIP_DEFLATED
from .build03 import DEST, ROOT, BUILD
from pixforge.catalog import CATALOG, location


def main():
    sources = [
        ROOT / name
        for name in (
            "PixForge.cmd",
            "LaMa-CUDA.cmd",
            "Kurulum.cmd",
            "OCR-Kur.cmd",
            "preflight.py",
            "requirements.txt",
            ".gitignore",
        )
    ]
    for folder, patterns in [
        ("pixforge", ["*.py", "measurements.json"]),
        ("tests", ["*.py", "*.html", "launcher.cs"]),
        ("licenses", ["*.txt"]),
    ]:
        for pattern in patterns:
            sources.extend(sorted((ROOT / folder).glob(pattern)))
    archive = DEST / "PixForge-0.4-Windows-Kaynak.zip"
    with ZipFile(archive, "w", ZIP_DEFLATED) as z:
        for file in sources:
            assert not file.is_symlink() and file.resolve().is_relative_to(ROOT)
            z.write(file, "PixForge/" + file.relative_to(ROOT).as_posix())
    with ZipFile(archive) as z, ZipFile(DEST / "PixForge-0.4-Windows-x64.zip") as dist:
        assert z.testzip() is None and dist.testzip() is None
        for file in sources:
            name = file.relative_to(ROOT).as_posix()
            assert z.read("PixForge/" + name) == file.read_bytes()
            if name.startswith("pixforge/"):
                assert (
                    dist.read("PixForge-x64/" + name) == file.read_bytes() == (BUILD / name).read_bytes()
                ), name
        # The verified ORT wheel ships three tiny arithmetic / iris examples.
        # Compare them to the installed distribution, never exempt user weights.
        from importlib.metadata import distribution

        ort = distribution("onnxruntime-directml")
        demos = {}
        for f in ort.files:
            if str(f) in {
                "onnxruntime/datasets/logreg_iris.onnx",
                "onnxruntime/datasets/mul_1.onnx",
                "onnxruntime/datasets/sigmoid.onnx",
            }:
                content = f.locate().read_bytes()
                assert len(content) < 1024
                demos["PixForge-x64/runtime/site-packages/" + str(f)] = content
        assert len(demos) == 3 and all(dist.read(k) == v for k, v in demos.items())
        for package in (z, dist):
            assert all(
                "/.local/" not in name
                and "/.venv/" not in name
                and not name.lower().endswith((".pt", ".pth", ".safetensors", ".onnx", ".onnx.data"))
                for name in package.namelist()
                if not (package is dist and name in demos)
            )
        print("SOURCE", len(z.namelist()), "BINARY", len(dist.namelist()))
    checks = []
    for file in sorted(DEST.glob("PixForge-0.4-*")):
        if file.is_file():
            with file.open("rb") as f:
                checks.append(hashlib.file_digest(f, "sha256").hexdigest() + "  " + file.name)
    assert len(checks) == 6
    (DEST / "SHA256SUMS.txt").write_text("\n".join(checks) + "\n", encoding="ascii")
    print("SHA256", len(checks))
    installed = 0
    for key, m in CATALOG.items():
        if location(key).is_file():
            with location(key).open("rb") as f:
                assert hashlib.file_digest(f, "sha256").hexdigest() == m.sha, key
            installed += 1
    print("MODELS SHA-256", installed, "of", len(CATALOG))


if __name__ == "__main__":
    main()
