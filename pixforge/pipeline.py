"""Arayüz ve toplu işlemler aynı sıralı düzenlemeleri yürütür."""

from PIL import Image
from . import assets, effects as fx, finish, letters, audit
from .files import resize
from .neural import Engine


class Pipeline:
    def __init__(self, device="auto"):
        self.engine = Engine(device)
        self.managed_port = None

    def run(self, im, steps, tick=lambda *_: None):
        self.engine.used.clear()
        for i, step in enumerate(steps):

            def report(v, s):
                tick((i + v) / len(steps), s)

            report(0, step["op"])
            im = self.apply(im, step, report)
            report(1, step["op"])
        return im

    def apply(self, im, p, tick):
        if p.get("hidden"):
            return im
        if p["op"] != "up":
            self.engine.half = False
        from .regions import composite

        self.engine.inference_tick = tick
        try:
            out = self._operation(im, p, tick)
            return composite(im, out, p, self.engine)
        finally:
            self.engine.inference_tick = lambda *_: None

    def _operation(self, im, p, tick):
        op = p["op"]
        engine = self.engine
        if op == "up":
            key = p.get("model", "auto")
            if key == "auto":
                key = fx.recommend(im, p.get("style", "auto"))
            scale = int(p.get("scale", 2))
            if scale not in (2, 4, 8):
                raise ValueError("2×, 4×, 8×")
            strength = p.get("strength", 90) / 100
            if p.get("faithful"):
                strength *= 0.55
            from .regions import preserve

            target = None
            if p.get("custom"):
                from .files import check_size

                target = (p["width"], p["height"])
                check_size(target)
                factor = max(target[0] / im.width, target[1] / im.height)
                if factor > 8 or factor <= 1:
                    raise ValueError("AI · 1× < ölçü / scale ≤ 8×")
                scale = 2 if factor <= 2 else 4 if factor <= 4 else 8
            engine.half = bool(p.get("half", False))
            out = engine.upscale(im, key, scale, strength, tick, p.get("tile", 0))
            if target and target != out.size:
                out = out.resize(
                    target, Image.Resampling.NEAREST if key == "pixel" else Image.Resampling.LANCZOS
                )
            return preserve(im, out, p)
        if op == "repair":
            task = p.get("task", "denoise")
            if task not in ("denoise", "deblur", "jpeg"):
                raise ValueError(task)
            return engine.upscale(im, task, 1, p.get("strength", 85) / 100, tick)
        if op == "enhance":
            base = fx.restore(im, {"mode": "auto", "strength": 38})
            key = p.get("model", "general")
            neural = engine.upscale(base, key, 1, 1, tick)
            return Image.blend(im, neural, p.get("strength", 80) / 100)
        if op == "face":
            return fx.with_alpha(
                im,
                engine.restore_faces(
                    im,
                    p.get("strength", 45) / 100,
                    tick,
                    p.get("method", "gentle"),
                    p.get("fidelity", 0) / 100,
                ),
            )
        if op == "color":
            return fx.with_alpha(im, engine.colorize(im, p.get("strength", 100) / 100))
        if op == "adjust":
            return fx.adjust(im, p)
        if op == "restore":
            return fx.restore(im, p)
        if op == "filter":
            return fx.filters(im, p)
        if op == "geometry":
            return fx.geometry(im, p, engine)
        if op == "resize":
            return resize(im, (p["w"], p["h"]), p.get("how", "fit"))
        if op == "mask":
            return fx.selection(im, p, engine, tick)
        if op == "extend":
            return fx.extend(im, p, engine)
        if op == "smart":
            info = audit.analyse(
                im,
                "synthetic"
                if p.get("kind", "auto") == "auto" and p.get("generated")
                else p.get("kind", "auto"),
                p.get("goal", "balanced"),
            )
            if not info["steps"]:
                return im
            for i, step in enumerate(info["steps"]):
                im = self.apply(im, step, lambda v, s: tick((i + v) / len(info["steps"]), s))
            return im
        if op == "depth":
            return finish.depth(im, p, engine)
        if op == "light":
            return finish.light(im, p, engine)
        if op == "letters":
            return letters.process(im, p, engine)
        if op == "optics":
            return finish.optics(im, p)
        if op == "grade":
            return finish.grade(im, p)
        if op == "pbr":
            return assets.surface(im, p.get("mode", "normal"), p)
        if op == "seam":
            out = assets.seamless(im, p.get("strength", 33))
            if p.get("repeat"):
                from .files import check_size

                check_size((out.width * 2, out.height * 2))
                sheet = Image.new("RGBA", (out.width * 2, out.height * 2))
                for x, y in ((0, 0), (0, 1), (1, 0), (1, 1)):
                    sheet.paste(out, (x * out.width, y * out.height))
                return sheet
            return out
        if op == "alpha":
            out = assets.cleanup(im, p)
            if p.get("trim") and out.getbbox():
                out = out.crop(out.getbbox())
            return out
        if op == "pack":
            return assets.channels(im, p)
        if op == "comfy":
            from .comfy import workflow, request

            engine.reset()
            if not self.managed_port:
                return workflow(im, p, tick)
            try:
                return workflow(im, dict(p, port=self.managed_port), tick)
            finally:
                # Dedicated PixForge process only. Never free an external user's models.
                try:
                    request(self.managed_port, "/free", dict(unload_models=True, free_memory=True))
                except (OSError, ValueError):
                    pass
        raise ValueError(op)


PROFILES = {
    "Hızlı · SPAN 2×|Fast · SPAN 2×": [
        dict(op="up", model="span", scale=2, strength=80)
    ],
    "Dengeli · SPAN, doğal doku|Balanced · SPAN, natural texture": [
        dict(op="up", model="span", scale=2, strength=65, keep_color=True)
    ],
    "Orijinale sadık · SwinIR-S|Faithful · SwinIR-S": [
        dict(op="up", model="swin", scale=4, strength=65, keep_color=True)
    ],
    "Algısal ayrıntı · RealPLKSR|Perceptual detail · RealPLKSR": [
        dict(op="up", model="plk", scale=4, strength=82)
    ],
    "Oyun UI · DAT2, yazı koruma|Game UI · DAT2, preserve lettering": [
        dict(op="up", model="dat", scale=4, strength=52, keep_color=True, protect_text=True)
    ],
    "Texture · MoSR|Texture · MoSR": [
        dict(op="up", model="mosr", scale=4, strength=68, keep_color=True)
    ],
    "Wallpaper · hafif 2×|Wallpaper · light 2×": [
        dict(op="up", model="span", scale=2, strength=58)
    ],
    "Ticari kullanım · SPAN (CC BY 4.0)|Commercial use · SPAN (CC BY 4.0)": [
        dict(op="up", model="span", scale=2, strength=80)
    ],
    "Fantastik · saç ve kıyafet (araştırma)|Fantasy · hair and clothing (research)": [
        dict(
            op="mask",
            source="ai_bodyhair",
            guard_face=True,
            mode="hybrid",
            first="swin",
            second="mosr",
            mix=26,
            amount=62,
            keep_color=True,
            feather=1,
            layer_name="Hair",
        ),
        dict(
            op="mask",
            source="ai_clothes",
            guard_face=True,
            mode="hybrid",
            first="plk",
            second="swin",
            mix=58,
            amount=58,
            keep_color=True,
            feather=1,
            layer_name="Clothing",
        ),
    ],
    "Fırça dokusu · dijital resim|Painterly · brushwork": [
        dict(op="up", model="mosr", scale=4, strength=52, keep_color=True)
    ],
    "Web fotoğrafı · algısal detay|Web photo · perceptual detail": [
        dict(op="up", model="plk", scale=4, strength=72)
    ],
    "Yapay zekâ çizimi · temiz kaynak|AI art · clean source": [
        dict(op="up", model="dat", scale=4, strength=65, keep_color=True)
    ],
    "Portre · yüz korumalı|Portrait · protect face": [
        dict(op="up", model="swin", scale=2, strength=60, protect_faces=True, keep_color=True)
    ],
    "Yazı ve simge · çizgi korumalı|Type & icons · line guard": [
        dict(op="up", model="swin", scale=4, strength=72, protect_lines=True, keep_color=True)
    ],
    "Görsele göre · akıllı|Adaptive · smart": [dict(op="smart", goal="balanced")],
    "Fantastik karakter · yüz korumalı|Fantasy · face protection": [
        dict(op="up", model="swin", scale=4, strength=72, protect_faces=True, keep_color=True)
    ],
    "Oyun UI · ince çizgiler|Game UI · linework": [
        dict(op="up", model="swin", scale=2, strength=90, protect_lines=True, keep_color=True)
    ],
    "Arşiv · hasar azalt|Archive · reduce damage": [
        dict(op="light", mode="damage", threshold=75, strength=70),
        dict(op="repair", task="jpeg", strength=45),
    ],
    "Hibrit · portre dışı|Hybrid · outside face": [
        dict(
            op="mask",
            source="all",
            mode="hybrid",
            first="span",
            second="swin",
            mix=44,
            protect_faces=True,
            keep_color=True,
            amount=68,
        )
    ],
    "Hızlı · SPAN 2×|Fast · SPAN 2×": [dict(op="up", model="span", scale=2, strength=100)],
    "Dengeli · 2×|Balanced · 2×": [dict(op="up", model="general", scale=2, strength=75)],
    "Yüksek ayrıntı · 4×|High detail · 4×": [dict(op="up", model="plus", scale=4, strength=90)],
    "Sadık · SwinIR 4×|Faithful · SwinIR 4×": [
        dict(op="up", model="swin", scale=4, faithful=True, strength=100)
    ],
    "Doğal fotoğraf|Natural photo": [
        dict(op="enhance", strength=60),
        dict(op="up", style="photo", faithful=True),
    ],
    "Gece çekimi|Night shot": [
        dict(op="restore", mode="dark"),
        dict(op="restore", mode="noise", strength=45),
    ],
    "Eski fotoğraf|Archive photo": [dict(op="restore", mode="old"), dict(op="enhance", strength=62)],
    "Oyun dokusu|Game texture": [dict(op="seam"), dict(op="up", model="general", scale=4)],
    "Karakter|Character": [dict(op="up", model="anime"), dict(op="alpha")],
    "Simge|Icon": [dict(op="alpha"), dict(op="resize", w=256, h=256)],
    "Piksel sanatı|Pixel art": [dict(op="up", model="pixel", scale=4)],
    "Anime 4×|Anime 4×": [dict(op="up", model="anime", scale=4)],
    "Portre kesimi|Portrait cutout": [dict(op="mask", mode="cut", source="portrait", edge=True)],
    "Duvar kâğıdı 4K|4K wallpaper": [
        dict(op="geometry", ratio="16:9", smart=True),
        dict(op="resize", w=3840, h=2160),
    ],
}
