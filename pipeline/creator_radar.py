"""
CREATOR RADAR (v2.0 — 5-Creator RSS Watch + Real YouTube Transcript Extractor):
Monitors 5 fast-growing AI coding/agent creators via zero-quota YouTube RSS feeds,
detects newly uploaded videos not yet processed in history/creator_watch_state.json,
extracts real transcripts (youtube-transcript-api primary + InnerTube ANDROID fallback),
and feeds rich transcript context downstream so Jayant Digital Studio produces a tighter,
higher-retention 3D WebGL breakdown.
"""
import datetime
import email.utils
import json
import os
import re
import xml.etree.ElementTree as ET
import requests

try:
    from youtube_transcript_api import YouTubeTranscriptApi
except ImportError:
    YouTubeTranscriptApi = None


CREATORS_CONFIG_PATH = "config/monitored_creators.json"
STATE_FILE = "history/creator_watch_state.json"

DEFAULT_CREATORS = [
    {
        "name": "Nate Herk",
        "handle": "@nateherk",
        "channel_id": "UC2ojq-nuP8ceeHqiroeKhBA",
        "subscribers": "1.16M",
        "niche": "AI Automation, n8n & Autonomous Agents",
        "preferred_archetype": "eli5_dialogue",
    },
    {
        "name": "Cole Medin",
        "handle": "@ColeMedin",
        "channel_id": "UCMwVTLZIRRUyyVrkjDpn4pA",
        "subscribers": "234K",
        "niche": "AI Coding Agents, MCP & Claude Code",
        "preferred_archetype": "sketch_paradox",
    },
    {
        "name": "IndyDevDan",
        "handle": "@indydevdan",
        "channel_id": "UC_x36zCEGilGpB1m-V4gmjg",
        "subscribers": "156K",
        "niche": "Agentic Engineering & Multi-Agent Architecture",
        "preferred_archetype": "eli5_dialogue",
    },
    {
        "name": "Matthew Berman",
        "handle": "@matthew_berman",
        "channel_id": "UCawZsQWqfGSbCI5yjkdVkTA",
        "subscribers": "648K",
        "niche": "AI Tools, Open-Weight Models & Fast Breakdowns",
        "preferred_archetype": "sketch_paradox",
    },
    {
        "name": "Varun Mayya",
        "handle": "@VarunMayya",
        "channel_id": "UCsQoiOrh7jzKmE8NBofhTnQ",
        "subscribers": "1.19M",
        "niche": "Practical AI Workflows & Viral Tech Explainers",
        "preferred_archetype": "eli5_dialogue",
    },
]

_HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def load_monitored_creators() -> list[dict]:
    if os.path.exists(CREATORS_CONFIG_PATH):
        try:
            with open(CREATORS_CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("creators"), list) and data["creators"]:
                return data["creators"]
        except Exception as e:
            print(f"[!] Creator config load warning: {e}")
    return list(DEFAULT_CREATORS)


def load_watch_state() -> dict:
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                st = json.load(f)
            if isinstance(st, dict):
                st.setdefault("processed_videos", {})
                st.setdefault("daily_runs", {})
                return st
        except Exception as e:
            print(f"[!] Watch state read warning: {e}")
    return {"processed_videos": {}, "daily_runs": {}, "last_checked_utc": None}


def save_watch_state(state: dict):
    os.makedirs(os.path.dirname(STATE_FILE) or ".", exist_ok=True)
    state["last_checked_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


def mark_video_processed(video_id: str, meta: dict):
    if not video_id:
        return
    state = load_watch_state()
    state["processed_videos"][video_id] = {
        "creator": meta.get("creator_name", ""),
        "title": meta.get("title", ""),
        "url": meta.get("url", ""),
        "processed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    ist_today = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=5, minutes=30)).strftime("%Y-%m-%d")
    state["daily_runs"][ist_today] = int(state["daily_runs"].get(ist_today, 0)) + 1
    save_watch_state(state)


def _parse_pub_dt(raw: str) -> datetime.datetime:
    if not raw:
        return datetime.datetime.now(datetime.timezone.utc)
    try:
        return datetime.datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except Exception:
        try:
            return email.utils.parsedate_to_datetime(raw)
        except Exception:
            return datetime.datetime.now(datetime.timezone.utc)


def _condense_transcript(text: str, max_chars: int = 7500) -> str:
    clean = re.sub(r"\s+", " ", (text or "")).strip()
    clean = re.sub(r"\[(?:music|applause|laughter)\]", "", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\s+", " ", clean).strip()
    if len(clean) <= max_chars:
        return clean
    head = clean[:3200]
    mid_start = max(3200, len(clean) // 2 - 1250)
    mid = clean[mid_start : mid_start + 2400]
    tail = clean[-1600:]
    return f"{head} ... [MID VIDEO] ... {mid} ... [CLOSING] ... {tail}"


def _parse_innertube_caption_payload(payload: str) -> str:
    txt = (payload or "").strip()
    if not txt:
        return ""
    if txt.startswith("{"):
        try:
            data = json.loads(txt)
            parts = []
            for ev in data.get("events", []):
                for seg in ev.get("segs", []):
                    s = seg.get("utf8", "").replace("\n", " ").strip()
                    if s:
                        parts.append(s)
            return re.sub(r"\s+", " ", " ".join(parts)).strip()
        except Exception:
            return ""
    if txt.startswith("<"):
        try:
            rt = ET.fromstring(txt)
            nodes = rt.findall(".//text") or rt.findall(".//p") or []
            parts = [re.sub(r"\s+", " ", "".join(n.itertext())).strip() for n in nodes]
            return re.sub(r"\s+", " ", " ".join(p for p in parts if p)).strip()
        except Exception:
            return ""
    return ""


def fetch_youtube_transcript(video_id: str, session: requests.Session = None, api_key: str = "") -> str:
    """Extracts spoken transcript via youtube-transcript-api or pure-HTTP InnerTube ANDROID API."""
    if not video_id:
        return ""

    # Tier 1: youtube-transcript-api (when installed)
    if YouTubeTranscriptApi is not None:
        try:
            snippets = YouTubeTranscriptApi().fetch(video_id, languages=["en", "en-US", "en-GB", "en-IN"])
            raw = " ".join(getattr(s, "text", str(s)).replace("\n", " ").strip() for s in snippets)
            if len(raw.split()) >= 15:
                return _condense_transcript(raw)
        except Exception:
            pass

    # Tier 2: Pure-requests InnerTube ANDROID player endpoint (verified offline-dep-free)
    sess = session or requests.Session()
    sess.headers.update(_HTTP_HEADERS)
    try:
        key = api_key
        if not key:
            watch_html = sess.get(f"https://www.youtube.com/watch?v={video_id}", timeout=12).text
            km = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', watch_html)
            key = km.group(1) if km else ""
        if not key:
            return ""

        pr = sess.post(
            f"https://www.youtube.com/youtubei/v1/player?key={key}",
            json={
                "videoId": video_id,
                "context": {"client": {"clientName": "ANDROID", "clientVersion": "20.10.38"}},
            },
            timeout=12,
        )
        if pr.status_code != 200:
            return ""
        pdata = pr.json()
        tracks = ((pdata.get("captions") or {}).get("playerCaptionsTracklistRenderer") or {}).get("captionTracks") or []
        if not tracks:
            return ""
        en_tracks = [t for t in tracks if str(t.get("languageCode", "")).startswith("en")]
        chosen = en_tracks[0] if en_tracks else tracks[0]
        base_url = chosen.get("baseUrl")
        if not base_url:
            return ""
        cap_txt = _parse_innertube_caption_payload(sess.get(base_url, timeout=12).text)
        if len(cap_txt.split()) < 15:
            # Retry JSON3 format explicitly if XML returned empty
            sep = "&" if "?" in base_url else "?"
            cap_txt = _parse_innertube_caption_payload(sess.get(f"{base_url}{sep}fmt=json3", timeout=12).text)
        if len(cap_txt.split()) >= 15:
            return _condense_transcript(cap_txt)
    except Exception as e:
        print(f"[!] Transcript fetch warning ({video_id}): {e}")
    return ""


def scan_monitored_creators(
    lookback_days: int = 7,
    creator_filter: str = None,
    ignore_processed: bool = False,
) -> list[dict]:
    """Polls public YouTube RSS feeds of the 5 creators and returns fresh unseen uploads newest-first."""
    creators = load_monitored_creators()
    if creator_filter:
        cf = creator_filter.strip().lower().lstrip("@")
        creators = [c for c in creators if cf in c["name"].lower() or cf in c["handle"].lower().lstrip("@")]

    state = load_watch_state()
    processed = state.get("processed_videos", {})
    cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=lookback_days)
    ns = {
        "atom": "http://www.w3.org/2005/Atom",
        "yt": "http://www.youtube.com/xml/schemas/2015",
        "media": "http://search.yahoo.com/mrss/",
    }

    sess = requests.Session()
    sess.headers.update(_HTTP_HEADERS)
    candidates = []

    for c in creators:
        cid = c.get("channel_id")
        if not cid:
            continue
        feed_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
        try:
            r = sess.get(feed_url, timeout=12)
            if r.status_code != 200:
                print(f"[!] RSS HTTP {r.status_code} for {c['name']}")
                continue
            root = ET.fromstring(r.text)
            for entry in root.findall("atom:entry", ns)[:5]:
                vid = entry.findtext("yt:videoId", default="", namespaces=ns).strip()
                title = entry.findtext("atom:title", default="", namespaces=ns).strip()
                pub_raw = entry.findtext("atom:published", default="", namespaces=ns).strip()
                link_el = entry.find("atom:link", ns)
                url = link_el.attrib.get("href", f"https://www.youtube.com/watch?v={vid}") if link_el is not None else f"https://www.youtube.com/watch?v={vid}"
                desc = entry.findtext(".//media:description", default="", namespaces=ns).strip()
                stats_el = entry.find(".//media:statistics", ns)
                views = int(stats_el.attrib.get("views", 0)) if stats_el is not None else 0
                pub_dt = _parse_pub_dt(pub_raw)

                if not vid or (not ignore_processed and vid in processed):
                    continue
                if pub_dt < cutoff:
                    continue

                candidates.append({
                    "video_id": vid,
                    "title": title,
                    "url": url,
                    "is_short": "/shorts/" in url,
                    "published_utc": pub_dt.isoformat(),
                    "published_ts": pub_dt.timestamp(),
                    "views": views,
                    "description": desc[:800],
                    "creator_name": c["name"],
                    "creator_handle": c["handle"],
                    "channel_id": cid,
                    "creator_niche": c.get("niche", "AI Engineering"),
                    "preferred_archetype": c.get("preferred_archetype", "inside_tech"),
                })
        except Exception as e:
            print(f"[!] Creator RSS scan error ({c['name']}): {e}")

    # Sort newest first across all 5 monitored creators
    candidates.sort(key=lambda x: x["published_ts"], reverse=True)
    return candidates


def find_next_new_creator_video(
    lookback_days: int = 7,
    creator_filter: str = None,
    require_transcript: bool = True,
    ignore_processed: bool = False,
) -> dict | None:
    """
    Finds the freshest unseen upload from any monitored creator and attaches its extracted transcript.
    """
    print("=" * 65)
    print("📡 [CREATOR WATCH] Polling 5 Fast-Growing AI Creators for New Uploads...")
    print("=" * 65)

    candidates = scan_monitored_creators(
        lookback_days=lookback_days,
        creator_filter=creator_filter,
        ignore_processed=ignore_processed,
    )
    if not candidates:
        print("[*] No new creator uploads detected within lookback window.")
        return None

    sess = requests.Session()
    sess.headers.update(_HTTP_HEADERS)
    api_key = ""
    try:
        wh = sess.get(f"https://www.youtube.com/watch?v={candidates[0]['video_id']}", timeout=12).text
        km = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', wh)
        api_key = km.group(1) if km else ""
    except Exception:
        pass

    for cand in candidates[:10]:
        transcript = fetch_youtube_transcript(cand["video_id"], session=sess, api_key=api_key)
        words = len(transcript.split()) if transcript else 0
        print(
            f"   -> {cand['creator_name']} ({cand['creator_handle']}) | "
            f"{cand['published_utc'][:10]} | {words}w transcript | {cand['title'][:52]}"
        )
        if transcript or not require_transcript:
            cand["transcript"] = transcript
            cand["transcript_words"] = words
            return cand

    print("[*] Found recent uploads, but none have ready English captions yet (will retry next cycle).")
    return None


def fetch_creator_trending_transcripts(limit_creators: int = 5) -> list:
    """Backwards-compatible helper returning latest transcripts across monitored creators."""
    cands = scan_monitored_creators(lookback_days=14, ignore_processed=True)
    seen_c = set()
    out = []
    sess = requests.Session()
    sess.headers.update(_HTTP_HEADERS)
    for c in cands:
        if c["creator_name"] in seen_c:
            continue
        tr = fetch_youtube_transcript(c["video_id"], session=sess)
        if tr:
            seen_c.add(c["creator_name"])
            out.append({
                "creator": c["creator_name"],
                "video_title": c["title"],
                "video_id": c["video_id"],
                "transcript_sample": tr[:1200],
            })
        if len(out) >= limit_creators:
            break
    os.makedirs("assets", exist_ok=True)
    with open("assets/creator_trends.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    return out


if __name__ == "__main__":
    pick = find_next_new_creator_video(ignore_processed=True)
    if pick:
        print(f"\n[✓] Top Upload: {pick['creator_name']} - {pick['title']} ({pick['transcript_words']} words)")
        print("Excerpt:", pick["transcript"][:350])
