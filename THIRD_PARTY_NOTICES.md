# Third-party components bundled with نَفَس Studio

This portable Windows package includes third-party open-source software and a speech-recognition model. The application remains usable offline after extraction.

## FFmpeg 9.0.2 Essentials (Gyan.dev)

`ffmpeg.exe`, `ffprobe.exe`, and `ffplay.exe` are separate executables from the static Windows Essentials build. That build enables GPL and version-3 components and is distributed under GPL-3.0-or-later. The application invokes the executables as child processes and does not link to FFmpeg libraries.

- Build and download page: https://www.gyan.dev/ffmpeg/builds/
- Corresponding FFmpeg source commit: https://github.com/FFmpeg/FFmpeg/commit/74e4393595
- FFmpeg legal information: https://ffmpeg.org/legal.html
- GPLv3 license text: https://www.gnu.org/licenses/gpl-3.0.txt
- Build information: `ffmpeg -version` and `ffmpeg -buildconf`

## Whisper model

The bundled `large-v3-turbo` CTranslate2 model is from the `mobiuslabsgmbh/faster-whisper-large-v3-turbo` repository at revision `0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf`. The model repository declares MIT licensing. The underlying OpenAI Whisper large-v3-turbo model also declares MIT.

- Model source: https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo
- Upstream model: https://huggingface.co/openai/whisper-large-v3-turbo

## Python runtime packages

The bundled Python application uses PyInstaller, faster-whisper, CTranslate2, PyAV, tokenizers, Hugging Face Hub, and their runtime dependencies. Consult each package's included metadata and license files in `_internal` for its license terms.

