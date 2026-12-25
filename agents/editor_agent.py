"""
EDITOR AGENT (v7.0 — Parallel Playwright WebGL Renderer + -14 LUFS Studio Foley Mix):
Serves the Three.js 3D composition over an ephemeral localhost HTTP server,
captures all frames cleanly using Playwright Chromium (ANGLE/Metal on macOS, SwiftShader on CI),
synthesizes frame-accurate Foley SFX + ducked BGM normalized to -14 LUFS via sfx_dsp.py,
and muxes the crisp 1080x1920/4K H.264 High MP4 without appending mismatched webcam outros.
"""
import concurrent.futures
import functools
import http.server
import json
import math
import os
import platform
import shutil
import subprocess
import threading
import time
import numpy as np
import soundfile as sf
from scipy.signal import butter, filtfilt
from playwright.sync_api import sync_playwright

import pipeline.sfx_dsp as sfxlib

SR_DSP = 24000
SR_MASTER = 48000


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, format, *args):
        pass


class FastHTTPServer(http.server.ThreadingHTTPServer):
    request_queue_size = 128
    daemon_threads = True
    allow_reuse_address = True


def _start_server(root_dir: str):
    handler = functools.partial(QuietHandler, directory=root_dir)
    httpd = FastHTTPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def _find_browser_launch_kwargs():
    system = platform.system()
    if system == "Darwin":
        for cand in (
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Users/jd/Library/Caches/ms-playwright/chromium-1248/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
        ):
            if os.path.exists(cand):
                return {
                    "executable_path": cand,
                    "headless": True,
                    "args": [
                        "--enable-webgl",
                        "--use-gl=angle",
                        "--enable-gpu-rasterization",
                        "--ignore-gpu-blocklist",
                        "--disable-gpu-vsync",
                    ],
                }
    # Linux / GitHub Actions CI: use Playwright-managed Chromium + SwiftShader ANGLE
    return {
        "headless": True,
        "args": [
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--enable-webgl",
            "--use-gl=angle",
            "--use-angle=swiftshader",
            "--enable-unsafe-swiftshader",
            "--ignore-gpu-blocklist",
        ],
    }


def _render_chunk(args):
    worker_id, url, frames_dir, frame_indices, fps, width, height, launch_kwargs = args
    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs)
        page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
        page.goto(url, wait_until="networkidle")
        page.wait_for_function("window.__READY__ === true", timeout=45000)

        for idx, fi in enumerate(frame_indices):
            t = fi / fps
            page.evaluate(f"window.renderFrameAtTime({t});")
            out_path = os.path.join(frames_dir, f"frame_{fi:05d}.jpg")
            page.screenshot(path=out_path, type="jpeg", quality=94)
            if worker_id == 0 and (idx % 60 == 0 or idx == len(frame_indices) - 1):
                print(f"    [WebGL worker 0] frame {idx + 1}/{len(frame_indices)} ({t:.2f}s)", flush=True)
        browser.close()


def _load_mono_resamp(path: str, sr: int) -> np.ndarray:
    tmp = path + f".tmp_{sr}.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-i", path, "-ar", str(sr), "-ac", "1", tmp],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    arr, _ = sf.read(tmp, dtype="float32")
    os.remove(tmp)
    return arr


def _place(track: np.ndarray, t_sec: float, clip: np.ndarray, sr: int, gain: float = 1.0):
    idx = int(round(t_sec * sr))
    if idx < 0:
        clip = clip[-idx:]
        idx = 0
    if idx >= len(track) or len(clip) == 0:
        return
    n = min(len(clip), len(track) - idx)
    track[idx : idx + n] += clip[:n].astype(np.float32) * gain


def produce_3d_master_audio(
    voice_path: str = "assets/voice.wav",
    sfx_cues_path: str = "assets/sfx_cues.json",
    timeline_path: str = "assets/timeline.json",
    bgm_path: str = "assets/bg_music.wav",
    out_mp3: str = "assets/master_audio.mp3",
    duration: float = 24.0,
) -> str:
    vo_24 = _load_mono_resamp(voice_path, SR_DSP)
    total_n_24 = max(len(vo_24), int(round(duration * SR_DSP)))
    if len(vo_24) < total_n_24:
        vo_24 = np.pad(vo_24, (0, total_n_24 - len(vo_24)))

    sfx_24 = np.zeros(total_n_24, dtype=np.float32)
    cues = []
    if os.path.exists(sfx_cues_path):
        with open(sfx_cues_path) as f:
            cues = json.load(f)

    for c in cues:
        ct = float(c.get("time", 0.0))
        tp = c.get("type", "pop")
        if tp == "boom":
            _place(sfx_24, ct, sfxlib.boom(0.30), SR_DSP)
        elif tp == "whoosh":
            _place(sfx_24, ct, sfxlib.whoosh(0.38, 0.20), SR_DSP)
        elif tp == "crack":
            _place(sfx_24, ct, sfxlib.crack(0.24), SR_DSP)
            _place(sfx_24, ct, sfxlib.thud(0.18), SR_DSP)
        elif tp == "glitch":
            _place(sfx_24, ct, sfxlib.glitch(0.20), SR_DSP)
        elif tp == "sparkle":
            _place(sfx_24, ct, sfxlib.sparkle(0.18), SR_DSP)
        elif tp == "notify":
            _place(sfx_24, ct, sfxlib.notify(0.20), SR_DSP)
        elif tp == "tick":
            _place(sfx_24, ct, sfxlib.tick(0.16), SR_DSP)
        else:
            _place(sfx_24, ct, sfxlib.pop(1050, 0.20), SR_DSP)

    # Subtle key click per caption punch burst
    if os.path.exists(timeline_path):
        with open(timeline_path) as f:
            tl = json.load(f)
        for bi, br in enumerate(tl.get("bursts", [])):
            if bi > 0:
                _place(sfx_24, float(br["start"]), sfxlib.key(0.045), SR_DSP)

    # Mix voice + SFX + voice-ducked BGM
    mix_24 = vo_24 * 0.94 + sfx_24 * 0.65
    if os.path.exists(bgm_path):
        bed_24 = _load_mono_resamp(bgm_path, SR_DSP)
        if len(bed_24) < total_n_24:
            bed_24 = np.tile(bed_24, (total_n_24 // len(bed_24)) + 1)[:total_n_24]
        else:
            bed_24 = bed_24[:total_n_24]
        b, a = butter(3, min(6.0 / (SR_DSP * 0.5), 0.98), btype="low")
        env = filtfilt(b, a, np.abs(vo_24)).astype(np.float32)
        env_n = np.clip(env / (np.percentile(env, 95) + 1e-6), 0.0, 1.0)
        duck = 1.0 - 0.62 * env_n
        fade_out = np.minimum(1.0, np.arange(total_n_24)[::-1] / (0.65 * SR_DSP))
        mix_24 = mix_24 + bed_24 * duck * fade_out * 0.14

    peak = float(np.max(np.abs(mix_24)))
    if peak > 0.92:
        mix_24 = mix_24 * (0.92 / peak)

    tmp_wav = out_mp3 + ".tmp24.wav"
    sf.write(tmp_wav, mix_24.astype(np.float32), SR_DSP)
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", tmp_wav,
            "-ar", str(SR_MASTER), "-ac", "2",
            "-af", "loudnorm=I=-14:TP=-1.2:LRA=8",
            "-c:a", "libmp3lame", "-b:a", "256k",
            out_mp3,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    os.remove(tmp_wav)
    return out_mp3


def run_editor_agent(
    raw_video_path: str = "out/raw_video.mp4",
    voice_path: str = "assets/voice.wav",
    output_final_path: str = "out/daily-reel.mp4",
    duration: float = None,
    slot_id: int = 1,
) -> dict:
    print("=" * 65)
    print("🎬 [AGENT 5: EDITOR AGENT] Parallel 3D WebGL Render + -14 LUFS Master...")
    print("=" * 65)
    t0 = time.time()
    os.makedirs("out", exist_ok=True)
    os.makedirs(os.path.dirname(output_final_path) or ".", exist_ok=True)

    with open("assets/timeline.json") as f:
        tl = json.load(f)
    with open("assets/scene_config.json") as f:
        cfg = json.load(f)

    fps = int(tl.get("fps", 30))
    width = int(cfg.get("width", 1080))
    height = int(cfg.get("height", 1920))
    dur = float(duration or tl.get("total_duration", 24.0))
    total_frames = int(math.ceil(dur * fps))
    tpl_rel = cfg.get("template_path", "assets/3d/templates/inside_tech.html").lstrip("/")

    # 1. Master broadcast audio first
    print("[1/3] Mastering 48kHz stereo Foley + voice-ducked BGM (-14 LUFS)...")
    vo_in = voice_path if os.path.exists(voice_path) else "assets/voice.mp3"
    master_audio_path = produce_3d_master_audio(voice_path=vo_in, duration=dur)
    print(f"[✓] Studio audio mastered: {master_audio_path}")

    # 2. Render Three.js WebGL frames via Playwright
    frames_dir = os.path.join("out", f"_frames_slot_{slot_id}")
    if os.path.exists(frames_dir):
        shutil.rmtree(frames_dir)
    os.makedirs(frames_dir, exist_ok=True)

    root_dir = os.path.abspath(".")
    httpd, port = _start_server(root_dir)
    url = f"http://127.0.0.1:{port}/{tpl_rel}?tl=../../timeline.json&cfg=../../scene_config.json"

    workers = int(os.getenv("WEBGL_WORKERS", "3" if platform.system() == "Darwin" else "2"))
    launch_kwargs = _find_browser_launch_kwargs()
    all_indices = list(range(total_frames))
    chunks = [all_indices[i::workers] for i in range(workers)]
    worker_args = [
        (wi, url, frames_dir, ch, fps, width, height, launch_kwargs)
        for wi, ch in enumerate(chunks)
        if ch
    ]

    try:
        print(f"[2/3] Rendering {total_frames} 3D WebGL frames ({width}x{height} @ {fps}fps) across {len(worker_args)} workers...")
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(worker_args)) as ex:
            list(ex.map(_render_chunk, worker_args))
    finally:
        httpd.shutdown()

    # 3. Assemble final H.264 High MP4 (Video + -14 LUFS Studio Audio)
    print("[3/3] Encoding broadcast MP4 with FFmpeg...")
    ffmpeg_raw_cmd = [
        "ffmpeg", "-y",
        "-framerate", str(fps),
        "-i", os.path.join(frames_dir, "frame_%05d.jpg"),
        "-i", master_audio_path,
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "17",
        "-profile:v", "high",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "256k",
        "-ar", "48000",
        "-ac", "2",
        "-movflags", "+faststart",
        "-shortest",
        output_final_path,
    ]
    subprocess.run(ffmpeg_raw_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    shutil.copyfile(output_final_path, raw_video_path)
    shutil.rmtree(frames_dir, ignore_errors=True)

    elapsed = time.time() - t0
    probe = json.loads(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,duration,r_frame_rate", "-of", "json", output_final_path],
            text=True,
        )
    )["streams"][0]

    manifest = {
        "status": "COMPLETED",
        "video_path": output_final_path,
        "width": probe.get("width"),
        "height": probe.get("height"),
        "duration": float(probe.get("duration", dur)),
        "fps": probe.get("r_frame_rate"),
        "master_audio": master_audio_path,
        "archetype": cfg.get("archetype"),
        "render_elapsed_seconds": round(elapsed, 2),
    }
    with open("assets/editor_manifest.json", "w") as f:
        json.dump(manifest, f, indent=2)
    print(f"[✓] Final 3D Video Assembled in {elapsed:.1f}s -> {output_final_path}")
    return manifest


if __name__ == "__main__":
    run_editor_agent()
