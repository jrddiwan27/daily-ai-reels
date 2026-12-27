"""
VOICEOVER AGENT (v3.0 — Studio Kokoro ONNX + Dual-Speaker Banter + faster-whisper Alignment):
Generates crisp, natural narration cleanly offline via Kokoro ONNX (with auto-download on CI
and Edge-TTS fallback), aligns exact word & 2-4 word punch-burst timestamps via faster-whisper,
and computes cue timestamps for 3D WebGL scene transitions and Foley SFX triggers.
"""
import asyncio
import json
import os
import re
import subprocess
import numpy as np
import requests
import soundfile as sf
from dotenv import load_dotenv

load_dotenv()

KOKORO_DIR = "assets/kokoro"
MODEL_PATH = os.path.join(KOKORO_DIR, "kokoro-v1.0.int8.onnx")
VOICES_PATH = os.path.join(KOKORO_DIR, "voices-v1.0.bin")
KOKORO_URLS = {
    MODEL_PATH: "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx",
    VOICES_PATH: "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
}
SR = 24000


def ensure_kokoro_models() -> bool:
    os.makedirs(KOKORO_DIR, exist_ok=True)
    for local_path, url in KOKORO_URLS.items():
        if not os.path.exists(local_path) or os.path.getsize(local_path) < 100000:
            print(f"[*] Downloading Kokoro asset: {os.path.basename(local_path)}...")
            try:
                with requests.get(url, stream=True, timeout=120) as r:
                    r.raise_for_status()
                    with open(local_path, "wb") as f:
                        for chunk in r.iter_content(chunk_size=1024 * 256):
                            if chunk:
                                f.write(chunk)
            except Exception as e:
                print(f"[!] Failed downloading {url}: {e}")
                return False
    return os.path.exists(MODEL_PATH) and os.path.exists(VOICES_PATH)


def trim_wav(arr: np.ndarray, thresh: float = 0.008) -> np.ndarray:
    nz = np.where(np.abs(arr) > thresh)[0]
    if len(nz) == 0:
        return arr.astype(np.float32)
    s = max(0, int(nz[0]) - int(0.015 * SR))
    e = min(len(arr), int(nz[-1]) + int(0.030 * SR))
    return arr[s:e].astype(np.float32)


def group_punch_bursts(words: list[dict], max_words: int = 3, max_dur: float = 1.40) -> list[dict]:
    bursts = []
    cur = []
    for w in words:
        tok = w["word"].strip()
        if not tok:
            continue
        cur.append({"word": tok, "start": round(w["start"], 4), "end": round(w["end"], 4)})
        ends_clause = tok.endswith((".", "!", "?", ",", ";", ":"))
        span = cur[-1]["end"] - cur[0]["start"]
        if len(cur) >= max_words or ends_clause or span >= max_dur:
            bursts.append({
                "text": " ".join(x["word"] for x in cur),
                "start": cur[0]["start"],
                "end": cur[-1]["end"],
                "words": cur,
            })
            cur = []
    if cur:
        bursts.append({
            "text": " ".join(x["word"] for x in cur),
            "start": cur[0]["start"],
            "end": cur[-1]["end"],
            "words": cur,
        })
    for i in range(len(bursts) - 1):
        gap = bursts[i + 1]["start"] - bursts[i]["end"]
        if 0 < gap <= 0.28:
            bursts[i]["display_end"] = bursts[i + 1]["start"]
        else:
            bursts[i]["display_end"] = round(bursts[i]["end"] + 0.14, 4)
    if bursts:
        bursts[-1]["display_end"] = round(bursts[-1]["end"] + 0.35, 4)
    for b in bursts:
        b["display_start"] = b["start"]
    return bursts


_WHISPER_MODEL = None


def _get_whisper():
    global _WHISPER_MODEL
    if _WHISPER_MODEL is None:
        from faster_whisper import WhisperModel
        _WHISPER_MODEL = WhisperModel("base", device="cpu", compute_type="int8")
    return _WHISPER_MODEL


def align_wav_words(wav_path: str, fallback_text: str, seg_dur: float) -> list[dict]:
    try:
        model = _get_whisper()
        prompt_hint = re.sub(r"\bM C P\b", "MCP", fallback_text or "")
        prompt_hint = re.sub(r"\bA P I\b", "API", prompt_hint)
        prompt_hint = re.sub(r"\bL L M(s?)\b", r"LLM\1", prompt_hint)
        segments, _ = model.transcribe(wav_path, word_timestamps=True, vad_filter=False, initial_prompt=prompt_hint)
        words = []
        for seg in segments:
            if seg.words:
                for w in seg.words:
                    tok = w.word.strip()
                    if not tok:
                        continue
                    if words and (tok.startswith(".") or tok in (",", "!", "?", ";", ":")):
                        words[-1]["word"] += tok
                        words[-1]["end"] = round(float(w.end), 4)
                    else:
                        words.append({
                            "word": tok,
                            "start": round(float(w.start), 4),
                            "end": round(float(w.end), 4),
                        })
        if words:
            return words
    except Exception as e:
        print(f"[!] Whisper align fallback ({e})")

    # Uniform fallback if Whisper unavailable
    toks = fallback_text.split()
    if not toks:
        return []
    dt = seg_dur / len(toks)
    return [{"word": tk, "start": round(i * dt, 4), "end": round((i + 1) * dt, 4)} for i, tk in enumerate(toks)]


async def _edge_synth_to_wav(text: str, wav_path: str, voice: str = "en-US-AndrewNeural"):
    import edge_tts
    tmp_mp3 = wav_path + ".mp3"
    comm = edge_tts.Communicate(text, voice, rate="+10%")
    await comm.save(tmp_mp3)
    subprocess.run(
        ["ffmpeg", "-y", "-i", tmp_mp3, "-ar", str(SR), "-ac", "1", wav_path],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if os.path.exists(tmp_mp3):
        os.remove(tmp_mp3)


def run_voiceover_agent(script_path: str = "assets/viral_script.json", script_data: dict = None) -> dict:
    print("=" * 65)
    print("🎙️ [AGENT 3: VOICEOVER AGENT] Synthesizing Studio Narration + Whisper Sync...")
    print("=" * 65)

    if script_data is None:
        with open(script_path, "r") as f:
            script_data = json.load(f)

    archetype = script_data.get("archetype", "inside_tech")
    beats = script_data.get("beats") or []
    if not beats:
        raise ValueError("Script data missing beats.")

    use_kokoro = ensure_kokoro_models()
    kokoro = None
    if use_kokoro:
        from kokoro_onnx import Kokoro
        kokoro = Kokoro(MODEL_PATH, VOICES_PATH)
        print("    Primary Engine: Kokoro ONNX (Offline Studio Voice)")
    else:
        print("    Primary Engine: Edge-TTS Neural Fallback")

    seg_dir = "assets/audio_segs"
    os.makedirs(seg_dir, exist_ok=True)

    cursor = 0.12
    stitched = [np.zeros(int(cursor * SR), dtype=np.float32)]
    all_words = []
    beat_timings = []
    section_timings = []

    for i, b in enumerate(beats):
        raw_t = re.sub(r"[*_#`]", "", b.get("text", "")).strip()
        if not raw_t:
            continue
        clean_text = re.sub(r"@?jayant\.digitalstudio", "Jayant Digital Studio", raw_t, flags=re.IGNORECASE)
        clean_text = re.sub(r"\bG\s+P\s+U\b", "GPU", clean_text)
        spk = b.get("speaker")
        seg_wav = os.path.join(seg_dir, f"seg_{i:02d}_{b.get('id', i)}.wav")

        if kokoro is not None:
            if archetype == "eli5_dialogue":
                voice = "af_heart" if spk == "learner" else "am_puck"
                speed = 1.07 if spk == "learner" else 1.05
            elif archetype in ("comic_story", "sketch_paradox"):
                voice = "am_onyx"
                speed = 0.97
            elif archetype in ("editorial_showcase", "warroom_arch", "inside_tech"):
                voice = "am_fenrir"
                speed = 1.13 if archetype == "editorial_showcase" else 1.09
            else:
                voice = "am_michael"
                speed = 1.10
            raw_audio, _ = kokoro.create(clean_text, voice=voice, speed=speed, lang="en-us")
            seg = trim_wav(raw_audio)
            sf.write(seg_wav, seg, SR)
        else:
            edge_v = "en-US-AvaNeural" if spk == "learner" else "en-US-AndrewNeural"
            asyncio.run(_edge_synth_to_wav(clean_text, seg_wav, edge_v))
            seg, _ = sf.read(seg_wav, dtype="float32")
            seg = trim_wav(seg)
            sf.write(seg_wav, seg, SR)

        dur_s = len(seg) / SR
        words_local = align_wav_words(seg_wav, clean_text, dur_s)
        if archetype in ("comic_story", "sketch_paradox"):
            pause = 0.14 if i < len(beats) - 1 else 0.50
        elif archetype == "eli5_dialogue":
            pause = (0.02 if len(clean_text.split()) <= 3 else 0.06) if i < len(beats) - 1 else 0.42
        else:
            pause = (0.02 if archetype == "editorial_showcase" else 0.08) if i < len(beats) - 1 else 0.40

        for w in words_local:
            entry = {
                "word": w["word"],
                "start": round(cursor + w["start"], 4),
                "end": round(cursor + w["end"], 4),
                "section": b.get("id", f"b{i}"),
            }
            if spk:
                entry["speaker"] = spk
            all_words.append(entry)

        b_end = round(cursor + dur_s + pause, 4)
        beat_info = {
            "id": b.get("id", f"b{i}"),
            "text": clean_text,
            "start": round(cursor, 4),
            "duration": round(dur_s, 4),
            "end": b_end,
        }
        if spk:
            beat_info["speaker"] = spk
        if b.get("cam"):
            beat_info["cam"] = b["cam"]
        if b.get("wb"):
            beat_info["wb"] = b["wb"]
        if b.get("board_mode"):
            beat_info["board_mode"] = b["board_mode"]
        beat_timings.append(beat_info)
        section_timings.append({
            "id": i,
            "label": b.get("id", f"b{i}"),
            "text": clean_text,
            "start": round(cursor, 2),
            "duration": round(dur_s, 2),
            "end": round(cursor + dur_s, 2),
        })

        stitched.append(seg)
        stitched.append(np.zeros(int(pause * SR), dtype=np.float32))
        cursor = b_end

    full_vo = np.concatenate(stitched)
    total_dur = round(len(full_vo) / SR, 4)

    os.makedirs("assets", exist_ok=True)
    voice_wav = "assets/voice.wav"
    voice_mp3 = "assets/voice.mp3"
    sf.write(voice_wav, full_vo.astype(np.float32), SR)
    subprocess.run(
        ["ffmpeg", "-y", "-i", voice_wav, "-ar", "44100", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "192k", voice_mp3],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    bursts = group_punch_bursts(all_words, max_words=3, max_dur=1.40)
    # Attach speaker tag to bursts for dialogue badge
    for br in bursts:
        for w in all_words:
            if abs(w["start"] - br["start"]) < 0.05 and w.get("speaker"):
                br["speaker"] = w["speaker"]
                break

    # Map beat start cues cleanly for 3D scene transitions
    cues = {}
    for idx, bt in enumerate(beat_timings):
        if idx == 0:
            cues["b0"] = bt["start"]
        elif idx == len(beat_timings) - 1:
            cues["cta"] = bt["start"]
        else:
            cues[f"b{idx}"] = bt["start"]

    tl = {
        "fps": 30,
        "width": int(os.getenv("RENDER_WIDTH", "1080")),
        "height": int(os.getenv("RENDER_HEIGHT", "1920")),
        "total_duration": total_dur,
        "archetype": archetype,
        "cues": cues,
        "beats": beat_timings,
        "words": all_words,
        "bursts": bursts,
    }
    with open("assets/timeline.json", "w") as f:
        json.dump(tl, f, indent=2)
    with open("assets/section_timings.json", "w") as f:
        json.dump(section_timings, f, indent=2)
    with open("assets/word_timeline.json", "w") as f:
        json.dump(all_words, f, indent=2)

    print(f"[✓] Voiceover Complete: {total_dur:.2f}s | {len(bursts)} 2-4w punch bursts | {len(beat_timings)} beats")
    return {
        "audio_path": voice_wav,
        "mp3_path": voice_mp3,
        "duration": total_dur,
        "total_words": len(all_words),
        "timeline": tl,
        "section_timings": section_timings,
        "word_timeline": all_words,
    }


if __name__ == "__main__":
    run_voiceover_agent()
