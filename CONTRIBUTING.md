# Contributing to PixForge

Use [Issues](https://github.com/Baglare/PixForge/issues) to discuss a bug or a larger change. Search existing issues first. Include the PixForge version, Windows version, processing backend and the smallest practical reproduction. Use synthetic inputs or material you can share.

Run the app from source using the [setup instructions](README.md#run-from-source). Keep changes focused and run the narrowest relevant tests. The core automated suite can be run with the project environment.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"
```

Some standalone lab scripts require separate model weights, data or runtimes. The ComfyUI lab scripts use `PIXFORGE_COMFYUI_DIR`. The LaMa CUDA lab script expects `PIXFORGE_CUDA_PYTHON`.

Keep model weights, private images, user profiles and generated packages out of Git. Include provenance, a pinned source and the exact weight's terms for any model catalogue change. Contributions to original project code are submitted under the [MIT licence](LICENSE). Preserve existing third-party notices.
