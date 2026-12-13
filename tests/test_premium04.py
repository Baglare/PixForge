import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import numpy as np
import cv2
from PIL import Image, ImageCms
from pixforge.files import read_image, native_png, depth_bits
from pixforge.pipeline import Pipeline
from pixforge.regions import layer_mask
from pixforge.semantic import prompts, required
from pixforge.projects import stamp
from pixforge.window import Window
from pixforge.comfy import merge_region
from pixforge.audit import analyse


class Premium(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.src = Image.new("RGBA", (48, 32), (161, 95, 88, 153))
        self.pipe = Pipeline("cpu")

    def test_png16(self):
        path = self.folder / "çığ.png"
        a = np.arange(128 * 128, dtype=np.uint16).reshape(128, 128) * 4
        icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        Image.fromarray(a).save(path, icc_profile=icc)
        self.assertEqual(depth_bits(path), 16)
        self.assertEqual(read_image(path).getpixel((0, 64))[0], 128)
        result = native_png(path, 128, self.folder)
        with Image.open(result) as image:
            np.testing.assert_array_equal(np.array(image), a)
            self.assertNotIn("icc_profile", image.info)
        self.assertNotEqual(result, native_png(path, 128, self.folder))

    def test_png16_preserves_compatible_rgb_profile(self):
        from pixforge.files import png_chunk
        import zlib

        path = self.folder / "rgb16.png"
        a = np.full((8, 12, 3), [4096, 12288, 60000], dtype=np.uint16)
        raw = cv2.imencode(".png", a)[1].tobytes()
        profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        path.write_bytes(raw[:33] + png_chunk(b"iCCP", b"ICC\0\0" + zlib.compress(profile)) + raw[33:])
        result = native_png(path, 12, self.folder)
        with Image.open(result) as image:
            self.assertEqual(image.info["icc_profile"], profile)
        np.testing.assert_array_equal(cv2.imdecode(np.fromfile(result, np.uint8), -1), a)

    def test_png16_gray_alpha_stays_gray_alpha(self):
        from pixforge.files import gray_alpha_png, png_color_type

        path = self.folder / "gray-alpha.png"
        data = np.full((8, 12, 4), [32000, 32000, 32000, 41000], dtype=np.uint16)
        path.write_bytes(gray_alpha_png(data))
        result = native_png(path, 12, self.folder)
        self.assertEqual(png_color_type(result), 4)
        np.testing.assert_array_equal(cv2.imdecode(np.fromfile(result, np.uint8), -1), data)

    def test_png16alpha(self):
        path = self.folder / "alpha.png"
        a = np.zeros((32, 32, 4), np.uint16)
        a[:, :16, 0] = 65535
        a[:, 16:, 2:] = 65535
        cv2.imencode(".png", a)[1].tofile(path)
        result = native_png(path, 64, self.folder)
        b = cv2.imdecode(np.fromfile(result, np.uint8), -1)
        self.assertEqual(b.dtype, np.uint16)
        self.assertEqual(b.shape, (64, 64, 4))
        self.assertFalse(b[:, :, 0].any())

    def test_relight_does_not_light_a_depth_discontinuity_as_a_surface(self):
        depth = self.folder / "depth.png"
        ramp = np.full((48, 128), 32, dtype=np.uint8)
        ramp[:, 64:] = 224
        Image.fromarray(ramp).save(depth)
        image = Image.new("RGBA", (128, 48), (112, 112, 112, 177))
        lit = self.pipe.run(image, [dict(op="light", mode="relight", depthmap=str(depth),
                                        azimuth=0, elevation=30, strength=100)])
        self.assertLessEqual(abs(lit.getpixel((63, 24))[0] - lit.getpixel((30, 24))[0]), 1)
        self.assertEqual(lit.getchannel("A").getextrema(), (177, 177))

    def test_coverage(self):
        path = self.folder / "guard.png"
        m = Image.new("L", self.src.size)
        m.paste(255, (0, 0, 18, 32))
        m.save(path)
        step = dict(op="adjust", light=40, guard_file=str(path), opacity=50)
        edited = self.pipe.run(self.src, [step])
        self.assertEqual(edited.getpixel((1, 1)), self.src.getpixel((1, 1)))
        self.assertNotEqual(edited.getpixel((42, 1)), self.src.getpixel((42, 1)))
        self.assertTrue(np.all(np.array(edited)[:, :, 3] == 153))
        self.assertEqual(layer_mask(self.src, step, self.pipe.engine).getextrema(), (0, 128))
        maskstep = dict(op="mask", mode="hybrid", source="all", amount=80, opacity=50, shield=str(path))
        self.assertEqual(layer_mask(self.src, maskstep, self.pipe.engine).getextrema(), (0, 102))

    def test_hidden_skips_model(self):
        self.assertIs(self.src, self.pipe.run(self.src, [dict(op="up", model="missing", hidden=True)]))

    def test_sam(self):
        p = dict(shape="rect", strokes=[[False, 0.01, [(0.9, 0.7), (0.1, 0.2)]], [True, 0.01, [(0.8, 0.6)]]])
        coords, labels = prompts(p, (100, 200))
        np.testing.assert_allclose(coords[0], [[10, 40], [90, 140], [80, 120]])
        self.assertEqual(labels.tolist(), [[2, 3, 0]])
        with self.assertRaises(ValueError):
            prompts({}, (512, 512))
        self.assertEqual(set(stamp(dict(op="mask", source="sam2"))["weights"]), set(required("sam2")))
        self.assertEqual(required("ai_eyes"), ["parse"])

    def test_layer_validation(self):
        for k, v in [
            ("opacity", 101),
            ("layer_blur", -1),
            ("candidate", 3),
            ("guard_file", "https://invalid"),
            ("layer_file", "//server/file"),
        ]:
            with self.assertRaises(ValueError):
                Window.validate_step(dict(op="adjust", **{k: v}))

    def test_outpaint(self):
        im = self.src.copy()
        mask = Image.new("L", im.size, 255)
        mask.paste(0, (6, 6, 42, 26))
        out = merge_region(Image.new("RGBA", im.size, "red"), im, mask, dict(zone="expand", transition=3))
        self.assertEqual(im.crop((6, 6, 42, 26)).tobytes(), out.crop((6, 6, 42, 26)).tobytes())

    def test_no_double_processing(self):
        im = Image.fromarray(np.tile(np.linspace(18, 234, 1400, dtype=np.uint8), (1100, 1))).convert("RGBA")
        self.assertEqual(analyse(im, kind="ui", goal="faithful")["steps"], [])
