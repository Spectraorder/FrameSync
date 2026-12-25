"""Finds external subtitle files for a video (mpv does the parsing and drawing)."""
from pathlib import Path

SUB_EXTS = {".srt", ".vtt", ".ass", ".ssa"}
SUB_DIRS = {"sub", "subs", "subtitle", "subtitles", "字幕"}


def find_external_subs(video_path: str) -> list[str]:
    """Subtitle files for a video: same folder with a matching name, or a Subs/ style subfolder
    (either Subs/<name>.*.srt or Subs/<video name>/*.srt)."""
    v = Path(video_path)
    stem = v.stem.lower()
    is_sub = lambda p: p.is_file() and p.suffix.lower() in SUB_EXTS  # noqa: E731
    out = []
    try:
        entries = list(v.parent.iterdir())
    except OSError:
        return []
    out += [p for p in entries if is_sub(p) and p.stem.lower().startswith(stem)]
    for d in entries:
        if d.is_dir() and d.name.lower() in SUB_DIRS:
            try:
                out += [p for p in d.iterdir() if is_sub(p) and p.stem.lower().startswith(stem)]
                per_video = d / v.stem
                if per_video.is_dir():
                    out += [p for p in per_video.iterdir() if is_sub(p)]
            except OSError:
                pass
    return sorted({str(p) for p in out}, key=lambda p: (len(p), p))
