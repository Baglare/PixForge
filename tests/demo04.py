"""Portable layered SAM 2 demo. The matte files are embedded. Replay needs no models."""

from tempfile import TemporaryDirectory
from unittest.mock import patch
from pathlib import Path
import numpy as np
from pixforge import projects
from pixforge.pipeline import Pipeline
from pixforge.catalog import HOME
from pixforge.regions import layer_mask
from pixforge.files import read_image, write_json
from pixforge.window import Window
from .build03 import DEST

D = HOME / "lab04"


def main():
    source = D / "knight.png"
    result = original = read_image(source)
    pipe = Pipeline()
    guard = str(D / "knight-ai_face.png")
    steps = [
        dict(
            op="adjust",
            layer_name="Zırh",
            ev=22,
            contrast=14,
            shadow=14,
            temp=-10,
            layer_file=str(D / "sam-armor-0.png"),
            layer_blur=1,
            guard_file=guard,
            opacity=85,
        ),
        dict(
            op="grade",
            layer_name="Pelerin",
            mode="select",
            target=355,
            shift=-132,
            band=160,
            chroma=-18,
            strength=100,
            layer_file=str(D / "sam-cloak-0.png"),
            guard_file=guard,
            opacity=98,
        ),
        dict(
            op="adjust",
            layer_name="Broş",
            ev=35,
            contrast=8,
            temp=44,
            layer_file=str(D / "sam-pendant-0.png"),
            guard_file=guard,
            opacity=95,
        ),
    ]
    rows = []
    for i, step in enumerate(steps):
        Window.validate_step(step)
        a = layer_mask(result, step, pipe.engine)
        a.save(D / f"demo-mask-{i}.png")
        out = pipe.run(result, [step])
        diff = np.any(np.asarray(result) != np.asarray(out), axis=2)
        assert not diff[np.array(a) == 0].any() and diff.any()
        rows.append({"name": step["layer_name"], "changed": int(diff.sum()), "outside": 0})
        result = out
    face = np.array(read_image(guard).getchannel("R")) == 255
    assert np.array_equal(np.array(result)[face], np.array(original)[face])
    result.save(D / "knight-result.png")
    state = dict(
        app="0.4",
        version=1,
        steps=steps,
        redo=[],
        index=0,
        paths=[str(source)],
        weights=[projects.stamp(p)["weights"] for p in steps],
    )
    dest = DEST / "PixForge-0.4-Zirh.pixpack"
    projects.pack(dest, state, result, lambda *_: None)
    with TemporaryDirectory() as tmp, patch.object(projects, "HOME", Path(tmp)):
        reopened, pixels = projects.unpack(dest, lambda *_: None)
        assert pixels.tobytes() == result.tobytes()
        replay = pipe.run(read_image(reopened["paths"][0]), reopened["steps"])
        assert replay.tobytes() == pixels.tobytes()
    print(rows)
    write_json(D / "demo.json", rows)


if __name__ == "__main__":
    main()
