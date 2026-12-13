# PixForge 1.0 RC2 · User guide

## Install

Use Windows 10 or 11 x64. **Lite** starts with model-free tools. **Standard** includes SPAN, YuNet, U²-Net P, DeJPG and Depth Anything V2 Small. **Offline** adds RealPLKSR, MoSR, DAT2, Real-ESRGAN Plus 4×, NAFNet REDS and MODNet. Each edition has an MSI and a portable ZIP. The installer and launcher are unsigned. Verify the download source and the supplied SHA-256 checksums.

Open the MSI and follow the prompts. Start PixForge from its Start menu or desktop shortcut. For portable use, extract the entire ZIP to a writable local folder and launch PixForge.exe. Python and the core image tools are bundled. If a native DLL fails, check the [Microsoft x64 Visual C++ runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist).

## First run and models

Choose a language and model storage location. Recommended setup adds lightweight upscale, mask and face detection models. Minimal uses the core image tools and any bundled weights. Custom shows model groups and size estimates. The DirectML recommendation follows actual inference. Change the device from the application toolbar.

Open **File → First-run setup** to resume an interrupted install. Reuse the same selection within seven days to resume partial downloads. Select **Verify files** in Models to check installed files. Approve the download when a tool detects a missing or damaged catalogue weight. PixForge resumes after verification.

**Models → Packs and components** offers offline model packs, Turkish/English OCR data, and the isolated PyTorch/Spandrel worker. CUDA 13 and LaMa CUDA require a compatible NVIDIA driver. Before installation, PixForge displays the download and disk requirements. Choose the same entry again to retry a failed installation. Generative editing has optional **Install PixForge ComfyUI** and **SDXL Lightning weights** steps. You can also reuse a trusted ComfyUI portable installation or local server. Servers started by PixForge use 127.0.0.1 with custom nodes disabled. OCR language files, LaMa and generative weights are optional in every edition. Core editing and the bundled ONNX weights work with the embedded runtime.

## Upgrade and recover

Use **Find 0.4 data** in setup and select the old application folder. PixForge can reuse the old model store or copy the current weights to another location. Existing isolated runtimes stay accessible at their original location. Open a legacy project and locate moved files when prompted. Select **File → Rebuild render** after inputs change. The render.png file inside a legacy PixPack holds the saved historical image. PixForge lists changed catalogue weights when it opens a project. Use the saved PixPack render to compare against the old result.

The MSI stores user data in %LOCALAPPDATA%\PixForge. A portable copy uses its own .local folder. MSI repair reinstalls application files. Uninstall preserves project and data folders. Save your work and close PixForge before upgrading.

## Edit and export

Add an image, choose a tool, preview and apply. Ctrl+S saves projects. Ctrl+E exports. Exports use sRGB by default. Choose Source RGB profile to convert to a supported RGB ICC profile. Metadata retention is a separate setting. JPEG and BMP flatten alpha against the selected matte. Use the File menu for source-only 16-bit PNG resizing. The editing canvas uses 8-bit RGBA.

**File → Disk cache limit** sets a MiB budget for reproducible renders. A limit of 0 MiB disables new disk-cached renders. Project assets and extracted PixPack media are outside this budget. An incompatible RGB ICC tag on a grayscale PNG is dropped while pixel samples are preserved.

Open **File → Diagnostics** to export hardware and provider details. Find pixforge.log in the data folder. Pass --safe-mode to PixForge.exe to start with CPU processing.
