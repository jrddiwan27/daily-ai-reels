import datetime
import json
import os
import re
import requests
from dotenv import load_dotenv
from pipeline.llm_client import call_json_llm

load_dotenv()

HISTORY_FILE = "history/published_history.json"

FORBIDDEN_OUTDATED_TOPICS = {
    "ollama", "qwen 2.5", "qwen-2.5", "qwen2.5", "llama-3.3", "llama-3", "llama 3.1",
    "firecrawl", "humanizer", "gpt-4o", "chatgpt 4o", "claude 3.5 sonnet", "autogpt",
    "best open-source and self-hosted ai", "tools this week", "daily ai & tech digest",
    "best orca alternatives", "what shipped in", "no-code ai agent builders"
}

VISUAL_ARCHETYPES = ["eli5_dialogue", "sketch_paradox"]

MIND_TRAP_BACKLOG = [
    {
        "name": "Why AI Makes You Weak",
        "title": "If a robot lifts your weights at the gym, do you get stronger?",
        "description": "Outsourcing struggle feels efficient on paper, yet friction is the exact resistance that builds judgment and skill.",
        "url": "https://jrddiwan27.github.io/daily-ai-reels/",
        "archetype": "eli5_dialogue",
    },
    {
        "name": "The Attention Residue Trap",
        "title": "Why checking one message for three seconds steals twenty-three minutes",
        "description": "Switching tasks leaves part of your brain stuck on the screen you just closed, quietly sabotaging deep focus.",
        "url": "https://jrddiwan27.github.io/daily-ai-reels/",
        "archetype": "sketch_paradox",
    },
    {
        "name": "Why Smart Prompts Fail",
        "title": "Explain like I am 5: why polite vague requests confuse clever systems",
        "description": "Ordering 'something good' at a busy restaurant leaves the chef guessing; clear taste and constraints beat magic words.",
        "url": "https://jrddiwan27.github.io/daily-ai-reels/",
        "archetype": "eli5_dialogue",
    },
    {
        "name": "Too Many Options Paradox",
        "title": "Why fifty open tabs leave you more paralyzed than a hard deadline",
        "description": "Unlimited choices keep your brain hedging instead of committing, trading slow real progress for endless preparation.",
        "url": "https://jrddiwan27.github.io/daily-ai-reels/",
        "archetype": "sketch_paradox",
    },
    {
        "name": "The Clarity Illusion",
        "title": "Why reading twenty summaries feels like mastery until a blank page appears",
        "description": "Fluent answers trigger familiarity bias, tricking your brain into confusing recognition with real understanding.",
        "url": "https://jrddiwan27.github.io/daily-ai-reels/",
        "archetype": "eli5_dialogue",
    },
    {
        "name": "The Easy-Button Paradox",
        "title": "Why removing every obstacle makes every small hurdle feel overwhelming",
        "description": "Every shortcut saves effort today while silently eroding confidence when the easy button disappears.",
        "url": "https://jrddiwan27.github.io/daily-ai-reels/",
        "archetype": "sketch_paradox",
    },
]

CURATED_CONCEPT_BACKLOG = [
    {
        "name": "MCP Server Architecture",
        "title": "How Model Context Protocol connects AI directly to local tools",
        "description": "Instead of copy-pasting context into chat, MCP exposes typed tools, local databases, and live resources over standardized JSON-RPC.",
        "url": "https://modelcontextprotocol.io",
        "archetype": "inside_tech",
    },
    {
        "name": "KV Cache Quantization",
        "title": "Why 4-bit KV Cache makes long-context local LLMs 4x faster",
        "description": "Compressing attention key-value tensors slashes VRAM bottleneck so 128K context fits cleanly inside laptop memory without speed collapse.",
        "url": "https://arxiv.org",
        "archetype": "eli5_dialogue",
    },
    {
        "name": "Multi-Agent Verification Loops",
        "title": "Separating Planner, Builder, and Critic agents stops hallucinations",
        "description": "A single monolithic prompt compounds small drift across 5 steps; isolated planner and adversarial verifier nodes catch broken assumptions early.",
        "url": "https://github.com/topics/multi-agent",
        "archetype": "warroom_arch",
    },
    {
        "name": "Speculative Decoding",
        "title": "How tiny draft models make huge LLMs 3x faster with zero quality loss",
        "description": "A lightweight 0.5B draft model guesses 5 upcoming tokens in parallel while the giant model verifies them all in a single forward pass.",
        "url": "https://arxiv.org/abs/2211.17192",
        "archetype": "inside_tech",
    },
    {
        "name": "Vector Search vs GraphRAG",
        "title": "Why flat chunk similarity fails multi-hop questions vs GraphRAG",
        "description": "Flat vector search misses indirect entity relationships across documents; knowledge-graph traversal links entities across files cleanly.",
        "url": "https://github.com/microsoft/graphrag",
        "archetype": "eli5_dialogue",
    },
    {
        "name": "Sandboxed Agent Execution",
        "title": "Running AI-written bash and Python inside ephemeral microVMs",
        "description": "Letting coding agents run unisolated commands risks your host filesystem; Firecracker microVMs reset clean filesystem state in 120 milliseconds.",
        "url": "https://github.com/topics/sandbox",
        "archetype": "warroom_arch",
    },
]


def load_published_history() -> tuple[set[str], int]:
    """Extracts ALL previously covered topic names/titles (fixed nested items parsing)."""
    seen = set()
    count = 0
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r") as f:
                data = json.load(f)
            if isinstance(data, list):
                count = len(data)
                for entry in data:
                    if not isinstance(entry, dict):
                        continue
                    for top_field in ("name", "lead_topic", "title", "concept_slug"):
                        val = str(entry.get(top_field, "")).strip().lower()
                        if len(val) > 2:
                            seen.add(val)
                    for sub in entry.get("items", []):
                        if isinstance(sub, dict):
                            for sub_field in ("name", "title", "url"):
                                v = str(sub.get(sub_field, "")).strip().lower()
                                if len(v) > 3:
                                    seen.add(v)
        except Exception as e:
            print(f"[!] History read warning: {e}")
    return seen, count


def _is_blacklisted_or_dup(text: str, published: set[str]) -> bool:
    tl = re.sub(r"\s+", " ", (text or "").lower()).strip()
    if len(tl) < 4:
        return True
    if any(bad in tl for bad in FORBIDDEN_OUTDATED_TOPICS):
        return True
    # Reject tweet citations / listicles
    if " on x:" in tl or tl.startswith(("10 ", "11 ", "top ", "best ", "introducing qbot")):
        return True
    for pub in published:
        if len(pub) >= 6 and (pub in tl or tl in pub):
            return True
    return False


def fetch_github_trending_repos(published: set[str]) -> list[dict]:
    """Pulls freshly active real GitHub AI repos (never SEO roundup blogs)."""
    since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=14)).strftime("%Y-%m-%d")
    url = (
        f"https://api.github.com/search/repositories"
        f"?q=(ai+agent+OR+mcp+OR+llm+OR+inference)+pushed:>{since}+stars:>250"
        f"&sort=updated&order=desc&per_page=15"
    )
    items = []
    try:
        headers = {"Accept": "application/vnd.github.v3+json", "User-Agent": "JDS-Research-Agent"}
        gh_tok = os.getenv("GITHUB_TOKEN")
        if gh_tok:
            headers["Authorization"] = f"token {gh_tok}"
        r = requests.get(url, headers=headers, timeout=10)
        if r.status_code == 200:
            for repo in r.json().get("items", []):
                full_name = repo.get("full_name", "")
                name = repo.get("name", "")
                desc = (repo.get("description") or "").strip()
                if not desc or len(desc) < 25:
                    continue
                if _is_blacklisted_or_dup(name, published) or _is_blacklisted_or_dup(full_name, published):
                    continue
                items.append({
                    "name": name,
                    "full_name": full_name,
                    "title": f"{name}: {desc[:90]}",
                    "description": desc[:260],
                    "url": repo.get("html_url", ""),
                    "stars": repo.get("stargazers_count", 0),
                    "source": "GitHub API",
                })
    except Exception as e:
        print(f"[!] GitHub repo search warning: {e}")
    return items[:6]


def fetch_hn_ai_stories(published: set[str]) -> list[dict]:
    """Pulls high-signal developer discussions from Hacker News Algolia."""
    url = "https://hn.algolia.com/api/v1/search?query=AI+OR+LLM+OR+agent&tags=story&numericFilters=points>100&hitsPerPage=15"
    items = []
    try:
        r = requests.get(url, timeout=10)
        if r.status_code == 200:
            for hit in r.json().get("hits", []):
                title = (hit.get("title") or "").strip()
                story_url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}"
                if not title or _is_blacklisted_or_dup(title, published):
                    continue
                items.append({
                    "name": title[:48],
                    "title": title,
                    "description": f"Hacker News engineering discussion ({hit.get('points', 100)} points): {title}",
                    "url": story_url,
                    "stars": hit.get("points", 100),
                    "source": "Hacker News",
                })
    except Exception as e:
        print(f"[!] HN search warning: {e}")
    return items[:6]


def _word_clip(text: str, max_len: int) -> str:
    s = re.sub(r"[#*`\n]+", " ", str(text or "")).strip()
    s = re.sub(r"\s+", " ", s)
    if len(s) <= max_len:
        return s
    clipped = s[:max_len].rsplit(" ", 1)[0].rstrip(",;:-.")
    return clipped if len(clipped) >= 8 else s[:max_len]


def _clean_creator_desc(desc: str, transcript: str, fallback_title: str) -> str:
    raw = re.sub(r"https?://\S+", "", str(desc or ""))
    # Drop creator promo/link blocks commonly appended to YouTube descriptions
    for marker in ("join my newsletter", "my links", "discord", "spotify", "instagram:", "forward future", "follow me"):
        idx = raw.lower().find(marker)
        if idx != -1:
            raw = raw[:idx]
    raw = re.sub(r"[#@][A-Za-z0-9_.-]+", "", raw)
    raw = re.sub(r"\s+", " ", raw).strip(" -|👇🏼🔗👉🏻•:")
    if len(raw) >= 45:
        return _word_clip(raw, 280)
    # Fallback cleanly to opening/mid engineering content from real transcript
    tr = re.sub(r"\[[^\]]+\]", " ", str(transcript or ""))
    tr = re.sub(r"\s+", " ", tr).strip()
    if len(tr) >= 50:
        return _word_clip(tr, 260)
    return _word_clip(fallback_title, 200)


def build_dossier_from_creator_video(
    candidate: dict,
    slot_id: int = 1,
    theme_focus: str = "AI creator upgrade",
) -> dict:
    """
    Upgrades a newly detected creator video + its extracted transcript into a sharper,
    tighter, higher-retention 3D engineering dossier.
    """
    creator = candidate.get("creator_name", "AI Creator")
    handle = candidate.get("creator_handle", "")
    orig_title = candidate.get("title", "")
    transcript = candidate.get("transcript", "")
    desc = candidate.get("description", "")
    src_url = candidate.get("url", "")

    published, hist_count = load_published_history()
    forced_archetype = os.getenv("FORCE_ARCHETYPE") or VISUAL_ARCHETYPES[(hist_count + max(0, slot_id - 1)) % len(VISUAL_ARCHETYPES)]

    sys_p = (
        "You are an elite short-form creator strategist turning a complex AI video transcript into a "
        "broadly relatable 25-30 second story about human psychology, everyday analogies, or mind-traps.\n"
        "Strip away coding jargon, hype, and sponsorship fluff.\n"
        "NEVER invent fake statistics not explicitly stated in TRANSCRIPT.\n"
        "Return ONLY valid JSON with keys:\n"
        "  'name': clean 2-5 word relatable paradox or analogy title (e.g. 'Why AI Makes You Weak' or 'The Easy-Button Paradox'),\n"
        "  'title': relatable curiosity hook under 12 words,\n"
        "  'description': sharp 2-sentence insight explaining the human or mental mechanism cleanly,\n"
        "  'recommended_archetype': choose STRICTLY one of: 'eli5_dialogue' (funny 2-character desk skit with everyday analogy) or 'sketch_paradox' (hand-drawn paper stickman paradox),\n"
        "  'upgraded_brief': {\n"
        "     'hook_angle': 'stronger curiosity hook correcting or sharpening the thesis',\n"
        "     'problem_contrast': 'everyday relatable bottleneck contrasted cleanly',\n"
        "     'core_mechanism': 'clear mental model or analogy from the transcript',\n"
        "     'concrete_outcome': 'clear practical takeaway'\n"
        "  }\n"
    )
    usr_p = (
        f"SOURCE CREATOR: {creator} ({handle})\n"
        f"ORIGINAL TITLE: {orig_title}\n"
        f"DESCRIPTION: {_clean_creator_desc(desc, transcript, orig_title)[:400]}\n"
        f"TRANSCRIPT:\n{transcript[:7200]}\n\n"
        f"Convert this into a broadly relatable eli5_dialogue or sketch_paradox dossier as valid JSON."
    )
    up = call_json_llm(sys_p, usr_p, temperature=0.45) or {}

    if not os.getenv("FORCE_ARCHETYPE"):
        rec = str(up.get("recommended_archetype", "")).strip()
        if rec in VISUAL_ARCHETYPES:
            forced_archetype = rec
        elif candidate.get("preferred_archetype") in VISUAL_ARCHETYPES:
            forced_archetype = candidate["preferred_archetype"]

    topic_name = _word_clip(up.get("name") or orig_title, 48) or "AI Engineering Upgrade"
    topic_angle = _word_clip(up.get("title") or orig_title, 85)
    topic_desc = _word_clip(up.get("description") or _clean_creator_desc(desc, transcript, orig_title), 280)

    hero = {
        "name": topic_name,
        "title": topic_angle,
        "description": topic_desc,
        "url": src_url,
        "concept_slug": re.sub(r"[^a-z0-9]+", "-", topic_name.lower()).strip("-"),
        "source": f"Creator Watch: {creator}",
        "archetype": forced_archetype,
    }

    dossier = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "slot_id": slot_id,
        "mode": "creator_upgrade",
        "theme_focus": theme_focus,
        "archetype": forced_archetype,
        "lead_topic": hero["name"],
        "source_creator": {
            "name": creator,
            "handle": handle,
            "video_id": candidate.get("video_id", ""),
            "original_title": orig_title,
            "url": src_url,
            "published_utc": candidate.get("published_utc", ""),
            "transcript_words": candidate.get("transcript_words", 0),
        },
        "source_transcript": transcript[:4500],
        "upgraded_brief": up.get("upgraded_brief") or {},
        "items": [hero],
    }

    os.makedirs("assets", exist_ok=True)
    with open("assets/research_dossier.json", "w") as f:
        json.dump(dossier, f, indent=2)

    print(f"[✓] Creator Upgrade Dossier [{forced_archetype}]: {hero['name']} (from {creator}: {orig_title[:45]})")
    return dossier


def run_research_agent(slot_id: int = 1, theme_focus: str = "Human psychology, mind-traps, and relatable AI dilemmas") -> dict:
    """
    RESEARCH AGENT (v3.1 — Dual Flagship Rotation: 3D Skit + Parchment Paradox):
    Alternates strictly between our winning formats ('eli5_dialogue' and 'sketch_paradox'),
    selecting universally relatable human psychology & AI dilemma topics with zero obscure jargon.
    """
    print("=" * 65)
    print("🔍 [AGENT 1: RESEARCH AGENT] Curating High-Shareability Mind-Trap Story...")
    print("=" * 65)

    if os.getenv("PREFER_CREATOR_UPDATES") == "1":
        try:
            from pipeline.creator_radar import find_next_new_creator_video
            cand = find_next_new_creator_video(lookback_days=2, require_transcript=True)
            if cand and cand.get("transcript"):
                return build_dossier_from_creator_video(cand, slot_id=slot_id, theme_focus=theme_focus)
        except Exception as ce:
            print(f"[!] Creator preference check skipped ({ce}); continuing with story curation.")

    published, hist_count = load_published_history()
    extra_skip = [x.strip().lower() for x in os.getenv("SKIP_TOPICS", "").split(",") if len(x.strip()) > 2]
    published.update(extra_skip)
    print(f"[*] Loaded {len(published)} deduplicated historical keys ({hist_count} past runs).")

    forced_archetype = os.getenv("FORCE_ARCHETYPE") or VISUAL_ARCHETYPES[(hist_count + max(0, slot_id - 1)) % len(VISUAL_ARCHETYPES)]

    novel_stories = [c for c in MIND_TRAP_BACKLOG if not _is_blacklisted_or_dup(c["name"], published)]
    matching = [c for c in novel_stories if c.get("archetype") == forced_archetype] or novel_stories or MIND_TRAP_BACKLOG

    hero_concept = None
    if os.getenv("USE_BACKLOG_EXACT") != "1":
        sys_p = (
            "You create viral high-shareability psychology, mind-trap, and human-vs-AI dilemma Short concepts "
            "(inspired by @canwebuildthis and The Trade-Off Paradox).\n"
            "NO coding jargon, NO obscure GitHub repos, NO DevOps buzzwords.\n"
            "Pick ONE universal emotional insight about how modern screens, easy answers, choices, attention, or habits affect everyday life.\n"
            "Return JSON with keys:\n"
            "  'name': 2-5 word punchy paradox title (e.g. 'The Easy-Button Trap' or 'Why AI Makes You Weak'),\n"
            "  'title': relatable curiosity hook under 12 words,\n"
            "  'description': clean 2-sentence emotional truth with zero URLs or markdown,\n"
            "  'concept_slug': lowercase-hyphen-id,\n"
            "  'story_seed': concise human dilemma premise"
        )
        usr_p = (
            f"Target format: {forced_archetype}\n"
            f"Theme: {theme_focus}\n"
            f"Avoid repeating these recent topics: {list(published)[-12:]}\n"
            f"Generate 1 deeply relatable broad-appeal topic as JSON."
        )
        synthesized = call_json_llm(sys_p, usr_p, temperature=0.72)
        if synthesized and synthesized.get("name") and not _is_blacklisted_or_dup(synthesized["name"], published):
            hero_concept = {
                "name": re.sub(r"[#*`]", "", str(synthesized["name"]))[:44].strip(),
                "title": re.sub(r"[#*`]", "", str(synthesized.get("title", synthesized["name"])))[:95].strip(),
                "description": re.sub(r"[#*`]", "", str(synthesized.get("description", "")))[:280].strip(),
                "url": "https://jrddiwan27.github.io/daily-ai-reels/",
                "concept_slug": synthesized.get("concept_slug", "mind-trap"),
                "story_seed": synthesized.get("story_seed", ""),
                "source": "LLM Mind-Trap Curator",
                "archetype": forced_archetype,
            }

    if not hero_concept:
        chosen = matching[0]
        hero_concept = {
            **chosen,
            "concept_slug": re.sub(r"[^a-z0-9]+", "-", chosen["name"].lower()).strip("-"),
            "source": "Curated Mind-Trap Backlog",
            "archetype": forced_archetype,
        }

    items = [hero_concept]

    dossier = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "slot_id": slot_id,
        "theme_focus": theme_focus,
        "archetype": forced_archetype,
        "lead_topic": hero_concept["name"],
        "items": items,
    }

    os.makedirs("assets", exist_ok=True)
    with open("assets/research_dossier.json", "w") as f:
        json.dump(dossier, f, indent=2)

    print(f"[✓] Research Agent Locked Story [{forced_archetype}]: {hero_concept['name']}")
    print(f"    Angle: {hero_concept['title']}")
    return dossier


if __name__ == "__main__":
    run_research_agent(1)
