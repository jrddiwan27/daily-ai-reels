"""
Master Runner (v7.0):
Clean CLI entrypoint delegating directly to the 7-Agent 3D WebGL Pipeline + Buffer Dispatcher.
"""
import argparse
from scripts.schedule_all_today import get_daily_schedule_plan, produce_and_dispatch_slot


def run_pipeline(slot_id: int = 1, dry_run: bool = False):
    plan = get_daily_schedule_plan()
    item = next((p for p in plan if p["slot_id"] == slot_id), plan[0])
    return produce_and_dispatch_slot(item, dry_run=dry_run)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Jayant Digital Studio 3D AI Reel Engine")
    parser.add_argument("--slot", type=int, default=1)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    run_pipeline(slot_id=args.slot, dry_run=args.dry_run)
