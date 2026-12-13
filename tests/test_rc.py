"""Targeted acceptance of RC render identity, colour and the model store."""

import hashlib
from io import BytesIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image

from pixforge import catalog, model_store, projects
from pixforge.files import Cancelled, export, read_image, srgb_profile


class Response(BytesIO):
    url = "https://models.example/weights"

    def __init__(self, content, status, headers):
        super().__init__(content)
        self.status = status
        self.headers = headers


class ReleaseCandidate(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.enterContext(patch.object(catalog, "HOME", self.root))
        self.enterContext(patch.object(projects, "HOME", self.root))

    def test_same_size_source_mask_and_model_invalidate_snapshot(self):
        src, mask = self.root / "source.png", self.root / "mask.png"
        for path in (src, mask):
            Image.new("RGBA", (24, 12), (121, 79, 230, 145)).save(path, compress_level=0)
        chain = [dict(op="mask", mode="hybrid", source="file", first="span", file=str(mask))]
        output = projects.freeze(read_image(src))
        signature = projects.dependencies(src, chain, "cpu")
        record = {"png": output, "inputs": signature}
        self.assertEqual(projects.stored_render(record, src, chain, "cpu").size, (24, 12))
        self.assertIsNone(projects.stored_render(output, src, chain, "cpu"))
        self.assertIsNone(projects.stored_render(record, src, chain, "auto"))
        self.assertIsNone(projects.stored_render(record, src, [dict(chain[0], seed=7)], "cpu"))
        weight = catalog.location("span")
        weight.parent.mkdir()
        weight.write_bytes(b"new weight")
        self.assertIsNone(projects.stored_render(record, src, chain, "cpu"))
        weight.unlink()
        for path in (mask, src):
            old, stat = path.read_bytes(), path.stat()
            Image.new("RGBA", (24, 12), (127, 79, 230, 145)).save(path, compress_level=0)
            self.assertEqual(stat.st_size, path.stat().st_size)
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            self.assertIsNone(projects.stored_render(record, src, chain, "cpu"))
            path.write_bytes(old)

    def test_model_version_change_and_legacy_project(self):
        step = dict(op="up", model="span", scale=2)
        state = dict(steps=[step], redo=[step], weights=projects.model_versions([step]))
        self.assertEqual(projects.changed_model_versions(state), set())
        state["redo_weights"] = [{"span": "previous-version"}]
        self.assertEqual(projects.changed_model_versions(state), {"span"})

    def test_cache_prunes_by_bytes_and_leaves_extracted_assets(self):
        root = self.root / "render-cache"
        assets = self.root / "projects" / ("d" * 64)
        root.mkdir()
        assets.mkdir(parents=True)
        source = assets / "00000.png"
        source.write_bytes(b"keep")
        first, second, protect = [root / (key * 64 + ".png") for key in "abc"]
        for path in (first, second, protect):
            path.write_bytes(bytes(450000))
        os.utime(first, (100, 100))
        os.utime(second, (200, 200))
        foreign = root / "mask.png"
        foreign.write_bytes(b"untouched")
        self.assertEqual(projects.prune(1, [protect, source]), 900000)
        self.assertFalse(first.exists())
        self.assertTrue(second.exists())
        self.assertEqual(projects.prune(0, [protect, source]), 450000)
        self.assertEqual(source.read_bytes(), b"keep")
        self.assertEqual(foreign.read_bytes(), b"untouched")
        self.assertTrue(protect.exists())

    def test_freeze_respects_disabled_and_oversized_cache(self):
        from pixforge.files import write_json

        image = Image.effect_noise((1024, 1024), 40)
        write_json(self.root / "settings.json", {"cache_mb": 0})
        self.assertIsNone(projects.freeze(image))
        write_json(self.root / "settings.json", {"cache_mb": 1})
        rgba = Image.merge("RGBA", (image, image.rotate(90), image.rotate(180), image.rotate(270)))
        self.assertIsNone(projects.freeze(rgba))
        self.assertEqual(list((self.root / "render-cache").glob("*.png")), [])
        key = projects.freeze(image.resize((32, 32)))
        self.assertEqual(projects.thaw(key).size, (32, 32))

    def test_model_storage_move_keeps_existing_runtime_location(self):
        from pixforge import runtimes

        src = self.root / "models"
        src.mkdir()
        weight = src / "span.onnx"
        weight.write_bytes(b"original")
        runtime_root = runtimes.root("cpu")
        runtime_root.mkdir(parents=True)
        target = self.root / "new-store"
        target.mkdir()
        model_store.configure_storage(target, lambda *_: None, copy_existing=True)
        self.assertEqual(catalog.location("span").read_bytes(), b"original")
        self.assertEqual(weight.read_bytes(), b"original")
        self.assertEqual(runtimes.root("cpu"), runtime_root)

    def test_partial_cleanup_keeps_recent_busy_and_complete_files(self):
        root = catalog.models_dir()
        root.mkdir()
        old, recent, busy = (catalog.location(k) for k in ("span", "yunet", "u2netp"))
        targets = [model_store.part_path(path, "a" * 64) for path in (old, recent, busy)]
        for path in targets:
            path.write_bytes(b"partial")
        for path in (targets[0], targets[2]):
            os.utime(path, (100, 100))
        old.write_bytes(b"complete")
        with model_store.model_lock(busy):
            model_store.clean_partials()
        self.assertFalse(targets[0].exists())
        self.assertTrue(all(path.exists() for path in targets[1:]))
        self.assertEqual(old.read_bytes(), b"complete")

    def test_resume_never_promotes_partial_or_corrupt_weight(self):
        data = b"a" * model_store.CHUNK + b"b" * 984
        target = self.root / "test.onnx"
        item = model_store.Resource("https://models.example/weights", hashlib.sha256(data).hexdigest(),
                                    len(data), "Test")
        requests = []

        def network(req, timeout):
            requests.append(req.get_header("Range"))
            if requests[-1]:
                start = model_store.CHUNK
                return Response(data[start:], 206, {"Content-Range": f"bytes {start}-{len(data)-1}/{len(data)}"})
            return Response(data, 200, {"Content-Length": str(len(data))})

        def cancel(value, _):
            if value > 0:
                raise Cancelled()

        with patch.object(model_store, "OPEN", network):
            with self.assertRaises(Cancelled):
                model_store.fetch(item, target, cancel)
            self.assertFalse(target.exists())
            part = model_store.part_path(target, item.sha)
            self.assertEqual(part.stat().st_size, model_store.CHUNK)
            model_store.fetch(item, target, lambda *_: None)
            self.assertEqual(requests[-1], f"bytes={model_store.CHUNK}-")
            self.assertEqual(target.read_bytes(), data)
            self.assertFalse(part.exists())
        with patch.object(model_store, "OPEN", lambda *_args, **_kw: Response(b"x", 200, {"Content-Length": "1"})):
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                model_store.fetch(item, target, lambda *_: None, reinstall=True)
        self.assertEqual(target.read_bytes(), data)

    def test_large_download_uses_contiguous_bounded_ranges(self):
        target = self.root / "large.onnx"
        data = b"abcdefghijkl"
        item = model_store.Resource("https://models.example/weights", hashlib.sha256(data).hexdigest(),
                                    2**30, "Large")
        requests = []

        def network(req, timeout):
            header = req.get_header("Range")
            requests.append(header)
            first = int(header.split("=")[1].split("-")[0])
            last = first + 3
            return Response(data[first:last + 1], 206, {"Content-Range": f"bytes {first}-{last}/12"})

        with patch.object(model_store, "OPEN", network):
            model_store.fetch(item, target, lambda *_: None)
        self.assertEqual(target.read_bytes(), data)
        self.assertEqual([r.split("-")[0] for r in requests], ["bytes=0", "bytes=4", "bytes=8"])

    def test_archive_member_allowlist(self):
        path = self.root / "invalid.pixmodels"
        with ZipFile(path, "w") as z:
            z.writestr("unexpected.txt", b"data")
        with self.assertRaisesRegex(ValueError, "Invalid package entry"):
            model_store.import_pack(path, lambda *_: None)
        self.assertFalse(catalog.models_dir().exists())

    def test_icc_orientation_metadata_and_partial_alpha(self):
        src = self.root / "source.png"
        exif = Image.Exif()
        exif[274] = 6
        Image.new("RGBA", (8, 16), (20, 160, 42, 117)).save(
            src, icc_profile=srgb_profile().tobytes(), exif=exif,
        )
        result = read_image(src)
        self.assertEqual(result.size, (16, 8))
        self.assertEqual(result.getchannel("A").getextrema(), (117, 117))
        dest = export(result, src, dict(dir=self.root, keep=True, profile="source", suffix=""))
        self.assertNotEqual(dest, src)
        with Image.open(dest) as output:
            self.assertEqual(output.getexif()[274], 1)
            self.assertTrue(output.info.get("icc_profile"))
        clean = export(result, src, dict(dir=self.root))
        with Image.open(clean) as output:
            self.assertFalse(output.getexif())
            self.assertTrue(output.info.get("icc_profile"))
