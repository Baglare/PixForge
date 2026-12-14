<img src="docs/images/pixforge-logo.png" width="72" height="72" alt="PixForge logo">

# PixForge

PixForge is a local-first AI image enhancement and editing studio for Windows. Edit, restore, upscale and compare images in one desktop workspace. Core editing and local inference run without a paid API.

[Download 1.0 RC2](https://github.com/Baglare/PixForge/releases/tag/v1.0.0-rc.2) · [User guide](release/User-Guide-EN.md) · [Türkçe](README.tr.md)

![PixForge 1.0 RC2 showing the split comparison view](docs/images/studio-split.png)

## What you can do

- Upscale images and restore compression damage or blur with local models. Optional tools include face restoration and colorization.
- Compare original and processed images in split or side-by-side views. Use masks and regional protection to preserve selected areas.
- Crop, resize, adjust color and lighting, and export locally. Save editable projects or carry their source assets and active render in a PixPack.
- Download and verify supported model weights from the Models panel or import a `.pixmodels` archive. The panel shows storage needs and separates optional runtimes from weights.
- Use a trusted local ComfyUI installation with compatible weights for optional generative fill and outpainting.

## Before and after

| Original JPEG, 400 × 260 | NomosUni SPAN 2×, 800 × 520 |
| --- | --- |
| ![Compressed synthetic alpine artwork](docs/images/alpine-before.jpg) | ![Actual SPAN output from PixForge RC2](docs/images/alpine-after.png) |

The comparison uses a synthetic sample made for this release and real RC2 CPU inference. [View the editor after applying the result](docs/images/studio.png).

## Download and install

**Standard is the recommended Windows edition for most users.** Run the MSI to install, or extract the portable ZIP to a writable folder and open `PixForge.exe`. The packages are unsigned. Verify the SHA-256 checksum after downloading.

| Windows x64 edition | Included when distributed | MSI / portable ZIP |
| --- | --- | --- |
| Lite | Core editing; download models as needed | [MSI · 113 MiB](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/PixForge-1.0-RC2-Lite-Windows-x64.msi) / [Portable ZIP · 133 MiB](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/PixForge-1.0-RC2-Lite-Portable-x64.zip) |
| **Standard (recommended)** | Lite plus SPAN 2×, face detection, background masking, JPEG restoration and relative depth | [MSI · 210 MiB](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/PixForge-1.0-RC2-Standard-Windows-x64.msi) / [Portable ZIP · 230 MiB](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/PixForge-1.0-RC2-Standard-Portable-x64.zip) |
| Offline | Standard plus four upscalers, NAFNet REDS deblurring and MODNet portrait matting | [MSI · 454 MiB](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/PixForge-1.0-RC2-Offline-Windows-x64.msi) / [Portable ZIP · 474 MiB](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/PixForge-1.0-RC2-Offline-Portable-x64.zip) |

[Standard model pack](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/PixForge-1.0-RC2-Standard.pixmodels) · [Offline model pack](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/PixForge-1.0-RC2-Offline.pixmodels) · [SHA-256 checksums](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/SHA256SUMS.txt)

Open **Models → Packs and components** to import a model pack. The [user guide](release/User-Guide-EN.md) covers MSI installation and portable use. [Windows licensing report (Türkçe)](release/Lisans-Uyumlulugu-Raporu.md) · [Corresponding LGPL sources](https://github.com/Baglare/PixForge/releases/download/v1.0.0-rc.2/PixForge-1.0-RC2-Windows-Corresponding-Source.zip)

## System requirements and processing

- Windows 10 or 11 x64 is the target. RC2 distribution acceptance ran on a Windows 11 x64 host. A separate clean Windows installation and AMD inference are pending.
- Source installation uses Python 3.14 x64 and the [Microsoft Visual C++ x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist). The first dependency installation requires network access.
- CPU runs core editing and supported AI paths, including tested PyTorch/Spandrel CPU inference. Performance varies with image size and model.
- An NVIDIA RTX 4060 Laptop GPU was tested with DirectML, CUDA 13 PyTorch/Spandrel, LaMa CUDA and local ComfyUI/SDXL Lightning. Intel Iris Xe passed a basic SPAN DirectML test. Support varies by model, driver and memory. CUDA requires a compatible NVIDIA driver.
- Available RAM, VRAM and disk space affect large images and optional runtimes. PixForge displays download and disk estimates before installing optional components.

## Privacy and offline use

Images, projects and renders are stored locally. Dependency setup and explicit model or runtime downloads use the network. Installed core tools and compatible weights can run offline. Keep ComfyUI on a trusted local system. External ComfyUI installations manage their own inputs, outputs and logs.

## Run from source

Install the Windows x64 prerequisites, then open PowerShell in an extracted source archive or clone the repository.

```powershell
git clone https://github.com/Baglare/PixForge.git
cd PixForge
.\PixForge.cmd --setup
.\PixForge.cmd
```

The launcher creates a local virtual environment and installs the pinned dependencies. On first run, choose a model storage location and use the Models panel to add or verify weights.

## Known limitations

Upscaling can soften textures or amplify compression artifacts. Segmentation can miss fine hair or edges. Generative outpainting can leave seams, including a visible lower seam in the RC2 test image. The editing canvas uses 8-bit RGBA. A source-only operation handles supported 16-bit PNG resizing. OCR, advanced AI, CUDA workers and generative editing may require separate downloads and compatible runtimes.

See the [model catalogue and licences](release/Model-Katalogu-ve-Lisanslar.md), [third-party notices](THIRD_PARTY_NOTICES) and [MIT application licence](LICENSE).

[Report a bug](https://github.com/Baglare/PixForge/issues/new?template=bug_report.md) · [Request a feature](https://github.com/Baglare/PixForge/issues/new?template=feature_request.md) · [Contribute](CONTRIBUTING.md) · [Report a security issue](SECURITY.md)
