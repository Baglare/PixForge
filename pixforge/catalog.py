"""Sabit sürüm adresleri, dosya bütünlüğü ve kullanıcıya ait yerel modeller."""

from dataclasses import dataclass
import os
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
LEGACY_HOME = APP_DIR / ".local"
_override = os.environ.get("PIXFORGE_HOME")
HOME = (
    Path(_override).resolve() if _override
    else Path(os.environ["LOCALAPPDATA"]) / "PixForge"
    if os.name == "nt" and os.environ.get("LOCALAPPDATA") and (APP_DIR / ".installed").is_file()
    else LEGACY_HOME
)


def storage(field="folder"):
    config = HOME / "storage.json"
    if config.is_file():
        import json

        try:
            target = Path(json.loads(config.read_text(encoding="utf8"))[field])
            if target.is_absolute() and target.is_dir():
                return target
        except (ValueError, KeyError, TypeError, OSError):
            pass
    return HOME if field == "folder" else storage()


def runtime_storage():
    return storage("runtime_folder")


def models_dir():
    return storage() / "models"
HF = "https://huggingface.co/"
ESR = "https://github.com/xinntao/Real-ESRGAN"
U2 = "https://github.com/xuebinqin/U-2-Net"
REMBG = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/"
PHOTO = HF + "kortique/photoview-ai-models/resolve/db2b050bcecf5c9b9398b92dd4fba38f573c9ae6/permissive/"


@dataclass(frozen=True)
class Model:
    label: str
    kind: str
    mb: float
    sha: str
    url: str
    source: str = ESR
    license: str = "BSD-3-Clause"


CONVERTED = HF + "notaneimu/onnx-image-models/resolve/f7bf1c91e94ef516900f68456528fa781e2e7174/"
CATALOG = {
    "span": Model(
        "NomosUni SPAN 2×",
        "sr",
        1.66,
        "c62d8a06c1c80101f51e5dcbe103b1bd5cbdcf312dac330ebabbaa6d45202fce",
        PHOTO + "nomosuni_span_x2.onnx",
        "https://openmodeldb.info/models/2x-NomosUni-span-multijpg",
        "CC BY 4.0 · Helaman",
    ),
    "swin": Model(
        "SwinIR-S DIV2K 4×",
        "sr",
        7.95,
        "052d17a1ba08fa625f64305c9bf7e9ea5cf738e8fcd3a4e0b8160bce1c4ee7c2",
        CONVERTED + "002_lightweightSR_DIV2K_s64w8_SwinIR-S_x4.onnx",
        "https://github.com/JingyunLiang/SwinIR",
        "Apache-2.0",
    ),
    "denoise": Model(
        "NAFNet SIDD 32",
        "denoise",
        117.32,
        "71013b9211dc23dd13832e215fc476d49cc882132b2334fdc5b8f232c0be567b",
        PHOTO + "denoise_rgb.onnx",
        "https://github.com/megvii-research/NAFNet",
        "MIT · Megvii",
    ),
    "deblur": Model(
        "NAFNet REDS 64",
        "deblur",
        91.74,
        "07263f416febecce10193dd648e950b22e397cf521eedab1a114ef77b2bc9587",
        HF
        + "opencv/deblurring_nafnet/resolve/f1f255116cdb628a311d2b5749871189a4639d84/deblurring_nafnet_2025may.onnx",
        HF + "opencv/deblurring_nafnet",
        "MIT · Megvii",
    ),
    "jpeg": Model(
        "DeJPG SRFormer Light",
        "jpeg",
        15.05,
        "63e85f102025f024aa92eb2d9a73851b5c3a342e6aedebd02f2bff985ef3bd3b",
        CONVERTED + "1xDeJPG_SRFormer_light_fp32_64.onnx",
        "https://openmodeldb.info/models/1x-DeJPG-SRFormer-light",
        "CC BY 4.0 · Helaman",
    ),
    "biref": Model(
        "BiRefNet Lite FP16",
        "mask",
        114.54,
        "d39b897ceb16ae654c1731f3dba0cf9b368d9cae74b5a57459b455cc8bfec402",
        HF
        + "olmeange/pixelity-models/resolve/4564d9e7f6212a3eb770bafae75e123a55538cd9/models/birefnet_lite_fp16.onnx",
        "https://github.com/ZhengPeng7/BiRefNet",
        "MIT · ZhengPeng",
    ),
    "yunet": Model(
        "YuNet",
        "detect",
        0.24,
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
        HF
        + "opencv/face_detection_yunet/resolve/3cc26e7f1014a5ee5d74a42acee58bafc9d0a310/face_detection_yunet_2023mar.onnx",
        HF + "opencv/face_detection_yunet",
        "MIT",
    ),
    "face": Model(
        "GFPGAN v1.4 · CPU",
        "face",
        170.4,
        "6b12e9428c2a0983b2726604f09c4eec9e2e250370c79946a31b139f9befc1ea",
        HF
        + "sidkonduru/gfpgan-v1.4-onnx/resolve/3777aaa98f90f704884e977670d8abfc15ede03f/gfpgan14-fp16.onnx",
        HF + "sidkonduru/gfpgan-v1.4-onnx",
        "Apache-2.0 · FFHQ / StyleGAN2 ⚠",
    ),
    "color": Model(
        "DDColor Tiny · CPU",
        "color",
        121.3,
        "324c626acebe624c3f10fcdf1ca85f3c1ba9e896f1457b2ad5072237e34b5c87",
        HF
        + "ipsilondev/ddcolor-onnx/resolve/25624f3dcd76ad520b30b4369dbe313c3a8ed97b/ddcolor_paper_tiny.onnx",
        HF + "ipsilondev/ddcolor-onnx",
        "Apache-2.0",
    ),
    "lama": Model(
        "LaMa 512",
        "fill",
        62.1,
        "cab19978adc306622fe37ef60d4a52103b99c98141d499c2a2366a7ed1255dbe",
        HF + "g-ronimo/lama/resolve/7be723c92809c3b52f1bc11c1c403081b5243656/lama_512_int8.onnx",
        HF + "g-ronimo/lama",
        "Apache-2.0",
    ),
    "portrait": Model(
        "MODNet",
        "portrait",
        25.9,
        "07c308cf0fc7e6e8b2065a12ed7fc07e1de8febb7dc7839d7b7f15dd66584df9",
        HF
        + "openpixels-app/browser-models/resolve/ec1d34d7c217d83d825ccaa653a17d6c0dd8339b/modnet_photographic_portrait_matting.onnx",
        "https://github.com/ZHKKKe/MODNet",
        "Apache-2.0",
    ),
    "general": Model(
        "Real-ESRGAN General 4× v3",
        "sr",
        4.9,
        "1940a93ee08283a0a7286183186357b1688fe9fa8ede74604b424586aaddf112",
        HF
        + "CoderViking/realesr-general-x4v3-onnx/resolve/c6a971706797c7502945a2b4c4274fce4900d4ab/realesr-general-x4v3.onnx",
    ),
    "art": Model(
        "Real-ESRGAN Anime 6B 4×",
        "sr",
        9.0,
        "26e4edb17ecd25676f58ffca1af3352cbd928bd4bc2eaec1461b7b72be0a2c41",
        HF
        + "openpixels-app/browser-models/resolve/ec1d34d7c217d83d825ccaa653a17d6c0dd8339b/realesrgan_x4plus_anime_6b_w16.onnx",
    ),
    "anime": Model(
        "RealESR AnimeVideo v3 4×",
        "sr",
        2.5,
        "743f7afee385a9faa47b047febb53dc9305218079098b361c86c816229c22b00",
        PHOTO + "realesr_animevideov3.onnx",
    ),
    "plus": Model(
        "Real-ESRGAN Plus 4×",
        "sr",
        67,
        "2f35557515202a4e5cca2d86be830d2ebb813a370bcc528a40e25489608bca5f",
        PHOTO + "4x-RealESRGAN_x4plus.onnx",
    ),
    "two": Model(
        "Real-ESRGAN Plus 2×",
        "sr",
        67,
        "b7e3f2755d99acca00ba449281306bbc3c9497f5c90dbb02c75d2ac45dcf7554",
        PHOTO + "realesrgan_x2plus.onnx",
    ),
    "u2netp": Model(
        "U²-Net P",
        "mask",
        4.6,
        "309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8",
        REMBG + "u2netp.onnx",
        U2,
        "Apache-2.0 · U²-Net",
    ),
    "u2net": Model(
        "U²-Net",
        "mask",
        176,
        "8d10d2f3bb75ae3b6d527c77944fc5e7dcd94b29809d47a739a7a728a912b491",
        REMBG + "u2net.onnx",
        U2,
        "Apache-2.0 · U²-Net",
    ),
    "depth": Model(
        "Depth Anything V2 Small",
        "depth",
        99,
        "afb6a5c28f3b6bf1618c6e43f02073ef9dfdc70e937502d51603e57b0a1df10c",
        HF
        + "onnx-community/depth-anything-v2-small/resolve/4472b7362082ad9968fee890ca0f1e5aca36b93d/onnx/model.onnx",
        "https://github.com/DepthAnything/Depth-Anything-V2",
        "Apache-2.0",
    ),
    "sam2": Model(
        "SAM 2 Tiny · Encoder",
        "mask",
        134.27,
        "fecccb8e954751e63020123f554951c15ca5bff6351b2c7c5a16967062ee53dd",
        HF
        + "onnx-community/sam2-hiera-tiny/resolve/f5d8fb734fd98a949ddb4f7bcf9d28f114118a3a/onnx/vision_encoder.onnx",
        HF + "onnx-community/sam2-hiera-tiny",
        "Apache-2.0",
    ),
    "sam2dec": Model(
        "SAM 2 Tiny · Decoder",
        "mask",
        20.66,
        "ca28fac6340e2429cb6412690bfac68b8c1a98b828ef611ab252a25827eb325c",
        HF
        + "onnx-community/sam2-hiera-tiny/resolve/f5d8fb734fd98a949ddb4f7bcf9d28f114118a3a/onnx/prompt_encoder_mask_decoder.onnx",
        HF + "onnx-community/sam2-hiera-tiny",
        "Apache-2.0",
    ),
    "parse": Model(
        "SegFormer · Portrait B5",
        "mask",
        89.45,
        "5bab9bfb3cb979f3098ac3b934b1641dbf87f835e0b03c2ca6d88dcf18c83d27",
        HF + "Xenova/face-parsing/resolve/f25b9b521a8783d4e78e80e026ef4c2a15f821e0/onnx/model_quantized.onnx",
        HF + "Xenova/face-parsing",
        "CelebAMask-HQ · research only",
    ),
    "garment": Model(
        "SegFormer B2 · Clothes",
        "mask",
        28.84,
        "2b18fbdd196a7ee12702c2fceaa6f812fe70d1154573a43bd62667b9157ee48d",
        HF
        + "Xenova/segformer_b2_clothes/resolve/cb6ac44e641faa309f29561c1afe08d87ef52631/onnx/model_quantized.onnx",
        HF + "Xenova/segformer_b2_clothes",
        "License unspecified · research only",
    ),
    "plk": Model(
        "NomosWebPhoto · RealPLKSR 4×",
        "sr",
        29.9,
        "71db0d4de2eddc33c6cfe7467e27a20292bfcf1fbfbc7184679e50564efaf5ee",
        HF
        + "kortique/photoview-ai-models/resolve/db2b050bcecf5c9b9398b92dd4fba38f573c9ae6/permissive/4xNomosWebPhoto_RealPLKSR.onnx",
        "https://openmodeldb.info/models/4x-NomosWebPhoto-RealPLKSR",
        "Helaman · CC BY 4.0",
    ),
    "mosr": Model(
        "Nomos2 HQ · MoSR 4×",
        "sr",
        17.3,
        "94f274bbefbd4565fc015ed6ee840c879924055dc27f5c6664a8dd61c254b43a",
        HF
        + "kortique/photoview-ai-models/resolve/db2b050bcecf5c9b9398b92dd4fba38f573c9ae6/permissive/4xNomos2_hq_mosr.onnx",
        "https://openmodeldb.info/models/4x-Nomos2-hq-mosr",
        "Helaman · CC BY 4.0",
    ),
    "dat": Model(
        "Nomos2 HQ · DAT2 4×",
        "sr",
        51.8,
        "5551275ebb70e521e9d4e9fc72430a382f545ff892c0eb4ce38bb2a41915a26d",
        HF
        + "kortique/photoview-ai-models/resolve/db2b050bcecf5c9b9398b92dd4fba38f573c9ae6/permissive/4xNomos2_hq_dat2_t256.onnx",
        "https://openmodeldb.info/models/4x-Nomos2-hq-dat2",
        "Helaman · CC BY 4.0",
    ),
    "pixlrelight_renderer_int4": Model(
        "PIXLRelight INT4 · Graph",
        "light",
        5.42,
        "0d467b06510decdfc4240d81cf52b6ca8ceea960fbaead7d7cb842794184d4a8",
        HF
        + "Reza2kn/PIXLRelight-ONNX/resolve/b52b25be8abaf7be9bc3fc919f188daa8f5179b8/int4/pixlrelight_renderer_int4.onnx",
        HF + "Reza2kn/PIXLRelight-ONNX",
        "CC BY-NC 4.0",
    ),
    "pixldata": Model(
        "PIXLRelight INT4 · Weights",
        "light",
        474,
        "8a6da4c5bf807e5d28238c312aabae73397e91ca20303c2e4a4c8cab5117aa61",
        HF
        + "Reza2kn/PIXLRelight-ONNX/resolve/b52b25be8abaf7be9bc3fc919f188daa8f5179b8/int4/pixlrelight_renderer_int4.onnx.data",
        HF + "Reza2kn/PIXLRelight-ONNX",
        "CC BY-NC 4.0",
    ),
}


DESCRIPTIONS = {
    "pixlrelight_renderer_int4": "PIXLRelight · İki parça gerekir. CPU, 512 px. Ticari kullanım yasak.|PIXLRelight · Requires both files. CPU, 512 px. Noncommercial only.",
    "pixldata": "PIXLRelight · Öğrenilmiş ışık aktarımı. Ticari kullanım yasak.|PIXLRelight · Learned relighting. Noncommercial only.",
    "sam2": "İki SAM 2 dosyasını da indir. Nokta veya kutu kullan.|Install both SAM 2 files for point or box prompts.",
    "sam2dec": "SAM 2 Tiny ile birlikte gerekli.|Required alongside SAM 2 Tiny.",
    "parse": "Saç, göz ve yüz ayrımı. Yalnız araştırma.|Hair, eyes and face. Research only.",
    "garment": "Zırh ayrı sınıf değildir. Lisans belirsiz, ticari kullanma.|No dedicated armor class. Unclear license, avoid commercial use.",
    "plk": "Web fotoğrafları ve sıkıştırma izleri. Yazıyı değiştirebilir.|Compressed web photos. May change type.",
    "mosr": "Temiz çizim ve doku. JPEG izlerini güçlendirebilir.|Clean art and texture. May amplify JPEG artifacts.",
    "dat": "Temiz kaynaklar için DAT2. Yüksek bellek tüketimi.|DAT2 for clean sources. Higher memory usage.",
    "general": "Dengeli fotoğraf ve yapay zekâ iyileştirmesi.|Balanced photos and AI enhancement.",
    "span": "Hızlı 2×. Sıkıştırılmış görüntülerde dokuyu yumuşatabilir.|Fast 2×. Can soften compressed textures.",
    "swin": "Temiz, küçük kaynaklardan 4×. Ağır sıkıştırma için önce DeJPG kullan.|4× for clean small images. Use DeJPG first on compressed inputs.",
    "two": "Doğal 2×. Küçük yüzler ve yazılarda yeni ayrıntı üretebilir.|Native 2×. May invent face or text details.",
    "plus": "Ayrıntılı dokular için 4×. Yavaş, ince çizgileri değiştirebilir.|Detailed textures at 4×. Slow and can change linework.",
    "anime": "Hızlı anime ve düz renkli çizim.|Fast animation and flat colors.",
    "art": "Çizgi ve illüstrasyon. Küçük harfleri bozabilir.|Line art and illustration. May distort small lettering.",
    "face": "CPU · YuNet ile hizalanmış 512 px yüz. Üretilen yüz kimliği değiştirebilir. FFHQ ve StyleGAN2 koşullarını incele.|CPU · Aligned 512 px faces via YuNet. Generated traits may change identity. Review FFHQ and StyleGAN2 terms.",
    "yunet": "Yüz tespiti ve beş referans noktası. Onarım yapmaz.|Face detection with five landmarks. No restoration.",
    "depth": "Göreli derinlik. Metre veya fiziksel ölçüm vermez.|Relative depth. No physical units.",
    "lama": "512 px. Çevreye göre dolgu. CPU veya ayrı CUDA işçisi (PIXFORGE_CUDA_PYTHON).|512 px. Context fill. CPU or a separate CUDA worker (PIXFORGE_CUDA_PYTHON).",
    "color": "CPU · Gri fotoğraf için tahmini renkler.|CPU · Estimated colors for grayscale photos.",
    "biref": "1024 px seçim. Yüksek bellek kullanır. Elde tutulan nesneleri dışarıda bırakabilir.|1024 px selection. High memory use. May omit held objects.",
    "u2netp": "Hızlı ön plan seçimi, 320 px.|Fast foreground selection, 320 px.",
    "u2net": "Genel ön plan seçimi, 320 px.|General foreground selection, 320 px.",
    "portrait": "Kişi ve saç kenarları. Genel nesne seçimi için BiRefNet kullan.|People and hair. Use BiRefNet for general objects.",
    "denoise": "Fotoğraf sensör gürültüsü. Mikro dokuyu yumuşatabilir.|Camera noise. May smooth fine texture.",
    "deblur": "Hareket bulanıklığı. Ağır odak kaybını düzeltmeyebilir.|Motion blur. Cannot reliably recover heavy defocus.",
    "jpeg": "JPEG blokları ve çınlama izleri. Temiz görüntüleri yumuşatabilir.|JPEG blocking and ringing. May soften clean images.",
}


def custom():
    return {p.stem: p for p in models_dir().glob("user-*.onnx") if p.is_file() and not p.is_symlink()}


def location(key):
    if key == "pixldata":
        return models_dir() / "pixlrelight_renderer_int4.onnx.data"
    if key.startswith("pt-"):
        from .torch_bridge import models, store

        return store() / (key + models()[key]["ext"])
    if key not in CATALOG and key not in custom():
        raise ValueError("Bilinmeyen ONNX modeli / Unknown model")
    return models_dir() / (key + ".onnx")


def install(key, progress):
    from .model_store import download

    return download(key, progress, reinstall=True)


if __name__ == "__main__":
    import sys

    for name in sys.argv[1:]:
        install(name, lambda *_: None)
        print(name, location(name).stat().st_size, "SHA-256 OK")
