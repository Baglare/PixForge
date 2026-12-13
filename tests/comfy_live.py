from pixforge.portable import LocalServer
from pixforge.comfy import node, request, options, workflow, built_in
from tests.gpu_meter import GpuMeter
from PIL import Image
from io import BytesIO
from urllib.parse import urlencode
from pixforge.catalog import HOME
from pixforge.files import read_image, write_json
import time
from pathlib import Path
import os

out = HOME / "quality"
srv = LocalServer()
fps = {}


def tick(*args):
    pass


def measure(key, fn):
    if key in ("anime_sample", "fantasy") and (out / (key + ".png")).exists():
        return read_image(out / (key + ".png"))
    with GpuMeter(srv.process.pid) as meter:
        result = fn()
    fps[key] = dict(seconds=meter.elapsed, ram=meter.ram, vram=meter.peak)
    write_json(out / "live_gpu.json", fps)
    print(key, fps[key], result.size, result.getextrema())
    result.save(out / (key + ".png"))
    return result


try:
    port = srv.start(Path(os.environ["PIXFORGE_COMFYUI_DIR"]), tick)
    version, models, ups = options(port)
    print("server", port, version, models, ups)
    assert "realesrganX4plus_v1.pt" in ups and "sdxl_lightning_4step.safetensors" in models
    im = read_image(out / "astronaut.png").resize((128, 128))
    graph = {
        "1": node("LoadImage", image="input.png"),
        "2": node(
            "ImageScale", image=["1", 0], upscale_method="lanczos", width=200, height=160, crop="disabled"
        ),
        "3": node("SaveImage", images=["2", 0], filename_prefix="user"),
    }
    path = out / "api.json"
    write_json(path, graph)
    assert measure("custom", lambda: workflow(im, dict(workflow=path, port=port), tick)).size == (200, 160)
    assert measure(
        "spandrel",
        lambda: workflow(im, dict(recipe="spandrel", upscaler="realesrganX4plus_v1.pt", port=port), tick),
    ).size == (512, 512)

    def make(prompt, seed):
        graph = built_in(
            dict(
                prompt=prompt,
                seed=seed,
                checkpoint="sdxl_lightning_4step.safetensors",
                recipe="detail",
                strength=100,
            )
        )
        del graph["1"]
        graph["5"] = node("EmptyLatentImage", width=768, height=640, batch_size=1)
        graph["3"]["inputs"]["text"] = prompt
        job = request(port, "/prompt", dict(prompt=graph))["prompt_id"]
        start = time.monotonic()
        while time.monotonic() - start < 450:
            item = request(port, "/history/" + job).get(job)
            if item:
                if "8" not in item["outputs"]:
                    print(str(item.get("status"))[:350])
                    raise ValueError("output")
                ref = item["outputs"]["8"]["images"][0]
                return Image.open(
                    BytesIO(
                        request(
                            port,
                            "/view?" + urlencode({k: ref[k] for k in ("filename", "type", "subfolder")}),
                            binary=True,
                        )
                    )
                ).convert("RGBA")
            time.sleep(0.5)
        raise TimeoutError("render")

    fantasy = measure(
        "fantasy",
        lambda: make(
            "Original fantasy gouache illustration of an enormous ancient floating observatory in a crescent of high mountain cliffs and pine trees above a river, glowing amber lanterns, teal twilight, intricate architecture, wide cinematic landscape, detailed brushwork",
            126,
        ),
    )
    anime = measure(
        "anime_sample",
        lambda: make(
            "Hand drawn anime landscape of a red electric streetcar traveling down a hillside street in a seaside town, a flock of small birds, blue ocean and a sky full of fluffy clouds, clean cel shading, crisp black linework, no people",
            69,
        ),
    )
    result = measure(
        "detail",
        lambda: workflow(
            fantasy,
            dict(
                port=port,
                recipe="detail",
                checkpoint="sdxl_lightning_4step.safetensors",
                strength=32,
                prompt="beautiful intricate cliffside towers of a fantasy observatory at twilight, forest, fine stone details, ornate windows, glowing lights, painterly landscape illustration",
                seed=419,
            ),
            tick,
        ),
    )
    assert result.size == fantasy.size and result.tobytes() != fantasy.tobytes()
finally:
    srv.close()
    print("server closed")
