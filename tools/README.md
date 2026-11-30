# AI tools

The app expects:

- `realesrgan/realesrgan-ncnn-vulkan.exe` + `models/` ([Real-ESRGAN v0.2.5.0](https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.2.5.0)): upscaling
- `rife/rife-ncnn-vulkan.exe` + `rife-v4.6/` ([rife-ncnn-vulkan 20221029](https://github.com/nihui/rife-ncnn-vulkan/releases/tag/20221029)): smoother motion

They're not stored in git. `start.bat` downloads them on first run, or run:

```
python scripts\fetch_tools.py
```
