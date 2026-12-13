# PixForge 1.0 RC2 · Model kataloğu ve lisanslar

Sabit kaynak ve SHA-256, indirilen ağırlığın tam kimliğini gösterir. Kaynak kodunun lisansı tek başına ağırlıkların ticari kullanım veya dağıtım iznini kanıtlamaz.

- **Temel AI** · 26.4 MB · span, general, u2netp, yunet, jpeg
- **Premium büyütme** · 242.6 MB · swin, span, plk, dat, mosr, two, plus
- **Restorasyon** · 516.0 MB · denoise, deblur, jpeg, yunet, face, color
- **Segmentasyon** · 589.7 MB · sam2, biref, parse, garment, portrait, u2net, sam2dec
- **Işık ve derinlik** · 578.4 MB · depth, pixlrelight_renderer_int4, pixldata
- **Oyun ve çizim** · 87.7 MB · dat, swin, art, mosr, span
- **Ticari kullanım** · 404,22 MB ağırlık · span, plk, mosr, dat, yunet, u2netp, jpeg, depth, plus, deblur, portrait

Üretken işlem, kullanıcı tarafından seçilen güvenilir yerel ComfyUI ve desteklenen checkpoint ile çalışır. SDXL ağırlıkları dağıtıma dahil değildir.

## NomosUni SPAN 2×

- İşlem ve boyut · sr, yaklaşık 1.66 MB
- Lisans · CC BY 4.0 · Helaman
- Ticari kullanım · Doğrulandı
- Yeniden dağıtım · İzinli, atıf gerekli
- Atıf · Helaman · ONNX conversion by kortique / Photoview-AI
- Hızlı 2×. Sıkıştırılmış görüntülerde dokuyu yumuşatabilir.
- [Kaynak](https://openmodeldb.info/models/2x-NomosUni-span-multijpg) · [Sabit ağırlık sürümü](https://huggingface.co/kortique/photoview-ai-models/resolve/db2b050bcecf5c9b9398b92dd4fba38f573c9ae6/permissive/nomosuni_span_x2.onnx)
- SHA-256 · c62d8a06c1c80101f51e5dcbe103b1bd5cbdcf312dac330ebabbaa6d45202fce

## SwinIR-S DIV2K 4×

- İşlem ve boyut · sr, yaklaşık 7.95 MB
- Lisans · Apache-2.0
- Ticari kullanım · Ağırlık koşulları ayrıca incelenmeli
- Yeniden dağıtım · RC paketlerine alınmaz
- Atıf · Kaynağın bildirimini incele
- Temiz, küçük kaynaklardan 4×. Ağır sıkıştırma için önce DeJPG kullan.
- [Kaynak](https://github.com/JingyunLiang/SwinIR) · [Sabit ağırlık sürümü](https://huggingface.co/notaneimu/onnx-image-models/resolve/f7bf1c91e94ef516900f68456528fa781e2e7174/002_lightweightSR_DIV2K_s64w8_SwinIR-S_x4.onnx)
- SHA-256 · 052d17a1ba08fa625f64305c9bf7e9ea5cf738e8fcd3a4e0b8160bce1c4ee7c2

## NAFNet SIDD 32

- İşlem ve boyut · denoise, yaklaşık 117.32 MB
- Lisans · MIT · Megvii
- Ticari kullanım · Ağırlık koşulları ayrıca incelenmeli
- Yeniden dağıtım · RC paketlerine alınmaz
- Atıf · Kaynağın bildirimini incele
- Fotoğraf sensör gürültüsü. Mikro dokuyu yumuşatabilir.
- [Kaynak](https://github.com/megvii-research/NAFNet) · [Sabit ağırlık sürümü](https://huggingface.co/kortique/photoview-ai-models/resolve/db2b050bcecf5c9b9398b92dd4fba38f573c9ae6/permissive/denoise_rgb.onnx)
- SHA-256 · 71013b9211dc23dd13832e215fc476d49cc882132b2334fdc5b8f232c0be567b

## NAFNet REDS 64

- İşlem ve boyut · deblur, yaklaşık 91.74 MB
- Lisans · MIT · Megvii
- Ticari kullanım · Sabit ONNX sürümü ve lisans zinciri doğrulandı
- Yeniden dağıtım · Bu sabit ağırlık izinli, lisans bildirimi gerekli
- Atıf · Ayrıntılı dayanak [RC2 ağırlık lisansı denetiminde](RC2-Agirlik-Lisans-Denetimi.md)
- Hareket bulanıklığı. Ağır odak kaybını düzeltmeyebilir.
- [Kaynak](https://huggingface.co/opencv/deblurring_nafnet) · [Sabit ağırlık sürümü](https://huggingface.co/opencv/deblurring_nafnet/resolve/f1f255116cdb628a311d2b5749871189a4639d84/deblurring_nafnet_2025may.onnx)
- SHA-256 · 07263f416febecce10193dd648e950b22e397cf521eedab1a114ef77b2bc9587

## DeJPG SRFormer Light

- İşlem ve boyut · jpeg, yaklaşık 15.05 MB
- Lisans · CC BY 4.0 · Helaman
- Ticari kullanım · Sabit ONNX sürümü ve lisans zinciri doğrulandı
- Yeniden dağıtım · Bu sabit ağırlık izinli, lisans bildirimi gerekli
- Atıf · Ayrıntılı dayanak [RC2 ağırlık lisansı denetiminde](RC2-Agirlik-Lisans-Denetimi.md)
- JPEG blokları ve çınlama izleri. Temiz görüntüleri yumuşatabilir.
- [Kaynak](https://openmodeldb.info/models/1x-DeJPG-SRFormer-light) · [Sabit ağırlık sürümü](https://huggingface.co/notaneimu/onnx-image-models/resolve/f7bf1c91e94ef516900f68456528fa781e2e7174/1xDeJPG_SRFormer_light_fp32_64.onnx)
- SHA-256 · 63e85f102025f024aa92eb2d9a73851b5c3a342e6aedebd02f2bff985ef3bd3b

## BiRefNet Lite FP16

- İşlem ve boyut · mask, yaklaşık 114.54 MB
- Lisans · MIT · ZhengPeng
- Ticari kullanım · Ağırlık koşulları ayrıca incelenmeli
- Yeniden dağıtım · RC paketlerine alınmaz
- Atıf · Kaynağın bildirimini incele
- 1024 px seçim. Yüksek bellek kullanır. Elde tutulan nesneleri dışarıda bırakabilir.
- [Kaynak](https://github.com/ZhengPeng7/BiRefNet) · [Sabit ağırlık sürümü](https://huggingface.co/olmeange/pixelity-models/resolve/4564d9e7f6212a3eb770bafae75e123a55538cd9/models/birefnet_lite_fp16.onnx)
- SHA-256 · d39b897ceb16ae654c1731f3dba0cf9b368d9cae74b5a57459b455cc8bfec402

## YuNet

- İşlem ve boyut · detect, yaklaşık 0.24 MB
- Lisans · MIT
- Ticari kullanım · Doğrulandı
- Yeniden dağıtım · İzinli, atıf gerekli
- Atıf · OpenCV YuNet · Shiqi Yu
- Yüz tespiti ve beş referans noktası. Onarım yapmaz.
- [Kaynak](https://huggingface.co/opencv/face_detection_yunet) · [Sabit ağırlık sürümü](https://huggingface.co/opencv/face_detection_yunet/resolve/3cc26e7f1014a5ee5d74a42acee58bafc9d0a310/face_detection_yunet_2023mar.onnx)
- SHA-256 · 8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4

## GFPGAN v1.4 · CPU

- İşlem ve boyut · face, yaklaşık 170.40 MB
- Lisans · Apache-2.0 · FFHQ / StyleGAN2 ⚠
- Ticari kullanım · Ağırlık koşulları ayrıca incelenmeli
- Yeniden dağıtım · RC paketlerine alınmaz
- Atıf · Kaynağın bildirimini incele
- CPU · YuNet ile hizalanmış 512 px yüz. Üretilen yüz kimliği değiştirebilir. FFHQ ve StyleGAN2 koşullarını incele.
- [Kaynak](https://huggingface.co/sidkonduru/gfpgan-v1.4-onnx) · [Sabit ağırlık sürümü](https://huggingface.co/sidkonduru/gfpgan-v1.4-onnx/resolve/3777aaa98f90f704884e977670d8abfc15ede03f/gfpgan14-fp16.onnx)
- SHA-256 · 6b12e9428c2a0983b2726604f09c4eec9e2e250370c79946a31b139f9befc1ea

## DDColor Tiny · CPU

- İşlem ve boyut · color, yaklaşık 121.30 MB
- Lisans · Apache-2.0
- Ticari kullanım · Ağırlık koşulları ayrıca incelenmeli
- Yeniden dağıtım · RC paketlerine alınmaz
- Atıf · Kaynağın bildirimini incele
- CPU · Gri fotoğraf için tahmini renkler.
- [Kaynak](https://huggingface.co/ipsilondev/ddcolor-onnx) · [Sabit ağırlık sürümü](https://huggingface.co/ipsilondev/ddcolor-onnx/resolve/25624f3dcd76ad520b30b4369dbe313c3a8ed97b/ddcolor_paper_tiny.onnx)
- SHA-256 · 324c626acebe624c3f10fcdf1ca85f3c1ba9e896f1457b2ad5072237e34b5c87

## LaMa 512

- İşlem ve boyut · fill, yaklaşık 62.10 MB
- Lisans · Apache-2.0
- Ticari kullanım · Ağırlık koşulları ayrıca incelenmeli
- Yeniden dağıtım · RC paketlerine alınmaz
- Atıf · Kaynağın bildirimini incele
- 512 px. Çevreye göre dolgu. CPU veya ayrı CUDA işçisi (PIXFORGE_CUDA_PYTHON).
- [Kaynak](https://huggingface.co/g-ronimo/lama) · [Sabit ağırlık sürümü](https://huggingface.co/g-ronimo/lama/resolve/7be723c92809c3b52f1bc11c1c403081b5243656/lama_512_int8.onnx)
- SHA-256 · cab19978adc306622fe37ef60d4a52103b99c98141d499c2a2366a7ed1255dbe

## MODNet

- İşlem ve boyut · portrait, yaklaşık 25.90 MB
- Lisans · Apache-2.0
- Ticari kullanım · Sabit ONNX sürümü ve lisans zinciri doğrulandı
- Yeniden dağıtım · Bu sabit ağırlık izinli, lisans bildirimi gerekli
- Atıf · Ayrıntılı dayanak [RC2 ağırlık lisansı denetiminde](RC2-Agirlik-Lisans-Denetimi.md)
- Kişi ve saç kenarları. Genel nesne seçimi için BiRefNet kullan.
- [Kaynak](https://github.com/ZHKKKe/MODNet) · [Sabit ağırlık sürümü](https://huggingface.co/openpixels-app/browser-models/resolve/ec1d34d7c217d83d825ccaa653a17d6c0dd8339b/modnet_photographic_portrait_matting.onnx)
- SHA-256 · 07c308cf0fc7e6e8b2065a12ed7fc07e1de8febb7dc7839d7b7f15dd66584df9

## Real-ESRGAN General 4× v3

- İşlem ve boyut · sr, yaklaşık 4.90 MB
- Lisans · BSD-3-Clause
- Ticari kullanım · Ağırlık koşulları ayrıca incelenmeli
- Yeniden dağıtım · RC paketlerine alınmaz
- Atıf · Kaynağın bildirimini incele
- Dengeli fotoğraf ve yapay zekâ iyileştirmesi.
- [Kaynak](https://github.com/xinntao/Real-ESRGAN) · [Sabit ağırlık sürümü](https://huggingface.co/CoderViking/realesr-general-x4v3-onnx/resolve/c6a971706797c7502945a2b4c4274fce4900d4ab/realesr-general-x4v3.onnx)
- SHA-256 · 1940a93ee08283a0a7286183186357b1688fe9fa8ede74604b424586aaddf112

## Real-ESRGAN Anime 6B 4×

- İşlem ve boyut · sr, yaklaşık 9.00 MB
- Lisans · BSD-3-Clause
- Ticari kullanım · Ağırlık koşulları ayrıca incelenmeli
- Yeniden dağıtım · RC paketlerine alınmaz
- Atıf · Kaynağın bildirimini incele
- Çizgi ve illüstrasyon. Küçük harfleri bozabilir.
- [Kaynak](https://github.com/xinntao/Real-ESRGAN) · [Sabit ağırlık sürümü](https://huggingface.co/openpixels-app/browser-models/resolve/ec1d34d7c217d83d825ccaa653a17d6c0dd8339b/realesrgan_x4plus_anime_6b_w16.onnx)
- SHA-256 · 26e4edb17ecd25676f58ffca1af3352cbd928bd4bc2eaec1461b7b72be0a2c41

## RealESR AnimeVideo v3 4×

- İşlem ve boyut · sr, yaklaşık 2.50 MB
- Lisans · BSD-3-Clause
- Ticari kullanım · Ağırlık koşulları ayrıca incelenmeli
- Yeniden dağıtım · RC paketlerine alınmaz
- Atıf · Kaynağın bildirimini incele
- Hızlı anime ve düz renkli çizim.
- [Kaynak](https://github.com/xinntao/Real-ESRGAN) · [Sabit ağırlık sürümü](https://huggingface.co/kortique/photoview-ai-models/resolve/db2b050bcecf5c9b9398b92dd4fba38f573c9ae6/permissive/realesr_animevideov3.onnx)
- SHA-256 · 743f7afee385a9faa47b047febb53dc9305218079098b361c86c816229c22b00

## Real-ESRGAN Plus 4×

- İşlem ve boyut · sr, yaklaşık 67.00 MB
- Lisans · BSD-3-Clause
- Ticari kullanım · Sabit ONNX sürümü ve lisans zinciri doğrulandı
- Yeniden dağıtım · Bu sabit ağırlık izinli, lisans bildirimi gerekli
- Atıf · Ayrıntılı dayanak [RC2 ağırlık lisansı denetiminde](RC2-Agirlik-Lisans-Denetimi.md)
- Ayrıntılı dokular için 4×. Yavaş, ince çizgileri değiştirebilir.
- [Kaynak](https://github.com/xinntao/Real-ESRGAN) · [Sabit ağırlık sürümü](https://huggingface.co/kortique/photoview-ai-models/resolve/db2b050bcecf5c9b9398b92dd4fba38f573c9ae6/permissive/4x-RealESRGAN_x4plus.onnx)
- SHA-256 · 2f35557515202a4e5cca2d86be830d2ebb813a370bcc528a40e25489608bca5f

## Real-ESRGAN Plus 2×

- İşlem ve boyut · sr, yaklaşık 67.00 MB
- Lisans · BSD-3-Clause
- Ticari kullanım · Ağırlık koşulları ayrıca incelenmeli
- Yeniden dağıtım · RC paketlerine alınmaz
- Atıf · Kaynağın bildirimini incele
- Doğal 2×. Küçük yüzler ve yazılarda yeni ayrıntı üretebilir.
- [Kaynak](https://github.com/xinntao/Real-ESRGAN) · [Sabit ağırlık sürümü](https://huggingface.co/kortique/photoview-ai-models/resolve/db2b050bcecf5c9b9398b92dd4fba38f573c9ae6/permissive/realesrgan_x2plus.onnx)
- SHA-256 · b7e3f2755d99acca00ba449281306bbc3c9497f5c90dbb02c75d2ac45dcf7554

## U²-Net P

- İşlem ve boyut · mask, yaklaşık 4.60 MB
- Lisans · Apache-2.0 · U²-Net
- Ticari kullanım · Sabit ONNX sürümü ve lisans zinciri doğrulandı
- Yeniden dağıtım · Bu sabit ağırlık izinli, lisans bildirimi gerekli
- Atıf · Ayrıntılı dayanak [RC2 ağırlık lisansı denetiminde](RC2-Agirlik-Lisans-Denetimi.md)
- Hızlı ön plan seçimi, 320 px.
- [Kaynak](https://github.com/xuebinqin/U-2-Net) · [Sabit ağırlık sürümü](https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx)
- SHA-256 · 309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8

## U²-Net

- İşlem ve boyut · mask, yaklaşık 176.00 MB
- Lisans · Apache-2.0 · U²-Net
- Ticari kullanım · Ağırlık koşulları ayrıca incelenmeli
- Yeniden dağıtım · RC paketlerine alınmaz
- Atıf · Kaynağın bildirimini incele
- Genel ön plan seçimi, 320 px.
- [Kaynak](https://github.com/xuebinqin/U-2-Net) · [Sabit ağırlık sürümü](https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net.onnx)
- SHA-256 · 8d10d2f3bb75ae3b6d527c77944fc5e7dcd94b29809d47a739a7a728a912b491

## Depth Anything V2 Small

- İşlem ve boyut · depth, yaklaşık 99.00 MB
- Lisans · Apache-2.0
- Ticari kullanım · Sabit ONNX sürümü ve lisans zinciri doğrulandı
- Yeniden dağıtım · Bu sabit ağırlık izinli, lisans bildirimi gerekli
- Atıf · Ayrıntılı dayanak [RC2 ağırlık lisansı denetiminde](RC2-Agirlik-Lisans-Denetimi.md)
- Göreli derinlik. Metre veya fiziksel ölçüm vermez.
- [Kaynak](https://github.com/DepthAnything/Depth-Anything-V2) · [Sabit ağırlık sürümü](https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/4472b7362082ad9968fee890ca0f1e5aca36b93d/onnx/model.onnx)
- SHA-256 · afb6a5c28f3b6bf1618c6e43f02073ef9dfdc70e937502d51603e57b0a1df10c

## SAM 2 Tiny · Encoder

- İşlem ve boyut · mask, yaklaşık 134.27 MB
- Lisans · Apache-2.0
- Ticari kullanım · Ağırlık koşulları ayrıca incelenmeli
- Yeniden dağıtım · RC paketlerine alınmaz
- Atıf · Kaynağın bildirimini incele
- İki SAM 2 dosyasını da indir. Nokta veya kutu kullan.
- [Kaynak](https://huggingface.co/onnx-community/sam2-hiera-tiny) · [Sabit ağırlık sürümü](https://huggingface.co/onnx-community/sam2-hiera-tiny/resolve/f5d8fb734fd98a949ddb4f7bcf9d28f114118a3a/onnx/vision_encoder.onnx)
- SHA-256 · fecccb8e954751e63020123f554951c15ca5bff6351b2c7c5a16967062ee53dd

## SAM 2 Tiny · Decoder

- İşlem ve boyut · mask, yaklaşık 20.66 MB
- Lisans · Apache-2.0
- Ticari kullanım · Ağırlık koşulları ayrıca incelenmeli
- Yeniden dağıtım · RC paketlerine alınmaz
- Atıf · Kaynağın bildirimini incele
- SAM 2 Tiny ile birlikte gerekli.
- [Kaynak](https://huggingface.co/onnx-community/sam2-hiera-tiny) · [Sabit ağırlık sürümü](https://huggingface.co/onnx-community/sam2-hiera-tiny/resolve/f5d8fb734fd98a949ddb4f7bcf9d28f114118a3a/onnx/prompt_encoder_mask_decoder.onnx)
- SHA-256 · ca28fac6340e2429cb6412690bfac68b8c1a98b828ef611ab252a25827eb325c

## SegFormer · Portrait B5

- İşlem ve boyut · mask, yaklaşık 89.45 MB
- Lisans · CelebAMask-HQ · research only
- Ticari kullanım · Kısıtlı veya belirsiz
- Yeniden dağıtım · RC paketlerine alınmaz
- Atıf · Kaynağın bildirimini incele
- Saç, göz ve yüz ayrımı. Yalnız araştırma.
- [Kaynak](https://huggingface.co/Xenova/face-parsing) · [Sabit ağırlık sürümü](https://huggingface.co/Xenova/face-parsing/resolve/f25b9b521a8783d4e78e80e026ef4c2a15f821e0/onnx/model_quantized.onnx)
- SHA-256 · 5bab9bfb3cb979f3098ac3b934b1641dbf87f835e0b03c2ca6d88dcf18c83d27

## SegFormer B2 · Clothes

- İşlem ve boyut · mask, yaklaşık 28.84 MB
- Lisans · License unspecified · research only
- Ticari kullanım · Kısıtlı veya belirsiz
- Yeniden dağıtım · RC paketlerine alınmaz
- Atıf · Kaynağın bildirimini incele
- Zırh ayrı sınıf değildir. Lisans belirsiz, ticari kullanma.
- [Kaynak](https://huggingface.co/Xenova/segformer_b2_clothes) · [Sabit ağırlık sürümü](https://huggingface.co/Xenova/segformer_b2_clothes/resolve/cb6ac44e641faa309f29561c1afe08d87ef52631/onnx/model_quantized.onnx)
- SHA-256 · 2b18fbdd196a7ee12702c2fceaa6f812fe70d1154573a43bd62667b9157ee48d

## NomosWebPhoto · RealPLKSR 4×

- İşlem ve boyut · sr, yaklaşık 29.90 MB
- Lisans · Helaman · CC BY 4.0
- Ticari kullanım · Doğrulandı
- Yeniden dağıtım · İzinli, atıf gerekli
- Atıf · Philip Hofmann (Helaman) · ONNX conversion by kortique / Photoview-AI
- Web fotoğrafları ve sıkıştırma izleri. Yazıyı değiştirebilir.
- [Kaynak](https://openmodeldb.info/models/4x-NomosWebPhoto-RealPLKSR) · [Sabit ağırlık sürümü](https://huggingface.co/kortique/photoview-ai-models/resolve/db2b050bcecf5c9b9398b92dd4fba38f573c9ae6/permissive/4xNomosWebPhoto_RealPLKSR.onnx)
- SHA-256 · 71db0d4de2eddc33c6cfe7467e27a20292bfcf1fbfbc7184679e50564efaf5ee

## Nomos2 HQ · MoSR 4×

- İşlem ve boyut · sr, yaklaşık 17.30 MB
- Lisans · Helaman · CC BY 4.0
- Ticari kullanım · Doğrulandı
- Yeniden dağıtım · İzinli, atıf gerekli
- Atıf · Philip Hofmann (Helaman) · ONNX conversion by kortique / Photoview-AI
- Temiz çizim ve doku. JPEG izlerini güçlendirebilir.
- [Kaynak](https://openmodeldb.info/models/4x-Nomos2-hq-mosr) · [Sabit ağırlık sürümü](https://huggingface.co/kortique/photoview-ai-models/resolve/db2b050bcecf5c9b9398b92dd4fba38f573c9ae6/permissive/4xNomos2_hq_mosr.onnx)
- SHA-256 · 94f274bbefbd4565fc015ed6ee840c879924055dc27f5c6664a8dd61c254b43a

## Nomos2 HQ · DAT2 4×

- İşlem ve boyut · sr, yaklaşık 51.80 MB
- Lisans · Helaman · CC BY 4.0
- Ticari kullanım · Doğrulandı
- Yeniden dağıtım · İzinli, atıf gerekli
- Atıf · Philip Hofmann (Helaman) · ONNX conversion by kortique / Photoview-AI
- Temiz kaynaklar için DAT2. Yüksek bellek tüketimi.
- [Kaynak](https://openmodeldb.info/models/4x-Nomos2-hq-dat2) · [Sabit ağırlık sürümü](https://huggingface.co/kortique/photoview-ai-models/resolve/db2b050bcecf5c9b9398b92dd4fba38f573c9ae6/permissive/4xNomos2_hq_dat2_t256.onnx)
- SHA-256 · 5551275ebb70e521e9d4e9fc72430a382f545ff892c0eb4ce38bb2a41915a26d

## PIXLRelight INT4 · Graph

- İşlem ve boyut · light, yaklaşık 5.42 MB
- Lisans · CC BY-NC 4.0
- Ticari kullanım · Kısıtlı veya belirsiz
- Yeniden dağıtım · RC paketlerine alınmaz
- Atıf · Kaynağın bildirimini incele
- PIXLRelight · İki parça gerekir. CPU, 512 px. Ticari kullanım yasak.
- [Kaynak](https://huggingface.co/Reza2kn/PIXLRelight-ONNX) · [Sabit ağırlık sürümü](https://huggingface.co/Reza2kn/PIXLRelight-ONNX/resolve/b52b25be8abaf7be9bc3fc919f188daa8f5179b8/int4/pixlrelight_renderer_int4.onnx)
- SHA-256 · 0d467b06510decdfc4240d81cf52b6ca8ceea960fbaead7d7cb842794184d4a8

## PIXLRelight INT4 · Weights

- İşlem ve boyut · light, yaklaşık 474.00 MB
- Lisans · CC BY-NC 4.0
- Ticari kullanım · Kısıtlı veya belirsiz
- Yeniden dağıtım · RC paketlerine alınmaz
- Atıf · Kaynağın bildirimini incele
- PIXLRelight · Öğrenilmiş ışık aktarımı. Ticari kullanım yasak.
- [Kaynak](https://huggingface.co/Reza2kn/PIXLRelight-ONNX) · [Sabit ağırlık sürümü](https://huggingface.co/Reza2kn/PIXLRelight-ONNX/resolve/b52b25be8abaf7be9bc3fc919f188daa8f5179b8/int4/pixlrelight_renderer_int4.onnx.data)
- SHA-256 · 8a6da4c5bf807e5d28238c312aabae73397e91ca20303c2e4a4c8cab5117aa61
