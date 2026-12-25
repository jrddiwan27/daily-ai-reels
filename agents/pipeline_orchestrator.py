"""
Pipeline Orchestrator (v7.0):
Executes the 7-Agent 3D WebGL Production Pipeline in chronological order:
1. Research Agent  -> Fresh GitHub/HN engineering signal + working nested dedup
2. Script Agent    -> 20-26s visual archetype script + anti-cliché hooks + clean YT/IG copy
3. Voiceover Agent -> Kokoro ONNX studio synthesis + faster-whisper punch bursts
4. Visual Agent    -> Responsive Three.js 3D WebGL config + FLUX backdrop + Foley cues
5. Editor Agent    -> Parallel Playwright WebGL render + -14 LUFS sfx_dsp master
6. Quality Agent   -> Strict 5-gate audit (novelty, anti-cliché, -14 LUFS, WebGL motion, sync)
7. Boss Agent      -> Keyframe extraction & contact sheet verification
"""
import argparse
import os
import sys
import time

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from agents.research_agent import run_research_agent
from agents.script_agent import run_script_agent
from agents.voiceover_agent import run_voiceover_agent
from agents.visual_agent import run_visual_agent
from agents.editor_agent import run_editor_agent
from agents.quality_agent import QualityAgent
from agents.boss_agent import BossAgent

SLOT_CONFIGS = {
    1: {"theme": "Human psychology, mind-traps, and relatable AI dilemmas", "cta": "MINDSET", "name": "Comic Story & Mind Traps"},
    2: {"theme": "Explain like I am 5 psychology and modern AI life analogies", "cta": "EXPLAIN", "name": "3D Skit Analogy"},
    3: {"theme": "Cognitive biases, attention traps, and effort paradoxes", "cta": "FOCUS", "name": "Paper Sketch Paradox"},
    4: {"theme": "Human habits, focus illusions, and AI confidence traps", "cta": "TRUTH", "name": "Story & Mindset"},
    5: {"theme": "Psychology vs speed in the modern AI era", "cta": "SHIFT", "name": "Night Paradox Reflection"},
}


def run_production_pipeline(
    slot_id: int = 1,
    theme_focus: str = None,
    cta_keyword: str = None,
    max_retries: int = 2,
    override_dossier: dict = None,
) -> dict:
    start_total = time.time()
    slot_cfg = SLOT_CONFIGS.get(slot_id, SLOT_CONFIGS[1])
    theme = theme_focus or slot_cfg["theme"]
    cta = cta_keyword or slot_cfg["cta"]
    slot_name = slot_cfg["name"]

    print("#" * 80)
    print(f"🚀 LAUNCHING 3D WEBGL PRODUCTION PIPELINE — SLOT {slot_id} ({slot_name})")
    print("#" * 80)

    final_video = f"out/slot_{slot_id}_daily_reel.mp4"
    raw_video = f"out/slot_{slot_id}_raw_video.mp4"

    verdict = {}
    for attempt in range(1, max_retries + 1):
        print(f"\n--- [PRODUCTION ATTEMPT {attempt}/{max_retries}] ---")
        if override_dossier:
            dossier = override_dossier
            os.makedirs("assets", exist_ok=True)
            with open("assets/research_dossier.json", "w") as df:
                import json
                json.dump(dossier, df, indent=2)
        else:
            dossier = run_research_agent(slot_id=slot_id, theme_focus=theme)
        script_data = run_script_agent(research_dossier=dossier, cta_keyword=cta)
        vo_res = run_voiceover_agent(script_data=script_data)
        duration = vo_res.get("duration", 24.0)

        run_visual_agent(script_data=script_data, research_dossier=dossier, duration=duration)
        run_editor_agent(
            raw_video_path=raw_video,
            voice_path=vo_res.get("audio_path", "assets/voice.wav"),
            output_final_path=final_video,
            duration=duration,
            slot_id=slot_id,
        )

        qa_summary = QualityAgent().run_full_audit(video_path=final_video, raw_video_path=raw_video)
        if qa_summary["status"] != "PASS" and attempt < max_retries:
            print(f"[↺] Quality score {qa_summary['total_score']}/100 — retrying...")
            continue

        verdict = BossAgent().review_production(video_path=final_video)
        break

    elapsed = time.time() - start_total
    print(f"\n🏆 PIPELINE COMPLETE IN {elapsed:.1f}s -> {final_video} ({verdict.get('quality_score', 0)}/100)")
    return verdict


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", type=int, default=1)
    args = ap.parse_args()
    run_production_pipeline(slot_id=args.slot)
