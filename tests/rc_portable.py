"""Verify a published ZIP without launching anything on the active desktop."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
from zipfile import ZipFile


def main():
    parser = ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("stage", type=Path)
    parser.add_argument("--edition", required=True, choices=("Lite", "Standard", "Offline"))
    args = parser.parse_args()
    stage = args.stage.resolve()
    stage.mkdir(parents=True, exist_ok=False)
    data = stage / "user-home"
    with ZipFile(args.archive) as archive:
        for entry in archive.infolist():
            path = PurePosixPath(entry.filename)
            if path.parts[0] != "PixForge" or ".." in path.parts or "\\" in entry.filename:
                raise ValueError(entry.filename)
        archive.extractall(stage)
    folder = stage / "PixForge"
    assert not (folder / ".local").exists() and not (folder / ".installed").exists()
    assert (folder / "PixForge-models.pixmodels").is_file() == (args.edition != "Lite")
    payload_bytes = sum(path.stat().st_size for path in folder.rglob("*") if path.is_file())

    runner = Path(os.environ["USERPROFILE"]) / ".codex/tools/isolated-test.py"
    env = dict(os.environ, PIXFORGE_HOME=str(data), QT_QPA_PLATFORM="offscreen")

    def isolated(name, *argv):
        result = subprocess.check_output(
            [sys.executable, runner, "--log", stage / (name + ".log"), "--cwd", folder,
             "--timeout", "420", "--", *argv], env=env, stderr=subprocess.STDOUT, text=True,
        )
        proof = json.loads(result)
        assert proof["foreground_observable"] and proof["foreground_changes"]["test_job"] == 0, proof
        assert proof["input_desktop_observable"] and not proof["input_desktop_was_test"], proof
        return proof

    launcher = isolated("launcher", folder / "PixForge.exe", "--self-test")
    portable_proof = (folder / "portable-check.txt").read_text(encoding="utf8")
    assert "PNG OK" in portable_proof
    first_run = isolated(
        "first-run", folder / "runtime/python.exe", "-B", "-m", "tests.rc_acceptance",
        "--output", stage / "evidence", "--edition", args.edition,
        "--online" if args.edition == "Lite" else "--offline",
    )
    data_bytes = sum(path.stat().st_size for path in data.rglob("*") if path.is_file())
    proof = dict(edition=args.edition, extracted_payload_bytes=payload_bytes, data_bytes=data_bytes,
                 launcher=portable_proof, launcher_foreground_changed=launcher["foreground_changed"],
                 first_run_foreground_changed=first_run["foreground_changed"])
    (stage / "portable-proof.json").write_text(json.dumps(proof, indent=2), encoding="utf8")
    print(json.dumps(proof))


if __name__ == "__main__":
    main()
