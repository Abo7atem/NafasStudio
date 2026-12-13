"""Download the pinned local CTranslate2 Whisper model used by Nafas Studio."""
from pathlib import Path

from huggingface_hub import snapshot_download


if __name__ == "__main__":
    path = snapshot_download(
        repo_id="mobiuslabsgmbh/faster-whisper-large-v3-turbo",
        revision="0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf",
        local_dir=Path(__file__).resolve().parent / "whisper-model",
    )
    print(f"Whisper model is ready: {path}")
