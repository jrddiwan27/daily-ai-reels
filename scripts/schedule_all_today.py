"""
Multi-Slot Production & Scheduling Coordinator (v7.0):
Defaults to 1 high-craft 3D episode per day (7:00 PM IST / 13:30 UTC) to protect
channel reputation and maximize retention, while still supporting DAILY_SLOTS_MODE=2 or 5.
"""
import datetime
import json
import os
import subprocess
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from agents.pipeline_orchestrator import run_production_pipeline, SLOT_CONFIGS
from pipeline.buffer_dispatcher import dispatch_to_all_platforms


def get_daily_schedule_plan():
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    ist_offset = datetime.timedelta(hours=5, minutes=30)
    now_ist = now_utc + ist_offset
    today_ist_str = now_ist.strftime("%Y-%m-%d")

    mode = os.environ.get("DAILY_SLOTS_MODE", "1")
    if mode == "1":
        slots_def = [
            {
                "slot_id": 1,
                "name": "Daily Mind-Trap Story & Skit",
                "theme": "Human psychology, mind-traps, and relatable AI dilemmas",
                "cta": "MINDSET",
                "hour_ist": 19,
                "minute_ist": 0,
                "time_ist": "7:00 PM IST",
            }
        ]
    elif mode == "2":
        slots_def = [
            {
                "slot_id": 1,
                "name": "Morning Story & Mind Trap",
                "theme": "Human psychology, mind-traps, and relatable AI dilemmas",
                "cta": "MINDSET",
                "hour_ist": 9,
                "minute_ist": 0,
                "time_ist": "9:00 AM IST",
            },
            {
                "slot_id": 2,
                "name": "Evening 3D Skit / Paradox",
                "theme": "Relatable human vs AI habits and everyday psychology",
                "cta": "EXPLAIN",
                "hour_ist": 19,
                "minute_ist": 0,
                "time_ist": "7:00 PM IST",
            },
        ]
    else:
        slots_def = [
            {"slot_id": k, "name": v["name"], "theme": v["theme"], "cta": v["cta"], "hour_ist": 6 + k * 3, "minute_ist": 0, "time_ist": f"{6+k*3}:00 IST"}
            for k, v in SLOT_CONFIGS.items()
        ]

    plan = []
    immediate = os.environ.get("IMMEDIATE_POST") == "1" or "--immediate" in sys.argv
    for s in slots_def:
        target_ist = datetime.datetime(
            now_ist.year, now_ist.month, now_ist.day,
            s["hour_ist"], s["minute_ist"], 0,
            tzinfo=datetime.timezone(ist_offset),
        )
        target_utc = target_ist.astimezone(datetime.timezone.utc)
        if immediate or now_utc >= (target_utc - datetime.timedelta(minutes=10)):
            due_at_utc = None
            status_desc = f"{s['time_ist']} (Immediate)"
        else:
            due_at_utc = target_utc.strftime("%Y-%m-%dT%H:%M:%S.000Z")
            status_desc = f"{s['time_ist']} (Scheduled {target_utc.strftime('%H:%M')} UTC)"
        plan.append({**s, "due_at_utc": due_at_utc, "time_ist": status_desc, "today_date": today_ist_str})
    return plan


def is_slot_already_published_today(slot_id, today_date_str):
    hist_path = "history/published_history.json"
    if not os.path.exists(hist_path):
        return False
    try:
        with open(hist_path) as f:
            hist = json.load(f)
        for h in hist:
            if h.get("slot_id") == slot_id and (today_date_str in str(h.get("date_ist", "")) or today_date_str in str(h.get("timestamp_utc", ""))):
                if h.get("buffer_post_id") or h.get("channel_results"):
                    return True
    except Exception:
        pass
    return False


def produce_and_dispatch_slot(plan_item, dry_run: bool = False, override_dossier: dict = None):
    slot_id = plan_item["slot_id"]
    print("=" * 80)
    print(f"🎬 PROCESSING SLOT {slot_id}: {plan_item['name']} ({plan_item['time_ist']}) | dry_run={dry_run}")
    print("=" * 80)

    verdict = run_production_pipeline(
        slot_id=slot_id,
        theme_focus=plan_item["theme"],
        cta_keyword=plan_item["cta"],
        override_dossier=override_dossier,
    )
    raw_video = verdict["video_path"]
    opt_video = raw_video.replace(".mp4", "_opt.mp4")

    subprocess.run(
        [
            "ffmpeg", "-y", "-i", raw_video,
            "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", opt_video,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )
    video_to_dispatch = opt_video if os.path.exists(opt_video) else raw_video

    with open("assets/research_dossier.json") as f:
        dossier = json.load(f)
    items = dossier.get("items", [])
    with open("assets/viral_script.json") as f:
        script = json.load(f)

    meta = {
        "slot_id": slot_id,
        "slot_name": f"{plan_item['name']} (Slot {slot_id})",
        "cta_keyword": script.get("cta_keyword", plan_item["cta"]),
        "topic_name": script.get("topic_name", dossier.get("lead_topic", "AI Engineering")),
        "post_title": script.get("youtube_title", script.get("hook", "How AI Works Inside")),
        "hashtags": script.get("hashtags", ["#aiengineering", "#devtools", "#machinelearning"]),
    }

    if dry_run:
        print(f"[DRY RUN] Verified video ready -> {video_to_dispatch}")
        print(f"[DRY RUN] YouTube Title -> {meta['post_title']}")
        return {"dry_run": True, "video_path": video_to_dispatch, "meta": meta, "verdict": verdict}

    results = dispatch_to_all_platforms(video_to_dispatch, meta, items, due_at_utc=plan_item["due_at_utc"], script_data=script)

    try:
        from pipeline.blog_engine import generate_blog_article
        generate_blog_article(slot_id, meta, items, script, video_url=results.get("public_video_url", ""))
    except Exception as be:
        print(f"[!] Blog engine warning: {be}")

    hist_entry = {
        "slot_id": slot_id,
        "slot_name": meta["slot_name"],
        "archetype": script.get("archetype"),
        "lead_topic": meta["topic_name"],
        "youtube_title": meta["post_title"],
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "date_ist": f"{plan_item['today_date']} {plan_item['time_ist']}",
        "buffer_post_id": results.get("instagram", "scheduled"),
        "channel_results": results,
        "video_path": video_to_dispatch,
        "items": items,
        "mode": dossier.get("mode", "github_hn"),
        "source_creator": dossier.get("source_creator"),
    }
    os.makedirs("history", exist_ok=True)
    hist = []
    if os.path.exists("history/published_history.json"):
        try:
            hist = json.load(open("history/published_history.json"))
        except Exception:
            hist = []
    hist.append(hist_entry)
    with open("history/published_history.json", "w") as f:
        json.dump(hist, f, indent=2)
    return hist_entry


if __name__ == "__main__":
    dry_run = "--dry-run" in sys.argv
    force = "--force" in sys.argv or os.environ.get("FORCE_RESCHEDULE") == "1" or dry_run
    target_slot = None
    for arg in sys.argv:
        if arg.startswith("--slot="):
            try:
                target_slot = int(arg.split("=")[1])
            except ValueError:
                pass

    plan = get_daily_schedule_plan()
    for item in plan:
        if target_slot is not None and item["slot_id"] != target_slot:
            continue
        if not force and is_slot_already_published_today(item["slot_id"], item["today_date"]):
            print(f"[*] Slot {item['slot_id']} already dispatched today ({item['today_date']}). Skipping.")
            continue
        produce_and_dispatch_slot(item, dry_run=dry_run)
