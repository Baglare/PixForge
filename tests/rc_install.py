"""Silent MSI installation, repair and removal with disposable per-user data."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys

from .build_rc import STAGE, UPGRADE, guid, product_id


def related_products():
    enum = ctypes.windll.msi.MsiEnumRelatedProductsW
    product = ctypes.create_unicode_buffer(39)
    index = 0
    while True:
        result = enum("{" + UPGRADE + "}", 0, index, product)
        if result == 259:
            return
        if result:
            raise OSError(result, "MsiEnumRelatedProductsW")
        yield product.value
        index += 1


def main():
    p = argparse.ArgumentParser()
    p.add_argument("msi", type=Path)
    p.add_argument("stage", type=Path)
    p.add_argument("--previous", type=Path)
    p.add_argument("--offline", action="store_true")
    p.add_argument("--edition", choices=("Lite", "Standard", "Offline"), default="Lite")
    args = p.parse_args()
    stage = args.stage.resolve()
    assert stage.is_relative_to((STAGE.parent / "rc-check").resolve())
    if list(related_products()):
        raise RuntimeError("A PixForge MSI is already registered. Existing installation was left in place.")
    stage.mkdir(parents=True, exist_ok=False)
    target, data = stage / "installed", stage / "data"
    product = "{" + product_id(args.edition) + "}"
    previous_product = "{" + guid("1.0.0-rc1/" + args.edition) + "}"
    state = ctypes.windll.msi.MsiQueryProductStateW
    if state(product) >= 1 or state(previous_product) >= 1:
        raise RuntimeError("Product already registered")
    exe = Path(os.environ["WINDIR"]) / "System32/msiexec.exe"

    def command(action, *arguments, log=None):
        subprocess.run(
            [exe, "/" + action, *arguments, "/qn", "/norestart", "/L*v", stage / ((log or action) + ".log")],
            check=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=540,
        )

    def isolated(name, *arguments):
        runner = Path(os.environ["USERPROFILE"]) / ".codex/tools/isolated-test.py"
        result = subprocess.check_output(
            [sys.executable, runner, "--log", stage / (name + ".log"), "--cwd", target,
             "--timeout", "240", "--", *arguments], env=env, stderr=subprocess.STDOUT, text=True,
        )
        proof = json.loads(result)
        assert proof["foreground_observable"] and proof["foreground_changes"]["test_job"] == 0, proof
        assert proof["input_desktop_observable"] and not proof["input_desktop_was_test"], proof
        return proof

    env = dict(os.environ, PIXFORGE_HOME=str(data), QT_QPA_PLATFORM="offscreen")
    install_options = ("INSTALLFOLDER=" + str(target), "DESKTOPSHORTCUT=0", "STARTMENUSHORTCUT=0")
    try:
        if args.previous:
            command("i", args.previous.resolve(), *install_options, log="previous-install")
            assert state(previous_product) == 5
            data.mkdir(exist_ok=True)
            (data / "rc1-data.txt").write_bytes(b"previous version data")
        command("i", args.msi.resolve(), *install_options)
        assert state(product) == 5
        if args.previous:
            assert state(previous_product) < 1
            assert (data / "rc1-data.txt").read_bytes() == b"previous version data"
        launcher = target / "PixForge.exe"
        launch = isolated("launcher", launcher, "--self-test")
        portable_proof = (target / "portable-check.txt").read_text(encoding="utf8")
        assert "PNG OK" in portable_proof
        first_run = isolated(
            "first-run", target / "runtime/python.exe", "-B", "-m", "tests.rc_acceptance",
            "--output", stage / "evidence", "--edition", args.edition,
            "--offline" if args.offline else "--online",
        )
        installed_bytes = sum(p.stat().st_size for p in target.rglob("*") if p.is_file())
        data_bytes = sum(p.stat().st_size for p in data.rglob("*") if p.is_file())
        guide = target / "Oku.txt"
        guide_hash = guide.read_bytes()
        guide.unlink()
        command("fp", product)
        assert guide.read_bytes() == guide_hash
        command("x", product)
        assert not launcher.exists() and (data / "settings.json").is_file()
        if args.previous:
            assert (data / "rc1-data.txt").read_bytes() == b"previous version data"
    finally:
        for item in (product, previous_product):
            if state(item) >= 1:
                command("x", item, log="cleanup-" + item[1:9])
    proof = dict(installed=True, repaired=True, uninstalled=True, retained_user_data=True,
                 upgraded_from_rc1=bool(args.previous), installed_bytes=installed_bytes, data_bytes=data_bytes,
                 launcher=portable_proof, foreground_observable=launch["foreground_observable"],
                 launcher_foreground_changed=launch["foreground_changed"],
                 foreground_changed=first_run["foreground_changed"])
    (stage / "msi-proof.json").write_text(json.dumps(proof, indent=2), encoding="utf8")
    print(json.dumps(proof))


if __name__ == "__main__":
    main()
