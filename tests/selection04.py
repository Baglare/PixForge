"""Single approximate, manually traced contour on the character illustration. Not a dataset."""

from pixforge.catalog import HOME
from pixforge.files import write_json
from PIL import Image, ImageDraw
import numpy as np, cv2, shutil

D = HOME / "lab04"


def main():
    refs = {
        "face": [
            (292, 158),
            (306, 128),
            (336, 107),
            (365, 107),
            (399, 126),
            (435, 182),
            (477, 233),
            (501, 241),
            (493, 263),
            (474, 270),
            (463, 305),
            (444, 332),
            (391, 360),
            (353, 365),
            (328, 344),
            (306, 300),
            (290, 246),
            (285, 202),
        ],
        "hair": [
            (222, 416),
            (232, 395),
            (224, 350),
            (237, 303),
            (253, 260),
            (235, 217),
            (253, 180),
            (257, 121),
            (289, 76),
            (334, 49),
            (398, 28),
            (458, 32),
            (504, 60),
            (553, 112),
            (566, 175),
            (578, 208),
            (562, 251),
            (572, 306),
            (548, 343),
            (516, 370),
            (474, 445),
            (456, 497),
            (407, 585),
            (393, 605),
            (393, 639),
            (339, 639),
            (378, 596),
            (393, 553),
            (416, 480),
            (432, 407),
            (472, 347),
            (494, 277),
            (486, 240),
            (446, 212),
            (409, 157),
            (382, 120),
            (350, 103),
            (313, 122),
            (291, 163),
            (286, 203),
            (295, 278),
            (312, 315),
            (301, 380),
            (285, 410),
            (271, 466),
            (229, 520),
            (179, 602),
            (163, 611),
            (153, 640),
            (102, 639),
            (153, 604),
            (165, 559),
            (203, 501),
            (211, 468),
        ],
    }
    stats = []
    for key, points in refs.items():
        ref = Image.new("L", (768, 640))
        ImageDraw.Draw(ref).polygon(points, fill=255)
        ref.save(D / f"manual-{key}.png")
        a = np.asarray(ref) > 127
        for model in ["ai_face", "sam2", "box"] if key == "face" else ["hair", "ai_hair", "ai_bodyhair"]:
            b = np.asarray(Image.open(D / f"character-{model}.png")) > 127
            iou = float((a & b).sum() / (a | b).sum())

            def edge(x):
                return cv2.morphologyEx(x.astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))

            def match(x, y):
                return float(
                    (edge(x) & cv2.dilate(edge(y), np.ones((11, 11), np.uint8))).sum() / max(1, edge(x).sum())
                )

            p, r = match(a, b), match(b, a)
            stats.append(
                dict(
                    region=key,
                    method=model,
                    iou=round(iou, 4),
                    boundaryF5=round(2 * p * r / max(p + r, 1e-8), 4),
                )
            )
    print(stats)
    write_json(D / "contours.json", stats)
    for src, name in [
        (HOME / "lab03/character.png", "character"),
        (HOME / "lab03/gen-61.png", "previous-61"),
        (HOME / "quality/astronaut.png", "astronaut"),
        (HOME / "quality/brick.png", "brick"),
        (HOME / "quality/camera.png", "camera"),
        (HOME / "quality/anime_sample.png", "anime"),
        (HOME / "quality/fantasy.png", "fantasy"),
        (HOME / "quality/pixel-out.png", "pixel"),
        (HOME / "lab03/ocr.png", "hud"),
    ]:
        shutil.copyfile(src, D / f"{name}.png")


if __name__ == "__main__":
    main()
