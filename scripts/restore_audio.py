#!/usr/bin/env python3
"""Export the workshop film's embedded audio as an MP3 for offline editing."""

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import NamedTemporaryFile


ROOT = Path(__file__).resolve().parents[1]
VIDEO_DIR = ROOT / "static" / "videos"
AUDIO_DIR = ROOT / "static" / "audio"
SOURCE = VIDEO_DIR / "hero_wood.mp4"
OUTPUT = AUDIO_DIR / "hero_wood_original.mp3"


def run_ffmpeg(executable, *args):
    subprocess.run(
        [executable, "-nostdin", "-hide_banner", "-loglevel", "error", "-xerror", *args],
        check=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )


def restore(executable):
    if VIDEO_DIR.resolve() != VIDEO_DIR or AUDIO_DIR.resolve() != AUDIO_DIR:
        raise OSError("The static media directories must resolve inside the project without links.")
    if not SOURCE.is_file():
        raise FileNotFoundError(f"Source video is missing: {SOURCE}")

    AUDIO_DIR.mkdir(exist_ok=True)
    with NamedTemporaryFile(
        dir=AUDIO_DIR, prefix=".hero_wood_original-", suffix=".tmp", delete=False
    ) as file:
        temporary = Path(file.name)
    try:
        run_ffmpeg(
            executable, "-y", "-i", str(SOURCE), "-map", "0:a:0", "-vn",
            "-c:a", "libmp3lame", "-b:a", "192k", "-ar", "44100", "-f", "mp3", str(temporary),
        )
        if temporary.stat().st_size == 0:
            raise OSError("FFmpeg produced an empty soundtrack.")
        run_ffmpeg(executable, "-i", str(temporary), "-map", "0:a:0", "-f", "null", "-")
        temporary.chmod(0o644)
        temporary.replace(OUTPUT)
    finally:
        temporary.unlink(missing_ok=True)

    print(f"Exported {OUTPUT.relative_to(ROOT)} (44,100 Hz MP3 at 192 kb/s)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ffmpeg", default="ffmpeg", help="FFmpeg executable name or path")
    executable = shutil.which(parser.parse_args().ffmpeg)
    if executable is None:
        print(
            "FFmpeg was not found. Install FFmpeg with libmp3lame and add it to PATH or use --ffmpeg.",
            file=sys.stderr,
        )
        return 1
    try:
        restore(executable)
    except subprocess.CalledProcessError as error:
        detail = error.stderr.strip() or f"exit code {error.returncode}"
        print(f"FFmpeg failed: {detail}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Audio restore failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
