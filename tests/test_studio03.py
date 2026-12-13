"""0.3 dosya bütünlüğü, renk, maske ve seri çıktı regresyonları."""

import json
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile
import numpy as np
from PIL import Image, ImageDraw, PngImagePlugin
from pixforge import audit, assets, projects
from pixforge.comfy import merge_region
from pixforge.effects import mask_for
from pixforge.files import read_image, load_json
from pixforge.jobs import Job, batch
from pixforge.pipeline import Pipeline


class StudioCase(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.object(projects, "HOME", self.root))
        self.im = Image.new("RGBA", (64, 64), (22, 30, 190, 0))
        ImageDraw.Draw(self.im).rectangle((16, 16, 47, 47), fill=(244, 94, 12, 255))
        self.src = self.root / "s.png"
        self.im.save(self.src)
        self.pipe = Pipeline("cpu")

    def test_detection_metadata(self):
        meta = PngImagePlugin.PngInfo()
        meta.add_text("prompt", "test")
        self.im.save(self.src, pnginfo=meta)
        steps = [dict(op="smart")]
        self.assertTrue(assets.adapt(self.src, steps)[0]["generated"])
        self.assertNotIn("generated", steps[0])
        self.assertEqual(audit.analyse(self.im, path=self.src)["kind"], "synthetic")
        self.assertEqual(audit.analyse(self.im, kind="pixel")["steps"][-1]["model"], "pixel")

    def test_selections(self):
        for shape, pts in (
            ("free", [(0.25, 0.2), (0.78, 0.15), (0.5, 0.8)]),
            ("rect", [(0.75, 0.75), (0.25, 0.25)]),
        ):
            p = dict(source="brush", shape=shape, strokes=[(False, 0.05, pts)])
            m = mask_for(self.im, p, None)
            self.assertEqual((m.getpixel((32, 32)), m.getpixel((0, 0))), (255, 0))
        m = mask_for(
            self.im,
            dict(
                shape="point",
                source="brush",
                strokes=[(False, 0.05, [pt]) for pt in ((0, 0), (0.55, 0.55))] + [(True, 0.05, [(0, 0)])],
            ),
            None,
        )
        self.assertEqual((m.getpixel((32, 32)), m.getpixel((0, 0))), (255, 0))

    def test_mask_exact(self):
        edited = Image.new("RGBA", self.im.size, "white")
        m = self.im.getchannel("A")
        out = merge_region(edited, self.im, m, dict(zone="file", transition=6))
        self.assertEqual(out.getpixel((0, 0)), self.im.getpixel((0, 0)))
        self.assertEqual(out.getpixel((32, 32)), (255, 255, 255, 255))
        self.assertTrue(12 < out.getpixel((17, 17))[2] < 255)

    def test_lut_interpolation(self):
        path = self.root / "swap.cube"
        path.write_text(
            "LUT_3D_SIZE 2\n" + "\n".join(f"{b} {g} {r}" for b in (0, 1) for g in (0, 1) for r in (0, 1)),
            encoding="ascii",
        )
        p = dict(op="grade", mode="lut", lut=str(path), strength=100)
        out = self.pipe.run(self.im, [p])
        np.testing.assert_array_equal(np.array(self.im)[:, :, [2, 1, 0, 3]], np.asarray(out))
        path.write_text("LUT_3D_SIZE 2\n0 0 1", encoding="ascii")
        with self.assertRaises(ValueError):
            self.pipe.run(self.im, [p])

    def test_depth_levels_inversion(self):
        grad = Image.linear_gradient("L").convert("RGBA")
        d = self.pipe.run(grad, [dict(op="depth", existing=True, levels=5, invert=True)])
        self.assertEqual(len(d.getcolors()), 5)
        self.assertEqual(d.getpixel((0, 0))[0], 255)
        out = self.pipe.run(self.im, [dict(op="depth", existing=True, parallax=True, offset=15)])
        self.assertNotEqual(out.tobytes(), self.im.tobytes())

    def test_tree_batch(self):
        sub = self.root / "d"
        sub.mkdir()
        second = sub / "s.png"
        self.im.save(second)
        paths = [str(self.src), str(second)]
        opts = dict(
            dir=str(self.root / "out"),
            prefix="a/b",
            tree=True,
            _root=str(self.root),
            _by_source={paths[1]: [dict(op="up", model="pixel", scale=2)]},
        )
        files, failed = batch(Job(None), paths, self.pipe, [], opts, "single", {})
        self.assertFalse(failed)
        self.assertEqual(
            [f.relative_to(self.root).as_posix() for f in files],
            ["out/a_b_0001_pix.png", "out/d/a_b_0002_pix.png"],
        )
        self.assertEqual([read_image(f).size for f in files], [(64, 64), (128, 128)])
        self.assertEqual(projects.duplicates(paths, lambda *_: None), [("=", *paths)])

    def test_atlas_extrude(self):
        img, manifest = assets.atlas(
            [self.src],
            [],
            dict(dir=self.root),
            dict(w=32, h=32, gap=1, columns=1, pixel=True, trim=True, extrude=3),
            self.pipe.run,
            lambda *_: None,
        )
        frame = load_json(manifest)["frames"][0]
        self.assertEqual(frame["trim"], [16, 16, 48, 48])
        sheet = read_image(img)
        self.assertEqual(sheet.getpixel((3, 3)), (244, 94, 12, 255))
        self.assertEqual(sheet.getpixel((2, 2))[3], 0)
        self.assertEqual(sheet.getpixel((40, 40)), sheet.getpixel((6, 6)))

    def test_pack(self):
        m = self.root / "mask.png"
        self.im.getchannel("A").save(m)
        data = dict(
            paths=[str(self.src)],
            index=0,
            version=1,
            steps=[dict(op="mask", source="file", file=str(m))],
            individual={"0": dict(steps=[dict(op="mask", source="file", file=str(m))])},
        )
        path = self.root / "ok.pixpack"
        projects.pack(path, data, self.im, lambda *_: None)
        m.unlink()
        self.src.unlink()
        state, img = projects.unpack(path, lambda *_: None)
        self.assertEqual(img.tobytes(), self.im.tobytes())
        self.assertTrue(Path(state["steps"][0]["file"]).exists())
        self.assertEqual(state["individual"]["0"]["steps"], state["steps"])
        self.assertEqual(read_image(state["paths"][0]).tobytes(), self.im.tobytes())
        self.assertEqual(str(m), data["steps"][0]["file"])

    def test_reject_traversal_and_cache_corruption(self):
        bad = self.root / "bad.pixpack"
        with ZipFile(bad, "w") as z:
            z.writestr("project.json", json.dumps(dict(paths=["../data.png"], version=1)))
            z.writestr("../data.png", b"x")
            z.writestr("render.png", b"x")
        with self.assertRaises(ValueError):
            projects.unpack(bad, lambda *_: None)
        self.assertFalse((self.root / "data.png").exists())
        key = projects.freeze(self.im)
        self.assertEqual(projects.thaw(key).tobytes(), self.im.tobytes())
        (self.root / "render-cache" / (key + ".png")).write_bytes(b"x")
        self.assertIsNone(projects.thaw(key))
        self.assertIsNone(projects.thaw("../s"))

    def test_cache(self):
        state = [dict(op="up", model="pixel", scale=2)]
        cache = projects.TabCache()
        cache.store(self.src, state, self.im, projects.dependencies(self.src, state))
        self.assertIs(cache.get(self.src, state), self.im)
        self.assertIsNone(cache.get(self.src, []))
        self.src.write_bytes(b"changed")
        self.assertIsNone(cache.get(self.src, state))

    def test_alpha_preserved(self):
        for mode in ("low", "glare", "shadow", "dehaze", "clarity", "sharp", "damage"):
            out = self.pipe.run(self.im, [dict(op="light", mode=mode)])
            self.assertEqual(out.getchannel("A").tobytes(), self.im.getchannel("A").tobytes(), mode)
        actual = audit.compare(self.im, self.im)
        self.assertEqual((actual["psnr"], actual["ssim"], actual["tone"]), (None, 1.0, 0.0))
