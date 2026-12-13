"""Archive full-size counterparts of the SPAN stress samples."""

from PIL import Image, ImageChops
from pixforge.catalog import HOME
from pixforge.pipeline import Pipeline
from pixforge.files import read_image, RES

D = HOME / "lab04"


def main():
    pipe = Pipeline()
    art = read_image(D / "fantasy.png")
    for width in (1920, 3840):
        source = art.resize((width, width * 9 // 16), RES.LANCZOS)
        source.putalpha(Image.linear_gradient("L").resize(source.size))
        source.save(D / f"stress-source-{width}.png")
        result = pipe.run(source, [dict(op="up", scale=2, model="span", strength=100)])
        assert (
            ImageChops.difference(
                source.getchannel("A").resize(result.size, RES.LANCZOS), result.getchannel("A")
            ).getbbox()
            is None
        )
        w, h = source.size
        assert (
            result.crop((w - 192, h - 192, w + 192, h + 192)).tobytes()
            == read_image(D / f"alpha-{w*2}.png").tobytes()
        )
        result.save(D / f"stress-output-{w*2}.png")
        print(result.size, "alpha and crop match", flush=True)
        del result
    pipe.engine.reset()


if __name__ == "__main__":
    main()
