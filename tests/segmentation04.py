"""Repeat the 36 selection cases from the source PNGs in the report's images/ directory."""

from pixforge.pipeline import Pipeline
from pixforge.effects import mask_for
from pixforge.catalog import HOME
from pixforge.files import read_image, write_json
from tests.gpu_meter import GpuMeter

D = HOME / "lab04"


def main():
    pipe = Pipeline()
    data = []
    for name in ("character", "knight", "grace"):
        im = read_image(D / (name + ".png"))
        for key in [
            "ai_hair",
            "ai_face",
            "ai_skin",
            "ai_eyes",
            "ai_jewels",
            "ai_clothes",
            "ai_back",
            "ai_bodyhair",
            "sam2",
            "box",
            "hair",
            "clothes",
        ]:
            p = dict(op="mask", mode="mask", source=key)
            if key in ("sam2", "box"):
                points = [(0.49, 0.32)] if key == "sam2" else [(0.34, 0.12), (0.65, 0.56)]
                p.update(
                    source="sam2",
                    shape="point" if key == "sam2" else "rect",
                    strokes=[[False, 0.02, points], [True, 0.02, [(0.1, 0.2)]]],
                )
            with GpuMeter() as m:
                mask = mask_for(im, p, pipe.engine)
            mask.save(D / f"{name}-{key}.png")
            data.append(
                dict(
                    image=name,
                    key=key,
                    px=sum(mask.histogram()[128:]),
                    sec=m.elapsed,
                    vram=m.peak,
                    ram=m.ram,
                    settings=p,
                )
            )
        write_json(D / "segmentation.json", data)
    pipe.engine.reset()


if __name__ == "__main__":
    main()
