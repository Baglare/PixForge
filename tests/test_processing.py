import tempfile
from pathlib import Path
from unittest import TestCase
import numpy as np
from PIL import Image
from pixforge import assets, effects
from pixforge.catalog import location
from pixforge.files import export, read_image, check_size, FORMATS, Cancelled
from pixforge.pipeline import Pipeline


class Processing(TestCase):
    def setUp(self):
        self.raw = np.random.default_rng(30).integers(0, 256, (48, 75, 4), np.uint8)
        self.img = Image.fromarray(self.raw)
        self.pipe = Pipeline("cpu")

    def test_chain(self):
        edits = [
            dict(op="adjust", ev=15, vivid=40, hue=-12),
            dict(op="geometry", angle=90, ratio="1:1"),
            dict(op="up", model="pixel", scale=4),
            dict(op="resize", w=64, h=64),
        ]
        r = self.pipe.run(self.img, edits)
        self.assertEqual(r.size, (64, 64))
        self.assertTrue(np.array_equal(np.asarray(self.img), self.raw))
        for name in ("mono", "cyan", "sepia", "negative", "poster", "vignette", "blur"):
            a = self.pipe.run(self.img, [dict(op="filter", mode=name)])
            self.assertTrue(np.array_equal(np.asarray(a)[:, :, 3], self.raw[:, :, 3]))

    def test_effects(self):
        for name in ("auto", "noise", "jpeg", "old", "dark", "sharp", "deblur"):
            a = effects.restore(self.img, dict(mode=name))
            self.assertFalse(np.array_equal(a, self.img))
            self.assertTrue(np.array_equal(np.asarray(a)[:, :, 3], self.raw[:, :, 3]))
        self.assertEqual(len(effects.palette(self.img)), 8)
        self.assertLessEqual(np.abs(np.asarray(effects.adjust(self.img, {}), int) - self.raw).max(), 1)

    def test_assets(self):
        for k in ("height", "roughness", "normal", "orm", "ao"):
            self.assertEqual(assets.surface(self.img, k, {}).size, self.img.size)
        a = assets.channels(self.img, dict(R="B", A="255"))
        self.assertEqual(a.getchannel("A").getextrema(), (255, 255))
        self.assertTrue(np.array_equal(np.asarray(a)[:, :, 0], self.raw[:, :, 2]))
        self.assertEqual(assets.seamless(self.img, 30).size, self.img.size)
        self.assertEqual(assets.cleanup(self.img, {}).size, self.img.size)
        self.assertEqual(len(list(assets.parts(self.img, "split", dict(columns=3, rows=2, gap=1)))), 6)

    def test_mask(self):
        p = dict(op="mask", mode="cut", source="brush", strokes=[[False, 0.15, [[0.2, 0.2], [0.65, 0.55]]]])
        out = self.pipe.run(self.img, [p])
        self.assertEqual(out.getpixel((0, 0))[3], 0)
        self.assertGreater(out.getpixel((15, 9))[3], 0)
        self.assertRaises(ValueError, self.pipe.run, self.img, [dict(op="mask", source="brush")])

    def test_exports(self):
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / "İstanbul.png"
            self.img.save(source)
            before = source.read_bytes()
            for fmt in FORMATS:
                path = export(self.img, source, dict(dir=d, fmt=fmt, suffix=""))
                self.assertNotEqual(path, source)
                self.assertEqual(read_image(path).size, self.img.size)
            self.assertEqual(source.read_bytes(), before)
            with self.assertRaises(Cancelled):
                export(self.img, source, dict(dir=d), tick=lambda *_: (_ for _ in ()).throw(Cancelled()))
            self.assertFalse(list(Path(d).glob("*.part")))
            written = assets.atlas(
                [source, source],
                [],
                dict(dir=d),
                dict(columns=2, w=32, h=32, gap=2, pixel=True),
                self.pipe.run,
                lambda *_: None,
            )
            self.assertEqual(read_image(written[0]).size, (70, 36))
            self.assertTrue(written[1].is_file())

    def test_boundaries(self):
        self.assertRaises(ValueError, check_size, (25000, 18000))
        self.assertRaises(ValueError, self.pipe.run, self.img, [dict(op="up", model="../x")])
        self.assertRaises(ValueError, self.pipe.run, self.img, [dict(op="geometry", left=70, right=40)])

    def test_metadata_and_names(self):
        from concurrent.futures import ThreadPoolExecutor

        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "photo.jpg"
            exif = Image.Exif()
            exif[315], exif[274] = "test", 6
            self.img.convert("RGB").save(p, exif=exif)
            x = read_image(p)
            self.assertEqual(x.size, (48, 75))
            for fmt in ("PNG", "JPEG", "WEBP", "AVIF"):
                for keep in (True, False):
                    f = export(x, p, dict(dir=d, fmt=fmt, keep=keep))
                    with Image.open(f) as saved:
                        self.assertEqual(saved.getexif().get(315) == "test", keep)
                        self.assertEqual(saved.getexif().get(274, 1), 1)
            with ThreadPoolExecutor(4) as pool:
                out = list(pool.map(lambda _: export(x, p, dict(dir=d, fmt="PNG", suffix="")), range(10)))
            self.assertEqual(len(set(out)), 10)

    def test_retry_and_import(self):
        from unittest.mock import patch
        from pixforge import catalog, neural
        from pixforge.jobs import Job, batch

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.png"
            self.img.save(path)
            job = Job(None)
            args = ([path, Path(d) / "missing.png"], self.pipe, [], dict(dir=d), "single", {})
            results, failed = batch(job, *args)
            self.assertEqual((len(results), len(failed)), (1, 1))
            self.img.save(next(iter(failed)))
            self.assertEqual(batch(job, list(failed), *args[1:])[1], {})
            job.stop.set()
            self.assertRaises(Cancelled, batch, job, *args)
            general = location("general")
            if general.exists():
                with patch.object(catalog, "models_dir", lambda: Path(d)), patch.object(neural, "models_dir", lambda: Path(d)):
                    k = neural.import_sr(general)
                    self.assertTrue(neural.verify(k).is_file())
                    self.assertEqual(self.pipe.run(self.img, [dict(op="up", model=k)]).size, (150, 96))

    def test_comfy_protocol(self):
        import io
        from unittest.mock import patch
        from pixforge.comfy import workflow
        from pixforge.files import write_json

        graph = {
            "1": {"class_type": "LoadImage", "inputs": {"image": "input.png"}},
            "2": {"class_type": "CLIPTextEncode", "inputs": {"text": "a {prompt}"}},
            "3": {"class_type": "SaveImage", "inputs": {"images": ["1", 0], "filename_prefix": "new"}},
        }

        def service(port, route, body=None, *_, **kwargs):
            self.assertEqual(port, 8188)
            if route == "/upload/image":
                self.assertIn(b"image/png", body)
                return dict(name="uploaded.png")
            if route == "/prompt":
                self.assertEqual(body["prompt"]["1"]["inputs"]["image"], "uploaded.png")
                self.assertEqual(body["prompt"]["2"]["inputs"]["text"], "a test")
                self.assertEqual(body["prompt"]["3"]["class_type"], "PreviewImage")
                return dict(prompt_id="42")
            if route == "/history/42":
                return {
                    "42": {"outputs": {"3": {"images": [dict(filename="o.png", subfolder="", type="temp")]}}}
                }
            self.assertTrue(route.startswith("/view?"))
            out = io.BytesIO()
            self.img.save(out, format="PNG")
            return out.getvalue()

        with tempfile.TemporaryDirectory() as d, patch("pixforge.comfy.request", service):
            path = Path(d) / "test.json"
            write_json(path, graph)
            args = (self.img, dict(workflow=path, prompt="test"), lambda *_: None)
            self.assertEqual(workflow(*args).size, self.img.size)
            graph["1"]["class_type"] = "Unsupported"
            write_json(path, graph)
            self.assertRaises(ValueError, workflow, *args)

    def test_real_sr(self):
        if not location("general").is_file():
            self.skipTest("Model is not installed")
        small = self.img.resize((19, 15))
        for n in (2, 4, 8):
            out = self.pipe.run(small, [dict(op="up", model="general", scale=n, tile=64)])
            self.assertEqual(out.size, (19 * n, 15 * n))
            self.assertFalse(
                np.array_equal(np.asarray(out)[:, :, :3], np.asarray(small.resize(out.size))[:, :, :3])
            )
            self.assertLess(out.getchannel("A").getextrema()[0], 255)
