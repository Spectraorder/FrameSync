"""Check an installed copy of the player on a build machine (see .github/workflows/build.yml).

Usage:  python check_installed.py APP INSTALLER     needs ffmpeg and a screen
Plays a generated video with the app's own --self-test, then lets the app update itself from a small
local server. Results are printed and, on GitHub, attached to the run as notices.
"""
import functools
import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

app, installer = Path(sys.argv[1]), Path(sys.argv[2]).resolve()
work = Path("check").resolve()
shutil.rmtree(work, ignore_errors=True)
work.mkdir()
failed = False


def tell(title, text, bad=False):
    global failed
    failed |= bad
    print(f"--- {title}\n{text}", flush=True)
    if os.environ.get("GITHUB_ACTIONS"):
        text = text.replace("%", "%25").replace("\r", "").replace("\n", "%0A")
        print(f"::{'error' if bad else 'notice'} title={title}::{text}", flush=True)


def photograph(name):
    """What is really on the screen: (file, number of different colours in its middle), or None."""
    png = work / f"{name}.png"
    grab = {"win32": ["-f", "gdigrab", "-i", "desktop"], "linux": ["-f", "x11grab", "-i", os.environ.get("DISPLAY", "")]}
    if sys.platform == "darwin":
        cmd = ["screencapture", "-x", str(png)]
    else:
        cmd = ["ffmpeg", "-v", "error", "-y", *grab[sys.platform], "-frames:v", "1", str(png)]
    if subprocess.run(cmd, capture_output=True).returncode or not png.exists():
        return None
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", png, "-vf", "crop=iw/3:ih/3,scale=32:18:flags=neighbor", "-f",
                          "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    return png, len({raw[i:i + 3] for i in range(0, len(raw), 3)})


def run(report, video="none", photos=None, **env):
    log = report.with_suffix(".log")
    with open(log, "wb") as f:
        p = subprocess.Popen([str(app), "--self-test", str(video), str(report)], env={**os.environ, **env}, stdout=f,
                             stderr=subprocess.STDOUT)
        end = time.monotonic() + 170
        while p.poll() is None and time.monotonic() < end:
            time.sleep(1.5)
            if photos is not None and (shot := photograph(f"screen-{len(photos):02}")):
                photos.append(shot)
        if p.poll() is None:
            if shutil.which("gdb"):
                stacks = subprocess.run(["gdb", "-p", str(p.pid), "-batch", "-ex", "thread apply all bt 14"], capture_output=True, text=True)
                for i in range(0, min(len(stacks.stdout), 15000), 3500):
                    tell(f"stuck here {i}", stacks.stdout[i:i + 3500], True)
            trace = report.with_suffix(".trace")
            tell("stuck", trace.read_text() if trace.exists() else "no trace", True)
            p.kill()
    out = log.read_text(encoding="utf-8", errors="replace")[-3000:]
    try:
        return json.loads(report.read_text(encoding="utf-8")), f"exit {p.returncode}\n{out}"
    except (OSError, ValueError):
        return {"ok": False, "checks": []}, f"no report, exit {p.returncode}\n{out}"


def show(title, r, log):
    lines = [f"{k}: {v}" for k, v in r.items() if k not in ("ok", "checks")]
    lines += [f"{'ok  ' if c['ok'] else 'FAIL'} {c['name']}  {c['detail']}" for c in r["checks"]]
    tell(title, "\n".join(lines) + "\n" + log, not r["ok"])


# ---- playback
video = work / "sample 视频.mkv"
subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=24000/1001:d=90", "-f", "lavfi", "-i",
                "sine=440:d=90", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", video], check=True)
photos = []
result, log = run(work / "report.json", video, photos)
if os.environ.get("WAYLAND_DISPLAY") is None or os.environ.get("DISPLAY"):
    best = max(photos, key=lambda s: s[1], default=(None, 0))
    good = sum(colours > 20 for _, colours in photos)
    result["checks"].append({"name": "video visible on the screen", "ok": good >= 5, "detail": f"{good} of {len(photos)} screenshots"})
    result["ok"] &= good >= 5
    if best[0]:
        shutil.copy(best[0], work / "report-screen.png")
show("Self-test", result, log)
# ---- updating: pretend to be an old version, and offer the installer this copy came from
about = next(p for p in (app.parent / "_internal", app.parent.parent / "Resources", app.parent.parent / "Frameworks")
             if (p / "pyproject.toml").exists()) / "pyproject.toml"
version = re.search(r'^version = "(.+)"', about.read_text(encoding="utf-8"), re.M)[1]


class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/latest":
            return super().do_GET()
        body = json.dumps({"tag_name": f"v{version}", "assets": [{
            "name": installer.name, "size": installer.stat().st_size, "browser_download_url": f"{base}/{installer.name}",
            "digest": "sha256:" + hashlib.sha256(installer.read_bytes()).hexdigest()}]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=installer.parent))
base = f"http://127.0.0.1:{server.server_port}"
threading.Thread(target=server.serve_forever, daemon=True).start()


def running():
    if sys.platform == "win32":
        return "FrameSyncPlayer.exe" in subprocess.run(["tasklist"], capture_output=True, text=True).stdout
    return subprocess.run(["pgrep", "-x", "FrameSyncPlayer"], capture_output=True).returncode == 0


for how in ("now",) if sys.platform.startswith("linux") else ("close", "now"):
    about.write_text(about.read_text(encoding="utf-8").replace(f'version = "{version}"', 'version = "0.0.1"'), encoding="utf-8")
    r, log = run(work / f"update-{how}.json", FRAMESYNC_PROFILE="UpdateTest", FRAMESYNC_UPDATE_API=f"{base}/latest",
                 FRAMESYNC_UPDATE_DOWNLOADS=base, FRAMESYNC_TEST_UPDATE=how)
    start = time.monotonic()
    while time.monotonic() - start < 120:
        time.sleep(1)
        try:
            if f'version = "{version}"' in about.read_text(encoding="utf-8") and (how == "close" or running()):
                break
        except OSError:
            pass  # being replaced right now
    time.sleep(5)
    text = about.read_text(encoding="utf-8") if about.exists() else ""
    r["checks"] += [{"name": "new version installed", "ok": f'version = "{version}"' in text, "detail": f"{time.monotonic() - start:.0f} s"},
                    {"name": "started again" if how == "now" else "stays closed", "ok": running() == (how == "now"), "detail": ""}]
    r["ok"] = all(c["ok"] for c in r["checks"])
    show(f"Update ({how})", r, log)
    if running():
        subprocess.run(["taskkill", "/IM", "FrameSyncPlayer.exe"] if sys.platform == "win32" else ["pkill", "-x", "FrameSyncPlayer"],
                       capture_output=True)
        time.sleep(3)
sys.exit(failed)
