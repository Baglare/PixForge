"""Gerçek ağırlıklarla bölgesel renk, yüz ve yazı koruması."""

from PIL import Image, ImageFilter
import numpy as np
from pixforge.catalog import HOME
from pixforge.pipeline import Pipeline
from pixforge.files import read_image, write_json
from pixforge import audit, letters, regions, assets
from .gpu_meter import GpuMeter


def main():
    lab = HOME / "lab03"
    pipe = Pipeline()
    data = {}

    def case(name, im, steps):
        with GpuMeter() as meter:
            out = pipe.run(im, steps)
        out.save(lab / (name + ".png"))
        data[name] = dict(
            sec=meter.elapsed, vram=meter.peak, models=pipe.engine.used.copy(), **audit.compare(im, out)
        )
        print(name, data[name], flush=True)
        return out

    im = read_image(lab / "character.png")
    face = regions.face_area(im, "faces")
    face.save(lab / "face-lock.png")
    s = dict(
        op="mask",
        source="all",
        mode="hybrid",
        first="span",
        second="swin",
        mix=40,
        protect_faces=True,
        keep_color=True,
        amount=90,
    )
    out = case("hybrid", im, [s])
    a = np.asarray(im)
    delta = np.abs(a.astype(int) - np.asarray(out))
    protected = np.array(face.filter(ImageFilter.GaussianBlur(2))) == 255
    assert protected.sum() > 5000 and not delta[protected].any()
    assert delta.max() > 5 and (delta > 0).sum() > 1000
    data["hybrid"].update(protected=int(protected.sum()), changed=int((delta.max(2) > 0).sum()))
    Image.fromarray(np.uint8(np.minimum(delta[:, :, :3] * 10, 255))).save(lab / "residual.png")
    for name in ("hair", "skin", "clothes", "background"):
        current = case(name, im, [dict(op="mask", source=name, mode="mask", feather=3)])
        assert current.getextrema()[0][1] > 160
    img = im.resize((384, 320))
    case("lit", img, [dict(op="light", mode="relight", azimuth=65, ambient=48, warm=30, strength=62)])
    case("layers", img, [dict(op="depth", levels=6, smooth_depth=6)])
    case("parallax", img, [dict(op="depth", parallax=True, offset=-21)])
    case(
        "transfer",
        img,
        [dict(op="grade", mode="transfer", reference=str(lab / "anime-ref.png"), strength=73)],
    )
    ui = read_image(lab / "ocr.png")
    text = letters.text_of(letters.recognize(ui, confidence=25))
    print(text)
    assert "Bölüm" in text and "Save" in text and "Çağı" in text
    label = case(
        "ocr-edit", ui, [dict(op="letters", mode="replace", match="17", content="24", ink="#91e7dd", pad=3)]
    )
    changed = np.any(np.asarray(ui) != np.asarray(label), axis=2)
    assert changed.sum() > 50 and not changed[:75, :].any()
    data["ocr-edit"]["text"] = text
    mask = letters.mask(ui, {})
    label = case(
        "ocr-protected",
        ui,
        [dict(op="up", model="swin", custom=True, width=896, height=237, protect_text=True)],
    )
    assert label.size == (896, 237)
    lock = np.asarray(mask.resize(label.size, Image.Resampling.LANCZOS)) == 255
    assert lock.any() and np.array_equal(
        np.asarray(ui.resize(label.size, Image.Resampling.LANCZOS))[lock], np.asarray(label)[lock]
    )
    data["ocr-protected"]["protected"] = int(lock.sum())
    pic = read_image(lab / "texture-ref.png")
    case("tile", pic, [dict(op="seam", strength=30, repeat=True)])
    for tag, piece in assets.parts(pic, "pbr", {"strength": 43, "metal": 0}):
        piece.save(lab / ("map" + tag + ".png"))
    pipe.engine.reset()
    write_json(lab / "flows.json", data)


if __name__ == "__main__":
    main()
