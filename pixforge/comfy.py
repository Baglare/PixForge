"""ComfyUI API JSON. Yalnız 127.0.0.1, yönlendirme ve ortam proxy'leri yok."""

from http.client import HTTPConnection
from io import BytesIO
import json
import time
from urllib.parse import urlencode
from uuid import uuid4

from PIL import Image, ImageOps, ImageFilter
import cv2
import numpy as np

from .files import Cancelled, check_size, load_json, read_image

# Restrict imported graphs to local built-ins. Never execute Python or custom network nodes.
ALLOWED = set(
    """LoadImage LoadImageMask ImageToMask ImageScale ImageScaleBy ImageCrop
ImagePadForOutpaint ImageCompositeMasked InvertMask GrowMask FeatherMask MaskToImage
CheckpointLoaderSimple VAELoader VAEDecode VAEDecodeTiled VAEEncode VAEEncodeTiled
VAEEncodeForInpaint InpaintModelConditioning SetLatentNoiseMask EmptyLatentImage
CLIPTextEncode CLIPSetLastLayer CLIPLoader DualCLIPLoader UNETLoader LoraLoader
KSampler KSamplerAdvanced LatentUpscale LatentUpscaleBy ModelSamplingDiscrete
ConditioningCombine ConditioningSetArea ConditioningZeroOut ControlNetLoader
ControlNetApplyAdvanced UpscaleModelLoader ImageUpscaleWithModel PreviewImage SaveImage""".split()
)


def request(port, route, body=None, content="application/json", binary=False):
    conn = HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        if isinstance(body, dict):
            body = json.dumps(body).encode()
        conn.request("POST" if body else "GET", route, body, {"Content-Type": content})
        r = conn.getresponse()
        if r.status != 200:
            raise ValueError(f"ComfyUI HTTP {r.status} · {r.read(450).decode(errors='replace')}")
        data = r.read(128 * 1024 * 1024 + 1)
        if len(data) > 128 * 1024 * 1024:
            raise ValueError("ComfyUI > 128 MiB")
        return data if binary else json.loads(data or b"{}")
    finally:
        conn.close()


def node(kind, **kwargs):
    return {"class_type": kind, "inputs": kwargs}


def options(port):
    stats = request(port, "/system_stats")

    def names(kind, field):
        data = request(port, "/object_info/" + kind)
        entry = data[kind]["input"]["required"][field]
        values = entry[1].get("options", []) if entry[0] == "COMBO" else entry[0]
        return values if isinstance(values, list) else []

    return (
        stats["system"].get("comfyui_version", "?"),
        names("CheckpointLoaderSimple", "ckpt_name"),
        names("UpscaleModelLoader", "model_name"),
    )


def built_in(p):
    graph = {"1": node("LoadImage", image="input.png")}
    if p["recipe"] == "spandrel":
        graph.update(
            {
                "2": node("UpscaleModelLoader", model_name=p["upscaler"]),
                "3": node("ImageUpscaleWithModel", upscale_model=["2", 0], image=["1", 0]),
                "4": node("PreviewImage", images=["3", 0]),
            }
        )
        return graph
    if not p.get("prompt", "").strip():
        raise ValueError("Komut girin / Enter a prompt")
    graph.update(
        {
            "2": node("CheckpointLoaderSimple", ckpt_name=p["checkpoint"]),
            "3": node("CLIPTextEncode", text="{prompt}", clip=["2", 1]),
            "4": node("CLIPTextEncode", text=p.get("negative", ""), clip=["2", 1]),
            "5": node("VAEEncode", pixels=["1", 0], vae=["2", 2]),
            "6": node(
                "KSampler",
                model=["2", 0],
                seed=int(p.get("seed", 37)),
                steps=4,
                cfg=1.5 if p.get("negative", "").strip() else 1.0,
                sampler_name="euler",
                scheduler="sgm_uniform",
                positive=["3", 0],
                negative=["4", 0],
                latent_image=["5", 0],
                denoise=p.get("strength", 35) / 100,
            ),
            "7": node("VAEDecode", samples=["6", 0], vae=["2", 2]),
            "8": node("PreviewImage", images=["7", 0]),
        }
    )
    return graph


def cancel_own(port, job):
    # Older instances may ignore prompt_id and interrupt another user's workflow.
    try:
        request(port, "/queue", {"delete": [job]})
        version = request(port, "/system_stats")["system"]["comfyui_version"]
        if tuple(map(int, version.split(".")[:3])) >= (0, 15, 1):
            request(port, "/interrupt", {"prompt_id": job})
    except Exception:
        pass


def extend_context(im, border):
    # Give the VAE local color and texture context instead of a flat black frame.
    check_size((im.width + 2 * border, im.height + 2 * border), 26)
    a = cv2.copyMakeBorder(np.asarray(im.convert("RGB")), border, border, border, border, cv2.BORDER_REFLECT)
    out = Image.fromarray(cv2.GaussianBlur(a, (0, 0), min(6, border / 10))).convert("RGBA")
    out.paste(im, (border, border))
    return out


def balance_extension(image, region, reference=None):
    """Correct low-frequency exposure falloff in the first generated strip only."""
    pixels = np.array(image)
    anchors = np.asarray(reference if reference is not None else image)
    border = ImageOps.invert(region).getbbox()[0]
    extent = min(border, 64)
    for axis in (0, 1):
        for reverse in (False, True):
            a = np.swapaxes(pixels, axis, 0)
            ref = np.swapaxes(anchors, axis, 0)
            if reverse:
                a, ref = a[::-1], ref[::-1]
            length = min(extent, a.shape[0] - 2 * border)
            if length < 3:
                continue
            ref = ref[border : border + min(length, 9)].astype(np.float32)
            coverage = ref[:, :, 3:] / 255
            visible = (ref[:, :, :3] * coverage).sum(0, keepdims=True) / np.maximum(
                coverage.sum(0, keepdims=True), 1e-5
            )
            strip = a[border - length : border, :, :3][::-1]
            diff = (visible - cv2.GaussianBlur(strip.astype(np.float32), (1, 9), 2)) * coverage.mean(0)
            bias = cv2.GaussianBlur(diff, (0, 0), sigmaX=8, sigmaY=3)
            weight = np.linspace(1, 0, length, dtype=np.float32)[:, None, None] ** 2
            strip[:] = np.clip(np.rint(strip + np.clip(bias, -55, 72) * weight * 0.88), 0, 255)
    return Image.fromarray(pixels)


def match_border(out, border):
    # Diffuse the color difference across the new strip only, leaving the centre bit-exact.
    a = np.array(out)
    for axis in (0, 1):
        for reverse in (False, True):
            img = np.swapaxes(a, axis, 0)
            if reverse:
                img = img[::-1]
            inside = img[border, :, :3].astype(np.float32)
            delta = (inside - img[border - 1, :, :3]) * (img[border, :, 3:4] / 255.0)
            extent = min(25, border)
            for n in range(extent):
                line = img[border - 1 - n, :, :3]
                line[:] = np.uint8(np.clip(line + delta * (1 - n / extent) ** 2, 0, 255))
                delta = cv2.GaussianBlur(delta[None, :, :], (7, 1), 1.8)[0]
    return Image.fromarray(a)


def merge_region(result, original, region, p):
    result.putalpha(255)
    radius = max(0, min(96, p.get("transition", 24)))
    if p["zone"] == "expand":
        # Fade only on the added side. Preserve all source pixels including their alpha.
        base = balance_extension(original, region)
        base.putalpha(255)
        result = balance_extension(result, region, original)
    else:
        base = original
        result.putalpha(original.getchannel("A"))
    if radius:
        check_size(region.size, 42)
        d = cv2.distanceTransform(np.uint8(np.asarray(region) > 0), cv2.DIST_L2, 5)
        t = np.clip((d - 0.5) / radius, 0, 1)
        mask = Image.fromarray(np.uint8(np.rint(255 * t * t * (3 - 2 * t))))
        result = Image.composite(result, base, mask)
    merged = Image.composite(result, original, region)
    if p["zone"] == "expand":
        return match_border(merged, ImageOps.invert(region).getbbox()[0])
    return merged


def workflow(im, p, tick):
    recipe = p.get("recipe", "custom")
    if recipe not in ("custom", "detail", "spandrel"):
        raise ValueError(recipe)
    graph = load_json(p["workflow"]) if recipe == "custom" else built_in(p)
    original = im
    region = None
    overscan = 0
    if recipe == "detail":
        zone = p.get("zone", "frame")
        if zone == "file":
            region = read_image(p["generation_mask"]).convert("L").resize(im.size, Image.Resampling.LANCZOS)
            if not region.getbbox():
                raise ValueError("Maske boş / Empty mask")
        elif zone == "expand":
            border = max(8, int(max(im.size) * p.get("border", 12) / 100))
            overscan = max(8, round(max(im.size) * 0.053))
            border += overscan
            check_size((im.width + border * 2, im.height + border * 2), 42)
            region = ImageOps.expand(Image.new("L", im.size, 0), border, 255)
            if p.get("guide_fill"):
                from .neural import Engine

                tick(0.02, "LaMa")
                guide = Engine("cpu")
                try:
                    original = guide.inpaint(ImageOps.expand(im, border, (0, 0, 0, 0)), region)
                finally:
                    guide.reset()
            else:
                original = extend_context(im, border)
            im = original
        if region is not None:
            graph["9"] = node("SetLatentNoiseMask", samples=["5", 0], mask=["1", 1])
            graph["6"]["inputs"]["latent_image"] = ["9", 0]
            graph["6"]["inputs"]["denoise"] = p.get("fill_strength", 72) / 100
        factor = min(1, 1024 / max(im.size))
        size = tuple(max(64, round(v * factor / 8) * 8) for v in im.size)
        im = im.resize(size, Image.Resampling.LANCZOS)
        if region is not None:
            m = region.resize(size, Image.Resampling.BILINEAR).filter(ImageFilter.MaxFilter(15))
            im.putalpha(ImageOps.invert(m))
    elif recipe == "spandrel":
        check_size((im.width * 4, im.height * 4))
    if "prompt" in graph and isinstance(graph["prompt"], dict):
        graph = graph["prompt"]
    if not isinstance(graph, dict) or "nodes" in graph:
        raise ValueError("ComfyUI → Export (API)")
    images, outputs, patched = [], [], False
    for n, item_node in graph.items():
        kind = item_node["class_type"]
        if kind not in ALLOWED:
            raise ValueError(f"ComfyUI · Desteklenmeyen düğüm / Unsupported node · {kind}")
        args = item_node["inputs"]
        if kind in ("LoadImage", "LoadImageMask"):
            images.append(args)
        if kind in ("PreviewImage", "SaveImage"):
            outputs.append(n)
            item_node["class_type"] = "PreviewImage"
            args.pop("filename_prefix", None)
        if kind == "CLIPTextEncode" and ("{prompt}" in str(args["text"]) or n == str(p.get("node", ""))):
            text = args["text"]
            args["text"] = (
                text.replace("{prompt}", p.get("prompt", "")) if "{prompt}" in text else p.get("prompt", "")
            )
            patched = True
    if not images or not outputs or (recipe != "spandrel" and p.get("prompt") and not patched):
        raise ValueError("LoadImage + PreviewImage / SaveImage · CLIPTextEncode → {prompt}")
    port = int(p.get("port", 8188))
    if not 1024 <= port <= 65535:
        raise ValueError("ComfyUI port")
    name = "pixforge_" + uuid4().hex + ".png"
    boundary = uuid4().hex
    mem = BytesIO()
    mem.write(
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\n'
            "Content-Type: image/png\r\n\r\n"
        ).encode()
    )
    im.save(mem, format="PNG")
    mem.write(f"\r\n--{boundary}--\r\n".encode())
    tick(0.05, "ComfyUI · 127.0.0.1")
    src = request(port, "/upload/image", mem.getvalue(), "multipart/form-data; boundary=" + boundary)
    for args in images:
        args["image"] = src["name"]
    job = request(port, "/prompt", {"prompt": graph})["prompt_id"]
    start = time.monotonic()
    try:
        while time.monotonic() - start < 900:
            tick(0.1, "ComfyUI · " + job[:8])
            item = request(port, "/history/" + job).get(job)
            if item:
                if item.get("status", {}).get("status_str") == "error":
                    problems = [
                        msg.get("exception_message", "")
                        for kind, msg in item["status"].get("messages", [])
                        if kind == "execution_error"
                    ]
                    raise RuntimeError("ComfyUI · " + (" ".join(problems)[:450] or "Error"))
                for n in reversed(outputs):
                    files = item["outputs"].get(n, {}).get("images", [])
                    if files:
                        file = files[0]
                        route = "/view?" + urlencode({k: file[k] for k in ("filename", "subfolder", "type")})
                        with Image.open(BytesIO(request(port, route, binary=True))) as out:
                            check_size(out.size)
                            result = out.convert("RGBA")
                        if recipe == "detail":
                            result = result.resize(original.size, Image.Resampling.LANCZOS)
                        if region is not None:
                            result = merge_region(result, original, region, p)
                            if overscan:
                                result = ImageOps.crop(result, overscan)
                            return result
                        if recipe != "custom" or p.get("keep_alpha"):
                            result.putalpha(
                                original.getchannel("A").resize(result.size, Image.Resampling.LANCZOS)
                            )
                        return result
                raise RuntimeError("ComfyUI · Görüntü çıkışı yok / No image output")
            time.sleep(0.35)
        raise TimeoutError("ComfyUI · 15 min")
    except (Cancelled, TimeoutError):
        cancel_own(port, job)
        raise
