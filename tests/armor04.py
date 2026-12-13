"""Point-prompt study. Coordinates are in the original 768 × 640 frame."""

from pixforge.pipeline import Pipeline
from pixforge.catalog import HOME
from pixforge.files import write_json, read_image
from pixforge.effects import mask_for
from pixforge.projects import pack, stamp, unpack
from pixforge.regions import layer_mask
from .build03 import DEST
import numpy as np
from PIL import Image

D = HOME / "lab04"


def masks():
    p = Pipeline()
    im = read_image(D / "knight.png")
    data = {}
    for key, positive, negative in [
        (
            "armor",
            [(230, 410), (300, 453), (140, 507), (266, 354)],
            [(164, 574), (457, 471), (325, 270), (85, 399), (396, 196)],
        ),
        (
            "cloak",
            [(480, 566), (562, 511), (438, 435), (153, 573)],
            [(490, 465), (294, 395), (363, 564), (423, 255)],
        ),
        ("pendant", [(493, 465), (510, 505)], [(460, 470), (550, 468), (510, 541), (465, 540), (551, 516)]),
    ]:
        strokes = [
            [i, 0.012, [(x / im.width, y / im.height)]]
            for i, pts in [(False, positive), (True, negative)]
            for x, y in pts
        ]
        for j in range(3):
            step = dict(op="mask", source="sam2", shape="point", strokes=strokes, candidate=j)
            mask = mask_for(im, step, p.engine)
            name = f"sam-{key}-{j}"
            mask.save(D / f"{name}.png")
            data[name] = dict(step=stamp(step), area=sum(mask.histogram()[128:]))
    write_json(D / "armor.json", data)
    print([(k, v["area"]) for k, v in data.items()])


if __name__ == "__main__":
    masks()
