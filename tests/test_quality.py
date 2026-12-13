"""Uygulamanın gerçek PNG, PBR, oyun varlığı ve hata kurtarma yolları."""

import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
import numpy as np
import cv2

from pixforge import assets
from pixforge.catalog import location, HOME
from pixforge.pipeline import Pipeline
from pixforge.files import read_image, load_json, check_size, write_json
from pixforge.neural import Engine, tile_edge
from pixforge.jobs import batch, Job

OUT = HOME / "quality"


def potion(tint, level):
    sprite = Image.new("RGBA", (32, 32), (247, 0, 196, 0))
    d = ImageDraw.Draw(sprite)
    dark = "#181632"
    d.rectangle((11, 2, 20, 9), dark)
    d.rectangle((13, 3, 18, 7), "#e69a56")
    d.rectangle((14, 3, 17, 5), "#ffe3a3")
    d.rectangle((9, 7, 22, 10), dark)
    d.rectangle((11, 8, 20, 9), "#afc4ea")
    d.rectangle((11, 10, 20, 17), dark)
    d.ellipse((4, 11, 27, 30), dark)
    d.ellipse((6, 13, 25, 28), "#495173")
    d.rectangle((13, 10, 18, 17), "#495173")
    fill = Image.new("RGBA", sprite.size, tint)
    clip = Image.new("L", sprite.size)
    mark = ImageDraw.Draw(clip)
    mark.ellipse((7, 14, 24, 27), 255)
    mark.rectangle((0, 0, 31, level), 0)
    sprite.paste(fill, mask=clip)
    d.line((9, level + 1, 22, level + 1), "#ffecbd")
    d.line((9, 17, 10, 16), "#fcf9ed", 2)
    d.rectangle((8, 19, 9, 21), "#fcf9ed")
    d.line((17, 25, 20, 25), "#231f4a", 1)
    d.point((21, 24), dark)
    return sprite


def game_ui(sprites):
    hud = Image.new("RGBA", (224, 64))
    d = ImageDraw.Draw(hud)
    d.rounded_rectangle((2, 3, 221, 59), 10, (16, 19, 41, 228), "#94836c", 1)
    for i, s in enumerate(sprites):
        x = 11 + i * 52
        d.rounded_rectangle((x - 1, 9, x + 44, 53), 7, "#282841", "#ffc675" if i == 1 else "#525577")
        hud.alpha_composite(s, (x + 6, 11))
        d.rectangle((x + 5, 45, x + 39, 47), "#14142e")
        d.rectangle((x + 5, 45, x + 35 - i * 6, 47), "#89d7c8")
    return hud


class Quality(unittest.TestCase):
    def setUp(self):
        self.pipe = Pipeline()
        OUT.mkdir(exist_ok=True, parents=True)
        self.cells = [
            potion(t, 15 + i * 2) for i, t in enumerate(("#ee4164", "#47edf1", "#ac65f7", "#eeab43"))
        ]

    def test_atlas_split_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            paths = [Path(d) / f"ikon-{i}.png" for i in range(4)]
            for im, path in zip(self.cells, paths):
                im.save(path)
            orphan = Path(d) / "PixForge_pix_atlas.json"
            orphan.write_bytes(b"original")
            cfg = dict(columns=2, rows=2, w=32, h=32, gap=3, pixel=True)
            png, meta = assets.atlas(paths, [], dict(dir=d), cfg, self.pipe.run, lambda *_: None)
            self.assertEqual(orphan.read_bytes(), b"original")
            sheet = read_image(png)
            self.assertEqual(sheet.size, (73, 73))
            self.assertEqual(load_json(meta)["frames"][3]["x"], 38)
            for (_, frame), src in zip(assets.parts(sheet, "split", cfg), self.cells, strict=True):
                self.assertEqual(frame.tobytes(), src.tobytes())
            sheet.save(OUT / "atlas.png")
            write_json(OUT / "atlas.json", {**load_json(meta), "image": "atlas.png"})

    def test_pixel_game_ui_and_pack(self):
        for key, im, scale in [("pixel", self.cells[0], 8), ("hud", game_ui(self.cells), 4)]:
            result = self.pipe.run(im, [dict(op="up", model="pixel", scale=scale)])
            expected = np.asarray(im).repeat(scale, 0).repeat(scale, 1)
            np.testing.assert_array_equal(result, expected)
            im.save(OUT / (key + "-in.png"))
            result.save(OUT / (key + "-out.png"))
            packed = assets.channels(im, dict(R="B", G="A", B="R", A="G"))
            np.testing.assert_array_equal(packed, np.asarray(im)[:, :, [2, 3, 0, 1]])
            for i, (_, layer) in enumerate(assets.parts(packed, "channels", {})):
                np.testing.assert_array_equal(np.asarray(layer)[:, :, 0], np.asarray(packed)[:, :, i])
            packed.save(OUT / (key + "-pack.png"))
            fixed = assets.cleanup(im, dict(low=0, high=255, bleed=True))
            self.assertEqual(fixed.getchannel("A").tobytes(), im.getchannel("A").tobytes())
            mask = np.asarray(im)[:, :, 3] > 0
            np.testing.assert_array_equal(np.asarray(im)[mask], np.asarray(fixed)[mask])
            self.assertFalse(np.any((np.asarray(fixed)[:, :, :3] == [247, 0, 196]).all(axis=2)))

    def test_keep_alpha_selection(self):
        im = game_ui(self.cells)
        out = self.pipe.run(im, [dict(op="mask", mode="cut", source="alpha")])
        self.assertEqual(out.tobytes(), im.tobytes())

    def test_terrain(self):
        im = read_image(OUT / "brick.png") if (OUT / "brick.png").exists() else self.cells[0]
        cfg = dict(metal=31, strength=58, smooth=12)
        maps = dict(assets.parts(im, "pbr", cfg))
        for key, frame in maps.items():
            frame.save(OUT / ("pbr" + key + ".png"))
            self.assertEqual(frame.size, im.size)
        norm = np.asarray(maps["_normal"])[:, :, :3].astype(np.float32) / 127.5 - 1
        err = float(abs(np.linalg.norm(norm, axis=2) - 1).max())
        self.assertLess(err, 0.007)
        other = np.asarray(assets.surface(im, "normal", {**cfg, "dx": True}))
        self.assertLessEqual(
            abs(other[:, :, 1].astype(int) + np.asarray(maps["_normal"])[:, :, 1] - 255).max(), 1
        )
        orm = np.array(maps["_orm"])
        for i, key in enumerate(("_ao", "_roughness")):
            np.testing.assert_array_equal(orm[:, :, i], np.asarray(maps[key])[:, :, 0])
        self.assertTrue((orm[:, :, 2] == 31).all())
        rolled = Image.fromarray(np.roll(np.asarray(im), 13, axis=1))
        for key in ("normal", "ao", "roughness", "height"):
            rolled_result = np.array(assets.surface(rolled, key, cfg)).astype(int)
            self.assertLessEqual(abs(rolled_result - np.roll(np.array(maps["_" + key]), 13, axis=1)).max(), 1)
        print("normal error", round(err, 6))

    def test_batches_retry(self):
        with tempfile.TemporaryDirectory() as d:
            paths = [Path(d) / f"frame{i}.png" for i in range(32)]
            for p in paths:
                self.cells[1].save(p)
            paths[9].write_bytes(b"invalid")

            def run(paths):
                return batch(
                    Job(None),
                    paths,
                    self.pipe,
                    [dict(op="up", model="pixel", scale=4), dict(op="alpha")],
                    dict(dir=d),
                    "single",
                    {},
                )

            done, failed = run(paths)
            self.assertEqual(len(done), 31)
            self.assertEqual(list(failed), [str(paths[9])])
            self.cells[2].save(paths[9])
            done, failed = run(list(failed))
            self.assertEqual((len(done), failed), (1, {}))
            self.assertEqual(len(list(Path(d).glob("*_pix.png"))), 32)
            self.assertFalse(list(Path(d).glob("*.part")))

    def test_oom_control(self):
        self.assertLess(tile_edge("span", 800), tile_edge("span", 4500))
        self.assertLessEqual(tile_edge("swin", 8000, 256), 160)
        attempted = []
        engine = Engine("auto")

        def fail(im, key, scale, strength, tick, edge):
            attempted.append(edge)
            if edge > 64:
                raise MemoryError("simulated")
            return im

        with patch.object(engine, "_load"), patch.object(engine, "_tiles", side_effect=fail):
            engine.upscale(self.cells[0], "span", 2, 1, lambda *_: None, 256)
        self.assertEqual(attempted, [256, 128, 64])
        with patch("pixforge.files.psutil.virtual_memory") as m:
            m.return_value.available = 3 * 2**30
            self.assertRaises(MemoryError, check_size, (9600, 9600))
            self.assertRaises(ValueError, check_size, (12000, 12000))

    @unittest.skipUnless(location("jpeg").exists(), "DeJPG")
    def test_odd_jpeg(self):
        sample = game_ui(self.cells).resize((177, 59))
        out = self.pipe.run(sample, [dict(op="repair", task="jpeg")])
        self.assertEqual(out.size, sample.size)
        self.assertEqual(out.getchannel("A").tobytes(), sample.getchannel("A").tobytes())

    @unittest.skipUnless(location("swin").exists(), "SwinIR")
    def test_swin_rect(self):
        sample = game_ui(self.cells).resize((173, 83))
        for tile in (0, 64):
            out = self.pipe.run(sample, [dict(op="up", model="swin", scale=4, tile=tile)])
            self.assertEqual(out.size, (692, 332))
            self.assertEqual(
                out.getchannel("A").tobytes(),
                sample.getchannel("A").resize(out.size, Image.Resampling.LANCZOS).tobytes(),
            )

    @unittest.skipUnless((OUT / "face-in.png").exists() and location("face").exists(), "GFPGAN fixture")
    def test_fidelity(self):
        im = read_image(OUT / "face-in.png")

        def low(x):
            return cv2.GaussianBlur(np.asarray(x)[:, :, :3].astype(np.float32), (0, 0), 3)

        delta = []
        for level in (0, 100):
            out = self.pipe.run(im, [dict(op="face", method="gfpgan", fidelity=level, strength=90)])
            delta.append(float(np.mean(abs(low(im) - low(out)))))
            out.save(OUT / ("fidelity" + str(level) + ".png"))
        print("low-frequency delta", delta)
        self.assertLess(delta[1], delta[0])
        self.assertLess(delta[0], 1.2)


if __name__ == "__main__":
    unittest.main()
