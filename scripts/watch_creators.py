"""
Creator Watch Automation (v1.0):
Polls 5 fast-growing AI niche creators (Nate Herk, Cole Medin, IndyDevDan, Matthew Berman, Varun Mayya)
via public YouTube RSS feeds, fetches the transcript of any newly uploaded video, upgrades the core
engineering insight into a much tighter Fireship-grade 3D WebGL breakdown, renders & audits it (100/100),
and dispatches across IG Reels, YouTube Shorts, and X via Buffer.
"""
import argparse
import datetime
import os
import shutil
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from agents.research_agent import build_dossier_from_creator_video
from pipeline.creator_radar import (
    find_next_new_creator_video,
    load_watch_state,
    mark_video_processed,
)
from scripts.schedule_all_today import produce_and_dispatch_slot


def run_creator_watch(
    dry_run: bool = False,
    creator_filter: str = None,
    lookback_days: int = 2,
    ignore_processed: bool = False,
    ignore_cap: bool = False,
) -> dict | None:
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    now_ist = now_utc + datetime.timedelta(hours=5, minutes=30)
    today_ist = now_ist.strftime("%Y-%m-%d")

    max_daily = int(os.getenv("MAX_CREATOR_REELS_PER_DAY", "1"))
    state = load_watch_state()
    today_done = int((state.get("daily_runs") or {}).get(today_ist, 0))
    if not dry_run and not ignore_cap and today_done >= max_daily:
        print(f"[*] Daily Creator Watch cap reached ({today_done}/{max_daily} for {today_ist}). Skipping render.")
        return None

    cand = find_next_new_creator_video(
        lookback_days=lookback_days,
        creator_filter=creator_filter,
        require_transcript=True,
        ignore_processed=ignore_processed,
    )
    if not cand:
        print("[✓] Creator Watch complete: no new creator upload ready to rebuild.")
        return None

    print(
        f"\n🔥 [NEW CREATOR VIDEO DETECTED] {cand['creator_name']} ({cand['creator_handle']})\n"
        f"   Title:      {cand['title']}\n"
        f"   URL:        {cand['url']}\n"
        f"   Transcript: {cand['transcript_words']} words extracted"
    )

    dossier = build_dossier_from_creator_video(cand, slot_id=1, theme_focus="AI creator upgrade")

    plan_item = {
        "slot_id": 1,
        "name": f"Creator Upgrade ({cand['creator_name']})",
        "theme": dossier.get("lead_topic", cand["title"]),
        "cta": "STACK",
        "due_at_utc": None,  # Publish immediately on trend break
        "time_ist": "Creator Watch Trigger (Immediate)",
        "today_date": today_ist,
    }

    res = produce_and_dispatch_slot(plan_item, dry_run=dry_run, override_dossier=dossier)

    if dry_run:
        opt_mp4 = res.get("video_path")
        if opt_mp4 and os.path.exists(opt_mp4):
            shutil.copy2(opt_mp4, "out/creator_upgrade_preview.mp4")
        if os.path.exists("out/boss_review/contact_sheet.jpg"):
            shutil.copy2("out/boss_review/contact_sheet.jpg", "out/creator_upgrade_sheet.jpg")
        print("[DRY RUN] Saved creator upgrade preview -> out/creator_upgrade_preview.mp4")
    else:
        mark_video_processed(cand["video_id"], cand)
        print(f"[✓] Marked {cand['video_id']} processed in history/creator_watch_state.json")

    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Monitor 5 AI creators & rebuild new uploads as 3D Reels")
    ap.add_argument("--dry-run", action="store_true", help="Scan, extract transcript, build 3D video & QC without Buffer dispatch")
    ap.add_argument("--creator", type=str, default=None, help="Filter to a single creator name or @handle")
    ap.add_argument("--lookback-days", type=int, default=int(os.getenv("CREATOR_LOOKBACK_DAYS", "2")))
    ap.add_argument("--ignore-processed", action="store_true", help="Ignore creator_watch_state.json (useful for preview tests)")
    ap.add_argument("--ignore-cap", action="store_true", help="Bypass MAX_CREATOR_REELS_PER_DAY cap")
    args = ap.parse_args()

    run_creator_watch(
        dry_run=args.dry_run,
        creator_filter=args.creator or (os.getenv("CREATOR_FILTER") or None),
        lookback_days=args.lookback_days,
        ignore_processed=args.ignore_processed,
        ignore_cap=args.ignore_cap,
    )
