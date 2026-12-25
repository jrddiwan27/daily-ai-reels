import os
import json
import re
import time
import requests
import subprocess

BUFFER_ACCESS_TOKEN = os.environ.get("BUFFER_ACCESS_TOKEN") or "gCUwoZC7cOjHobBSz5a9S3a4nrBh1PF8mydBp6_Rku2"
DEFAULT_CHANNEL_ID = os.environ.get("BUFFER_CHANNEL_ID") or "6ac7f82a6a5c39ccb6564f06"
GITHUB_REPO = os.environ.get("GITHUB_REPOSITORY") or "jrddiwan27/daily-ai-reels"

CHANNELS = {
    "instagram": os.environ.get("BUFFER_CHANNEL_IG") or "6ac7f82a6a5c39ccb6564f06",  # @jayant.digitalstudio
    "youtube": os.environ.get("BUFFER_CHANNEL_YT") or "6ac970866a5c39ccb66919ad",    # Jayant Digital Studio
    "twitter": os.environ.get("BUFFER_CHANNEL_TW") or "6ac971a26a5c39ccb6691f97",    # @jayantdiwanAI
}


def get_github_token():
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        return token
    try:
        res = subprocess.check_output(
            "printf 'protocol=https\\nhost=github.com\\n' | git credential fill",
            shell=True,
            text=True,
        )
        for line in res.splitlines():
            if line.startswith("password="):
                return line.split("=", 1)[1].strip()
    except Exception:
        pass
    return None


GITHUB_TOKEN = get_github_token()


def upload_video_to_github_release(file_path: str) -> str:
    tag_name = f"reel-{int(time.time())}"
    release_title = f"Daily Reel - {tag_name}"

    upload_target = file_path
    if os.path.exists(file_path) and os.path.getsize(file_path) > 18 * 1024 * 1024:
        opt_path = file_path.replace(".mp4", "_cdn_opt.mp4")
        print(f"[*] Compressing video for CDN delivery ({os.path.getsize(file_path)/1024/1024:.1f} MB)...")
        comp_cmd = f"ffmpeg -y -i '{file_path}' -c:v libx264 -preset fast -crf 22 -pix_fmt yuv420p -c:a copy '{opt_path}'"
        try:
            subprocess.check_call(comp_cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if os.path.exists(opt_path):
                upload_target = opt_path
        except Exception as e:
            print(f"[!] Compression warning: {e}")

    headers = {
        "Authorization": f"token {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json",
    }
    res = requests.post(
        f"https://api.github.com/repos/{GITHUB_REPO}/releases",
        headers=headers,
        json={"tag_name": tag_name, "name": release_title, "draft": False, "prerelease": False},
        timeout=30,
    )
    if res.status_code not in (200, 201):
        raise RuntimeError(f"Failed to create GitHub release: {res.status_code} - {res.text}")

    upload_url = res.json()["upload_url"].split("{")[0]
    file_name = os.path.basename(file_path)
    out = subprocess.check_output(
        [
            "curl", "-sS", "-X", "POST",
            "-H", f"Authorization: token {GITHUB_TOKEN}",
            "-H", "Content-Type: video/mp4",
            "--data-binary", f"@{upload_target}",
            f"{upload_url}?name={file_name}",
        ],
        text=True,
    )
    download_url = json.loads(out).get("browser_download_url")
    if not download_url:
        raise RuntimeError(f"Failed GitHub asset upload: {out}")
    print(f"[✓] Video hosted on GitHub CDN: {download_url}")
    return download_url


def _to_graphql_literal(val):
    if isinstance(val, dict):
        items = []
        for k, v in val.items():
            if k in ["mode", "schedulingType", "type", "privacy"]:
                items.append(f"{k}: {v}")
            else:
                items.append(f"{k}: {_to_graphql_literal(v)}")
        return "{ " + ", ".join(items) + " }"
    elif isinstance(val, list):
        return "[ " + ", ".join(_to_graphql_literal(x) for x in val) + " ]"
    elif isinstance(val, bool):
        return "true" if val else "false"
    elif isinstance(val, (int, float)):
        return str(val)
    elif isinstance(val, str):
        return json.dumps(val)
    return "null"


def dispatch_post_payload(channel_id: str, text: str, public_video_url: str, metadata: dict = None, due_at_utc: str = None) -> str:
    url = "https://api.buffer.com"
    headers = {
        "Authorization": f"Bearer {BUFFER_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    input_payload = {
        "channelId": channel_id,
        "text": text,
        "schedulingType": "automatic",
        "mode": "customScheduled" if due_at_utc else "shareNow",
        "needsApproval": False,
        "assets": [{"video": {"url": public_video_url}}],
    }
    if due_at_utc:
        input_payload["dueAt"] = due_at_utc
    if metadata:
        input_payload["metadata"] = metadata

    mutation = (
        "mutation { createPost(input: " + _to_graphql_literal(input_payload) + ") { "
        "__typename ... on PostActionSuccess { post { id status channelId } } "
        "... on MutationError { message } ... on InvalidInputError { message } } }"
    )
    data = None
    try:
        res = requests.post(url, headers=headers, json={"query": mutation}, timeout=12)
        if res.status_code == 200:
            data = res.json()
    except Exception:
        pass
    if data is None:
        return None
    if "errors" in data:
        print(f"[!] Buffer GQL error ({channel_id}): {data['errors']}")
        return None
    act = data.get("data", {}).get("createPost", {})
    if act.get("__typename") == "PostActionSuccess":
        return act.get("post", {}).get("id") or "scheduled"
    print(f"[!] Buffer error ({channel_id}): {act.get('message')}")
    return None


def build_platform_copy(meta: dict, items: list, script_data: dict = None) -> dict:
    """Builds authentic, non-spammy, topic-specific copy across IG, YouTube Shorts, and X."""
    sd = script_data or {}
    hero = items[0] if items else {}
    topic_name = sd.get("topic_name") or hero.get("name") or meta.get("topic_name") or "AI Engineering"
    hook = sd.get("hook") or meta.get("post_title") or f"How {topic_name} works under the hood."
    raw_sum = sd.get("instagram_summary") or hero.get("description") or ""
    raw_sum = re.sub(r"https?://\S+", "", str(raw_sum))
    for _pm in ("join my newsletter", "my links", "discord", "spotify"):
        _pi = raw_sum.lower().find(_pm)
        if _pi != -1:
            raw_sum = raw_sum[:_pi]
    summary = re.sub(r"\s+", " ", raw_sum).strip(" -|👇🏼🔗👉🏻•:")
    cta_kw = sd.get("cta_keyword") or meta.get("cta_keyword") or "STACK"
    tags = sd.get("hashtags") or meta.get("hashtags") or ["#aiengineering", "#devtools", "#machinelearning", "#jayantdigitalstudio"]
    clean_tags = " ".join(t if t.startswith("#") else f"#{t}" for t in tags[:4])

    # YouTube Shorts title: concise curiosity + noun (<68 chars), NEVER clipped mid-word or "Stop wasting..."
    raw_yt = re.sub(r"\s+", " ", (sd.get("youtube_title") or f"How {topic_name} Works Inside").strip())
    if len(raw_yt) > 58:
        raw_yt = raw_yt[:58].rsplit(" ", 1)[0].rstrip(",;:-")
    yt_title = f"{raw_yt} #Shorts"

    src_url = hero.get("url") or "https://jrddiwan27.github.io/daily-ai-reels/"
    yt_desc = (
        f"{hook}\n\n"
        f"{summary}\n\n"
        f"Topic: {topic_name}\n"
        f"Reference: {src_url}\n\n"
        f"{clean_tags} #Shorts"
    )

    arch = sd.get("archetype", "")
    ig_cta = (
        "Save this before tomorrow, and follow @jayant.digitalstudio for the next story."
        if arch in ("comic_story", "sketch_paradox")
        else f"Comment {cta_kw} for the reference link, and follow @jayant.digitalstudio for Part 2."
    )
    ig_caption = (
        f"{hook}\n\n"
        f"{summary}\n\n"
        f"{ig_cta}\n\n"
        f"{clean_tags}"
    )

    tw_tags = tags[:4]
    tw_clean_tags = " ".join(t if t.startswith("#") else f"#{t}" for t in tw_tags)
    tw_footer = f"\n\n{src_url}\n{tw_clean_tags}"
    while len(tw_tags) > 1 and (len(hook) + len(tw_footer) + 32 > 278):
        tw_tags = tw_tags[:-1]
        tw_clean_tags = " ".join(t if t.startswith("#") else f"#{t}" for t in tw_tags)
        tw_footer = f"\n\n{src_url}\n{tw_clean_tags}"
    avail_for_body = 278 - len(tw_footer) - len(hook) - 2
    if avail_for_body >= 25 and summary:
        if len(summary) > avail_for_body:
            cand = summary[:avail_for_body]
            last_end = max(cand.rfind(". "), cand.rfind("! "), cand.rfind("? "))
            if last_end >= 38:
                short_sum = cand[: last_end + 1].strip()
            else:
                short_sum = cand.rsplit(" ", 1)[0].rstrip(",;:-")
                short_sum = re.sub(r"(?:\s+\b(?:so|and|or|but|the|a|an|to|for|of|in|with|on)\b)+\s*$", "", short_sum, flags=re.IGNORECASE).rstrip(",;:-")
                if short_sum and short_sum[-1] not in ".!?":
                    short_sum += "."
        else:
            short_sum = summary
        tw_text = f"{hook}\n\n{short_sum}{tw_footer}"
    else:
        tw_head = hook if len(hook) + len(tw_footer) <= 278 else hook[:max(40, 278 - len(tw_footer))].rsplit(" ", 1)[0].rstrip(",;:-")
        tw_text = f"{tw_head}{tw_footer}"

    return {
        "yt_title": yt_title,
        "yt_description": yt_desc,
        "ig_caption": ig_caption,
        "tw_text": tw_text,
    }


def dispatch_to_all_platforms(video_target: str, meta: dict, items: list, due_at_utc: str = None, script_data: dict = None) -> dict:
    if os.path.exists(video_target):
        public_video_url = upload_video_to_github_release(video_target)
    else:
        public_video_url = video_target

    copy = build_platform_copy(meta, items, script_data=script_data)
    results = {}

    ig_id = dispatch_post_payload(
        CHANNELS["instagram"],
        copy["ig_caption"],
        public_video_url,
        {"instagram": {"type": "reel", "shouldShareToFeed": True}},
        due_at_utc=due_at_utc,
    )
    results["instagram"] = ig_id
    print(f"[✓ INSTAGRAM] Scheduled Reel: {ig_id}")

    yt_id = dispatch_post_payload(
        CHANNELS["youtube"],
        copy["yt_description"],
        public_video_url,
        {"youtube": {"title": copy["yt_title"], "privacy": "public", "categoryId": "28", "madeForKids": False}},
        due_at_utc=due_at_utc,
    )
    results["youtube"] = yt_id
    print(f"[✓ YOUTUBE] Scheduled Short '{copy['yt_title']}': {yt_id}")

    tw_id = dispatch_post_payload(
        CHANNELS["twitter"],
        copy["tw_text"],
        public_video_url,
        due_at_utc=due_at_utc,
    )
    results["twitter"] = tw_id
    results["public_video_url"] = public_video_url
    print(f"[✓ X/TWITTER] Scheduled Post: {tw_id}")
    return results
