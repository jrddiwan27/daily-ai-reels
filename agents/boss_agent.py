import glob
import json
import math
import os
import subprocess
import time
from PIL import Image, ImageDraw


class BossAgent:
    """
    BOSS AGENT (v7.0):
    Extracts beat-aligned high-res keyframes across the 3D WebGL video, builds a visual
    QC contact sheet (`out/boss_review/contact_sheet.jpg`), and stages the final verdict.
    """

    def __init__(self):
        self.review_dir = "out/boss_review"
        os.makedirs(self.review_dir, exist_ok=True)

    def extract_review_keyframes(self, video_path: str = "out/daily-reel.mp4", duration: float = 24.0):
        for f in glob.glob(f"{self.review_dir}/*.jpg"):
            os.remove(f)

        sample_times = []
        if os.path.exists("assets/timeline.json"):
            try:
                with open("assets/timeline.json") as f:
                    tl = json.load(f)
                beats = tl.get("beats") or []
                picked = beats if len(beats) <= 12 else [beats[round(i * (len(beats) - 1) / 11)] for i in range(12)]
                for idx, b in enumerate(picked):
                    t_mid = min(max(0.2, duration - 0.3), b["start"] + min(0.45, max(0.12, b.get("duration", 1.0) * 0.45)))
                    sample_times.append((f"{idx:02d}_{b.get('id', 'beat')}", round(t_mid, 2)))
            except Exception:
                sample_times = []

        if not sample_times:
            sample_times = [(f"frame_{i:02d}", round((i + 0.5) * duration / 7.0, 2)) for i in range(7)]

        extracted = []
        imgs = []
        for label, t in sample_times:
            out_img = os.path.join(self.review_dir, f"{label}.jpg")
            subprocess.run(
                ["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", video_path, "-vframes", "1", "-q:v", "2", out_img],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if os.path.exists(out_img):
                extracted.append({"label": label, "timestamp": t, "path": out_img})
                imgs.append((label, t, Image.open(out_img).convert("RGB")))

        if imgs:
            cols = min(4, len(imgs))
            rows = math.ceil(len(imgs) / cols)
            tw, th = 360, 640
            sheet = Image.new("RGB", (cols * tw, rows * th), (10, 12, 16))
            draw = ImageDraw.Draw(sheet)
            for idx, (label, qt, im) in enumerate(imgs):
                r, c = divmod(idx, cols)
                sheet.paste(im.resize((tw, th), Image.Resampling.LANCZOS), (c * tw, r * th))
                draw.rectangle([c * tw + 8, r * th + 8, c * tw + 260, r * th + 36], fill=(10, 12, 16))
                draw.text((c * tw + 14, r * th + 14), f"{label} ({qt:.1f}s)", fill=(0, 255, 170))
            sheet.save(os.path.join(self.review_dir, "contact_sheet.jpg"), quality=92)

        return extracted

    def review_production(
        self,
        video_path: str = "out/daily-reel.mp4",
        quality_audit_path: str = "assets/quality_audit.json",
        research_path: str = "assets/research_dossier.json",
        script_path: str = "assets/viral_script.json",
    ) -> dict:
        print("=" * 65)
        print("👑 [AGENT 7: BOSS AGENT] Conducting Executive Review & Sheet Build...")
        print("=" * 65)

        qa_summary = {}
        if os.path.exists(quality_audit_path):
            with open(quality_audit_path) as f:
                qa_summary = json.load(f)

        quality_passed = qa_summary.get("status") == "PASS"
        quality_score = qa_summary.get("total_score", 0)

        try:
            probe_data = json.loads(
                subprocess.check_output(
                    ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,duration", "-of", "json", video_path],
                    text=True,
                )
            )
            st = probe_data.get("streams", [{}])[0]
            width, height, duration = int(st.get("width", 1080)), int(st.get("height", 1920)), float(st.get("duration", 24.0))
        except Exception:
            width, height, duration = 1080, 1920, 24.0

        keyframes = self.extract_review_keyframes(video_path, duration)
        research_info = json.load(open(research_path)) if os.path.exists(research_path) else {}
        script_info = json.load(open(script_path)) if os.path.exists(script_path) else {}

        approved = quality_passed and quality_score >= 90 and len(keyframes) >= 5
        verdict = {
            "boss_decision": "APPROVED" if approved else "REJECTED_NEEDS_REVISION",
            "quality_score": quality_score,
            "quality_audit": qa_summary,
            "video_path": video_path,
            "contact_sheet": os.path.join(self.review_dir, "contact_sheet.jpg"),
            "dimensions": f"{width}x{height}",
            "duration_seconds": round(duration, 2),
            "archetype": script_info.get("archetype", "inside_tech"),
            "lead_topic": research_info.get("lead_topic", "AI Engineering"),
            "youtube_title": script_info.get("youtube_title", ""),
            "hook": script_info.get("hook", ""),
            "cta_keyword": script_info.get("cta_keyword", "STACK"),
            "keyframes": keyframes,
            "timestamp": time.time(),
        }
        with open("assets/boss_verdict.json", "w") as f:
            json.dump(verdict, f, indent=2)

        print(f"Decision: {verdict['boss_decision']} ({quality_score}/100)")
        print(f"Video:    {video_path} ({width}x{height}, {duration:.1f}s) [{verdict['archetype']}]")
        print(f"Title:    {verdict['youtube_title']}")
        print(f"Sheet:    {verdict['contact_sheet']}")
        return verdict


if __name__ == "__main__":
    BossAgent().review_production()
