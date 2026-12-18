"""Grab sample frames from a rendered video for visual QA.

Usage:
    python extract_frames.py <video.mp4> [--count 6] [--at 31.5]

Writes <video_dir>/frames/<stem>_<n>.png and prints JSON with the paths and duration.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def _prepend_tool_dirs() -> None:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from render import tool_dirs

    os.environ["PATH"] = os.pathsep.join(tool_dirs() + [os.environ.get("PATH", "")])


_prepend_tool_dirs()


def ffbin(name: str) -> str:
    path = shutil.which(name)
    if not path:
        try:
            import imageio_ffmpeg  # bundled ffmpeg, if present

            if name == "ffmpeg":
                return imageio_ffmpeg.get_ffmpeg_exe()
        except ImportError:
            pass
        raise SystemExit(f"{name} not found on PATH")
    return path


def duration(video: Path) -> float:
    try:
        out = subprocess.run([ffbin("ffprobe"), "-v", "error", "-show_entries", "format=duration",
                              "-of", "default=nw=1:nk=1", str(video)], capture_output=True, text=True, check=True)
        return float(out.stdout.strip())
    except (SystemExit, subprocess.CalledProcessError, ValueError):
        # No ffprobe: ask ffmpeg and parse "Duration: hh:mm:ss.xx"
        r = subprocess.run([ffbin("ffmpeg"), "-i", str(video)], capture_output=True, text=True)
        import re

        m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
        if not m:
            raise SystemExit("Cannot read video duration")
        h, mnt, s = m.groups()
        return int(h) * 3600 + int(mnt) * 60 + float(s)


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--count", type=int, default=6)
    ap.add_argument("--at", type=float, nargs="*", help="extra timestamps (seconds), e.g. to re-check a flagged moment")
    args = ap.parse_args()

    video = Path(args.video).resolve()
    dur = duration(video)
    out_dir = video.parent / "frames"
    out_dir.mkdir(exist_ok=True)
    frames = []
    for i in range(args.count):
        t = dur * (0.12 + 0.76 * i / max(1, args.count - 1))
        png = out_dir / f"{video.stem}_{i + 1}.png"
        subprocess.run([ffbin("ffmpeg"), "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(video),
                        "-frames:v", "1", str(png)], check=True)
        frames.append({"t": round(t, 2), "png": str(png)})
    for j, t in enumerate(args.at or []):
        png = out_dir / f"{video.stem}_at{t:g}.png"
        subprocess.run([ffbin("ffmpeg"), "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(video),
                        "-frames:v", "1", str(png)], check=True)
        frames.append({"t": round(t, 2), "png": str(png)})
    print(json.dumps({"video": str(video), "duration": round(dur, 2), "frames": frames}, indent=2))


if __name__ == "__main__":
    main()
