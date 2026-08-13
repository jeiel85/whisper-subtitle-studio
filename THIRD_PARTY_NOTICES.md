# Third-party notices

Whisper Subtitle Studio is a local-first desktop application. The items below are
bundled in the Windows application or are downloaded only after the user requests
that runtime/model. Their original licenses and notices remain applicable.

| Component | Version / revision | Source | License |
| --- | --- | --- | --- |
| Python | 3.11 | https://www.python.org/ | PSF-2.0 |
| PySide6 / Qt | 6.11.1 | https://doc.qt.io/qtforpython-6/ | LGPL-3.0-only / GPL-3.0-only / commercial |
| faster-whisper | 1.2.1 | https://github.com/SYSTRAN/faster-whisper | MIT |
| CTranslate2 | 4.8.1 | https://github.com/OpenNMT/CTranslate2 | MIT |
| PyAV / FFmpeg libraries | 13.1.0 | https://github.com/PyAV-Org/PyAV | BSD-3-Clause; FFmpeg components retain their respective licenses |
| httpx | 0.28.1 | https://github.com/encode/httpx | BSD-3-Clause |
| Hugging Face Hub | 1.27.0 | https://github.com/huggingface/huggingface_hub | Apache-2.0 |
| llama.cpp runtime | b10410 | https://github.com/ggml-org/llama.cpp | MIT |
| FFmpeg essentials runtime | 9.0.1 | https://www.gyan.dev/ffmpeg/builds/ | GPL-3.0-or-later (per build configuration) |
| Whisper CTranslate2 models | catalog-pinned commits | https://huggingface.co/Systran | MIT |
| Qwen3 0.6B GGUF | `23749fefcc72300e3a2ad315e1317431b06b590a` | https://huggingface.co/Qwen/Qwen3-0.6B-GGUF | Apache-2.0 |

The executable does not contain Whisper or Qwen weights. The application records
the immutable catalog revision before downloading them. Review each upstream
project's complete license text and any model-card conditions before redistribution.
