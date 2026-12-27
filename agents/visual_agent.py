"""
VISUAL AGENT (v7.0 — Responsive Three.js 3D WebGL Scene Orchestrator):
Maps the curated engineering concept and Kokoro/Whisper timeline into one of three
3D WebGL templates ('inside_tech', 'eli5_dialogue', 'warroom_arch'), optionally generating
a fresh topic-matched 3D backdrop via Cloudflare FLUX.1-schnell, and writes scene_config.json + sfx_cues.json.
"""
import json
import os
from pipeline.llm_client import generate_backdrop_image


TEMPLATE_MAP = {
    "comic_story": "assets/3d/templates/comic_story.html",
    "sketch_paradox": "assets/3d/templates/sketch_paradox.html",
    "editorial_showcase": "assets/3d/templates/editorial_showcase.html",
    "inside_tech": "assets/3d/templates/inside_tech.html",
    "eli5_dialogue": "assets/3d/templates/eli5_dialogue.html",
    "warroom_arch": "assets/3d/templates/warroom_arch.html",
}


def run_visual_agent(
    dossier_path: str = "assets/research_dossier.json",
    script_path: str = "assets/viral_script.json",
    timings_path: str = "assets/section_timings.json",
    timeline_path: str = "assets/timeline.json",
    duration: float = 24.0,
    output_html: str = "index.html",
    script_data: dict = None,
    research_dossier: dict = None,
) -> str:
    print("=" * 65)
    print("🎨 [AGENT 4: VISUAL AGENT] Configuring 3D WebGL Scene & Foley Cues...")
    print("=" * 65)

    if research_dossier is None and os.path.exists(dossier_path):
        with open(dossier_path) as f:
            research_dossier = json.load(f)
    research_dossier = research_dossier or {}

    if script_data is None and os.path.exists(script_path):
        with open(script_path) as f:
            script_data = json.load(f)
    script_data = script_data or {}

    tl = {}
    if os.path.exists(timeline_path):
        with open(timeline_path) as f:
            tl = json.load(f)

    archetype = script_data.get("archetype") or research_dossier.get("archetype") or "inside_tech"
    if archetype not in TEMPLATE_MAP:
        archetype = "inside_tech"

    hero = (research_dossier.get("items") or [{}])[0]
    default_bd = "../backdrops/city_window.png" if archetype == "eli5_dialogue" else "../backdrops/neural_backdrop.png"

    # Optional fresh custom FLUX backdrop / comic story panels per episode
    backdrop_rel = default_bd
    if archetype == "comic_story":
        story_meta = dict((script_data.get("scene_meta") or {}).get("story") or {})
        existing_traps = [
            f"../../story_scenes/{fn}"
            for fn in sorted(os.listdir("assets/story_scenes"))
            if fn.endswith((".jpg", ".png")) and fn.startswith("trap_")
        ] if os.path.isdir("assets/story_scenes") else []
        prompts = story_meta.get("panel_prompts") or []
        gen_panels = []
        # Generate bespoke FLUX panels dynamically when Cloudflare Workers AI credentials exist
        if os.getenv("CLOUDFLARE_ACCOUNT_ID") and os.getenv("CLOUDFLARE_API_TOKEN") and prompts:
            for pi, pp in enumerate(prompts[:6]):
                out_fs = os.path.join("assets", "story_scenes", f"live_{pi:02d}.png")
                full_p = f"editorial graphic novel comic illustration, thick clean dark ink outlines, warm amber and moody teal lighting, no text, no watermark: {pp}"
                if generate_backdrop_image(full_p, out_fs):
                    gen_panels.append(f"../../story_scenes/live_{pi:02d}.png")
        if len(gen_panels) >= 3:
            story_meta["panels"] = gen_panels
        elif existing_traps:
            # Map cohesive high-res scenes across dynamic framing sequence
            if len(existing_traps) == 3:
                story_meta["panels"] = [
                    existing_traps[0], existing_traps[1], existing_traps[2],
                    existing_traps[2], existing_traps[0], existing_traps[2],
                ]
                story_meta["cam_overrides"] = [
                    {"s0": 1.00, "s1": 1.12, "x0": 0, "x1": -14, "y0": 10, "y1": -8, "ox": "55%", "oy": "45%", "filter": "none"},
                    {"s0": 1.06, "s1": 1.18, "x0": -16, "x1": 14, "y0": -10, "y1": 10, "ox": "45%", "oy": "50%", "filter": "none"},
                    {"s0": 1.00, "s1": 1.12, "x0": 10, "x1": -10, "y0": 0, "y1": -10, "ox": "50%", "oy": "42%", "filter": "none"},
                    {"s0": 1.48, "s1": 1.66, "x0": 14, "x1": 24, "y0": -28, "y1": -42, "ox": "42%", "oy": "68%", "filter": "contrast(1.08) saturate(0.82)"},
                    {"s0": 1.38, "s1": 1.24, "x0": 24, "x1": 8, "y0": -18, "y1": 6, "ox": "62%", "oy": "42%", "filter": "brightness(1.06) sepia(0.14)"},
                    {"s0": 1.18, "s1": 1.02, "x0": -12, "x1": 0, "y0": -14, "y1": 0, "ox": "72%", "oy": "38%", "filter": "saturate(1.12) brightness(1.04)"},
                ]
            else:
                story_meta["panels"] = existing_traps[:6]
        if script_data.get("scene_meta") is not None:
            script_data["scene_meta"]["story"] = story_meta
    elif archetype not in ("editorial_showcase", "sketch_paradox", "eli5_dialogue", "comic_story") and os.getenv("DISABLE_FLUX_BACKDROP") != "1":
        if archetype == "eli5_dialogue":
            bd_prompt = (
                "futuristic dark twilight city skyline viewed from a minimalist window, "
                "soft warm amber and teal bokeh lights, atmospheric night depth, vertical 9:16 stylized 3D backdrop, "
                "zero interior furniture, no people, no text"
            )
        elif archetype == "warroom_arch":
            bd_prompt = (
                "dark obsidian sci-fi data vault wall with glowing sky-blue and crimson holographic circuit lines, "
                "abstract macro microchip architecture texture, dark moody lighting, vertical 9:16, "
                "zero furniture, no chairs, no people, no text"
            )
        else:
            bd_prompt = (
                "dark obsidian macro 3D fiber optic circuit filaments with emerald and cyan laser light trails in deep void, "
                "abstract computational depth texture, vertical 9:16, zero furniture, no rooms, no people, no text"
            )
        live_bd_fs = os.path.join("assets", "3d", "backdrops", "live_backdrop.png")
        if generate_backdrop_image(bd_prompt, live_bd_fs):
            backdrop_rel = "../backdrops/live_backdrop.png"

    render_w = int(os.getenv("RENDER_WIDTH", tl.get("width", 1080)))
    render_h = int(os.getenv("RENDER_HEIGHT", tl.get("height", 1920)))
    enable_bloom = os.getenv("DISABLE_BLOOM", "0") != "1"

    scene_meta = dict(script_data.get("scene_meta") or {})
    scene_cfg = {
        **scene_meta,
        "archetype": archetype,
        "template_path": TEMPLATE_MAP[archetype],
        "width": render_w,
        "height": render_h,
        "enable_bloom": enable_bloom,
        "backdrop_url": backdrop_rel,
        "cta_keyword": script_data.get("cta_keyword", "STACK"),
    }

    with open("assets/scene_config.json", "w") as f:
        json.dump(scene_cfg, f, indent=2)

    # Generate synchronized SFX cue list aligned with timeline cues & bursts
    cues = tl.get("cues") or {}
    beats = tl.get("beats") or []
    soft_story = archetype in ("comic_story", "sketch_paradox", "eli5_dialogue")
    sfx_cues = [{"time": 0.02, "type": "tick" if soft_story else "boom"}]
    for key, ct in cues.items():
        if ct > 0.2:
            if archetype == "eli5_dialogue":
                sfx_cues.append({"time": round(ct, 3), "type": "tick"})
            else:
                sfx_cues.append({"time": round(max(0.0, ct - 0.14), 3), "type": "whoosh"})
                if not soft_story and key in ("b2", "b4"):
                    sfx_cues.append({"time": round(ct, 3), "type": "crack" if archetype == "inside_tech" else "glitch"})
                elif key in ("b5", "cta"):
                    sfx_cues.append({"time": round(ct, 3), "type": "sparkle" if key == "b5" else "notify"})
                elif not soft_story:
                    sfx_cues.append({"time": round(ct, 3), "type": "pop"})

    for i, b in enumerate(beats[1:], 1):
        if i % 2 == 1 and len(sfx_cues) < 16:
            sfx_cues.append({"time": round(b["start"], 3), "type": "tick"})

    with open("assets/sfx_cues.json", "w") as f:
        json.dump(sfx_cues, f, indent=2)

    with open("hyperframes.json", "w") as f:
        json.dump(
            {
                "name": "daily-automation-engine",
                "version": "7.0.0",
                "fps": tl.get("fps", 30),
                "width": render_w,
                "height": render_h,
                "duration": round(tl.get("total_duration", duration), 2),
                "archetype": archetype,
            },
            f,
            indent=2,
        )

    print(f"[✓] 3D Scene Configured: {TEMPLATE_MAP[archetype]} ({render_w}x{render_h}, bloom={enable_bloom})")
    print(f"[✓] Backdrop: {backdrop_rel} | SFX triggers: {len(sfx_cues)}")
    return TEMPLATE_MAP[archetype]


if __name__ == "__main__":
    run_visual_agent()
