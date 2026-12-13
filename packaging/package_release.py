"""Create split Windows and Whisper-model ZIPs for a GitHub release."""
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "dist" / "NafasStudio"
MODEL = APP / "_internal" / "whisper-model"
OUT = ROOT / "release_staging" / "v1.0.2"

if not (APP / "NafasStudio.exe").is_file():
    raise SystemExit("Build the application first: dist/NafasStudio/NafasStudio.exe is missing")
if not (MODEL / "model.bin").is_file():
    raise SystemExit("Bundled Whisper model is missing from the build")

OUT.mkdir(parents=True, exist_ok=True)
app_zip = OUT / "NafasStudio-Windows-x64.zip"
model_zip = OUT / "NafasStudio-Whisper-large-v3-turbo.zip"

with ZipFile(app_zip, "w", compression=ZIP_STORED, allowZip64=True) as archive:
    for path in APP.rglob("*"):
        if not path.is_file() or MODEL in path.parents:
            continue
        archive.write(path, Path("NafasStudio") / path.relative_to(APP))

with ZipFile(model_zip, "w", compression=ZIP_STORED, allowZip64=True) as archive:
    for path in MODEL.rglob("*"):
        if path.is_file():
            archive.write(path, Path("NafasStudio/_internal/whisper-model") / path.relative_to(MODEL))

for path in (app_zip, model_zip):
    print(f"{path.name}: {path.stat().st_size:,} bytes")
