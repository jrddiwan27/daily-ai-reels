"""
Shared Multi-Provider LLM & Image Generation Client for Jayant Digital Studio.
Failover chain: OpenRouter (free/configured) -> Cloudflare Llama 3.3 70B -> Google Gemini.
Also provides Cloudflare Workers AI FLUX.1-schnell backdrop image synthesis.
"""
import base64
import json
import os
import re
import requests
from dotenv import load_dotenv

load_dotenv()


def _extract_json_block(raw: str):
    if not raw:
        return None
    raw = re.sub(r"<think>[\s\S]*?</think>", "", raw, flags=re.IGNORECASE).strip()
    # Strip markdown code fences if present
    raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
    raw = re.sub(r"\s*```$", "", raw).strip()
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass
    dec = json.JSONDecoder()
    for i, ch in enumerate(raw):
        if ch == "{":
            try:
                parsed, _ = dec.raw_decode(raw[i:])
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                continue
    return None


def call_json_llm(system_prompt: str, user_prompt: str, temperature: float = 0.65) -> dict | None:
    """Calls configured LLM providers with resilient failover and returns parsed JSON dict."""
    # 1. Google Gemini API first for sharp creative tech scripts (fast 10s fail-fast into Cloudflare)
    gem_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not gem_key and os.path.exists(".gemini_key"):
        with open(".gemini_key") as kf:
            gem_key = kf.read().strip()
    if gem_key:
        for gm in ("gemini-flash-lite-latest", "gemini-flash-latest"):
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{gm}:generateContent?key={gem_key}",
                    headers={"Content-Type": "application/json"},
                    json={
                        "contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}],
                        "generationConfig": {"responseMimeType": "application/json", "temperature": temperature},
                    },
                    timeout=10,
                )
                if r.status_code == 200:
                    txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                    parsed = _extract_json_block(txt)
                    if isinstance(parsed, dict):
                        print(f"[✓ LLM] Gemini {gm} returned valid JSON")
                        return parsed
                else:
                    print(f"[!] Gemini {gm} HTTP {r.status_code}: {r.text[:120]}")
            except Exception as e:
                print(f"[!] Gemini LLM warning ({gm}): {e}")

    # 2. Cloudflare Workers AI Llama 3.3 70B failover (verified reliable HTTP 200)
    cf_id = (os.getenv("CLOUDFLARE_ACCOUNT_ID") or "").strip()
    cf_tok = (os.getenv("CLOUDFLARE_API_TOKEN") or "").strip()
    if cf_id and cf_tok:
        for cf_model in ("@cf/meta/llama-3.3-70b-instruct-fp8-fast", "@cf/meta/llama-3.1-8b-instruct"):
            try:
                r = requests.post(
                    f"https://api.cloudflare.com/client/v4/accounts/{cf_id}/ai/run/{cf_model}",
                    headers={"Authorization": f"Bearer {cf_tok}"},
                    json={
                        "messages": [
                            {"role": "system", "content": system_prompt + "\nReturn ONLY valid JSON."},
                            {"role": "user", "content": user_prompt},
                        ],
                        "temperature": temperature,
                        "max_tokens": 1200,
                    },
                    timeout=25,
                )
                if r.status_code == 200:
                    res = r.json().get("result") or {}
                    txt = (
                        ((res.get("choices") or [{}])[0].get("message") or {}).get("content")
                        or res.get("response")
                        or ""
                    )
                    parsed = _extract_json_block(txt)
                    if isinstance(parsed, dict):
                        print(f"[✓ LLM] Cloudflare {cf_model} returned valid JSON")
                        return parsed
            except Exception as e:
                print(f"[!] Cloudflare LLM warning ({cf_model}): {e}")

    # 3. OpenRouter API (prioritize fast non-bloated free models before auto-router)
    or_key = (os.getenv("OPENROUTER_API_KEY") or "").strip()
    if or_key:
        or_candidates = [
            ("nvidia/nemotron-3.5-super-vl:free", True, {"enabled": False}),
            ("google/gemma-4-31b-it:free", True, {"max_tokens": 200, "exclude": True}),
            ("z-ai/glm-5.3:free", True, {"max_tokens": 200, "exclude": True}),
            ("nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free", False, {"max_tokens": 200, "exclude": True}),
            ("openrouter/free", True, {"max_tokens": 200, "exclude": True}),
        ]
        for or_model, use_rf, or_reas in or_candidates:
            try:
                payload = {
                    "model": or_model,
                    "messages": [
                        {"role": "system", "content": system_prompt + "\nOutput ONLY raw valid JSON starting with { and ending with }. No prose."},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": temperature,
                    "max_tokens": 3600,
                    "reasoning": or_reas,
                }
                if use_rf:
                    payload["response_format"] = {"type": "json_object"}
                r = requests.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers={"Authorization": f"Bearer {or_key}", "Content-Type": "application/json"},
                    json=payload,
                    timeout=25,
                )
                if r.status_code == 200:
                    j = r.json()
                    msg = ((j.get("choices") or [{}])[0]).get("message") or {}
                    txt = msg.get("content") or msg.get("reasoning") or ""
                    parsed = _extract_json_block(txt)
                    if isinstance(parsed, dict):
                        print(f"[✓ LLM] OpenRouter ({j.get('model', 'free')}) returned valid JSON")
                        return parsed
                    print(f"[!] OpenRouter non-JSON ({j.get('model', 'free')}, len={len(txt)})")
                else:
                    print(f"[!] OpenRouter HTTP {r.status_code}: {r.text[:120]}")
                    if "free-models-per-day" in r.text:
                        break
            except Exception as e:
                print(f"[!] OpenRouter LLM warning: {e}")

    return None


def generate_backdrop_image(prompt: str, out_path: str) -> bool:
    """Generates a custom moody 3D scene backdrop PNG via Cloudflare FLUX.1-schnell."""
    cf_id = (os.getenv("CLOUDFLARE_ACCOUNT_ID") or "").strip()
    cf_tok = (os.getenv("CLOUDFLARE_API_TOKEN") or "").strip()
    if not (cf_id and cf_tok):
        return False
    try:
        r = requests.post(
            f"https://api.cloudflare.com/client/v4/accounts/{cf_id}/ai/run/@cf/black-forest-labs/flux-1-schnell",
            headers={"Authorization": f"Bearer {cf_tok}"},
            json={"prompt": prompt},
            timeout=30,
        )
        if r.status_code == 200:
            b64 = (r.json().get("result") or {}).get("image")
            if b64:
                os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
                with open(out_path, "wb") as f:
                    f.write(base64.b64decode(b64))
                print(f"[✓ FLUX Backdrop] Generated custom 3D backdrop -> {out_path}")
                return True
        else:
            print(f"[!] FLUX HTTP {r.status_code}: {r.text[:140]}")
    except Exception as e:
        print(f"[!] Backdrop Flux generation skipped: {e}")
    return False
