import datetime
import json
import os
import re
from pipeline.llm_client import call_json_llm


BANNED_OPENERS = (
    "stop wasting",
    "stop paying insane",
    "most developers waste",
    "manual coding is",
    "if you are still prompting",
    "feel totally illegal",
)

WEAK_FILLERS = (
    "becomes very efficient always",
    "enables smart decision making",
    "provide detailed project insights",
    "with full confidence",
    "unlock your tech stack",
)

ACCENTS = ["#00FFAA", "#38BDF8", "#F59E0B", "#A855F7", "#10B981"]


def _clean_spoken(text: str, end_punct: bool = True) -> str:
    text = re.sub(r"https?://\S+", "", text or "")
    text = re.sub(r"[#*_~`><|]", "", text)
    text = text.replace("—", ", ").replace("–", ", ")
    text = re.sub(r"\bseamlessly\b", "cleanly", text, flags=re.IGNORECASE)
    text = re.sub(r"(\d+)\s*%", r"\1 percent", text)
    text = re.sub(r"\bCLAUDE\.md\b", "Claude dot M D", text, flags=re.IGNORECASE)
    text = re.sub(r"\.md\b", " dot M D", text, flags=re.IGNORECASE)
    text = re.sub(r"\bLLM\b", "L L M", text)
    text = re.sub(r"\bLLMs\b", "L L Ms", text)
    text = re.sub(r"\bMCP\b", "M C P", text)
    text = re.sub(r"\bAPI\b", "A P I", text)
    # Strip weak sentence-ending adverb slop often appended by small models
    text = re.sub(
        r"(?:\s+\b(?:always|instantly|quickly|rapidly|smoothly|easily|perfectly|effectively|seamlessly|greatly|now)\b){1,2}(?=[.?!]*\s*$)",
        "",
        text.strip(),
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\s+", " ", text).strip()
    if end_punct and text and text[-1] not in ".!?":
        text += "."
    return text


def _clip_words(text: str, max_len: int) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(s) <= max_len:
        return s
    cut = s[:max_len].rsplit(" ", 1)[0].rstrip(",;:-.")
    return cut if len(cut) >= 10 else s[:max_len]


def _build_archetype_prompt(archetype: str, clean_kw: str) -> str:
    style_ban = (
        "- STYLE RULES (CRITICAL): Write natural conversational spoken English like a top human creator (@Ripping / Matthew Berman / Varun Mayya) — mix punchy 5-word drops with fluent 14-word explanations, ending every line with period or question mark.\n"
        "- FORBIDDEN FILLER: NEVER pad endings with weak adverbs ('now', 'rapidly', 'quickly', 'smoothly', 'greatly', 'effectively', 'seamlessly', 'always') or clichés ('Stop wasting hours', 'unlock your tech stack', 'enables smart decision making', 'revolutionizes').\n"
    )
    if archetype == "comic_story":
        return (
            "Write a heartfelt, reflective 22-28 second graphic-novel story Reel script (60-88 spoken words, 6 beats) on psychology, mind-traps, and real human dilemmas.\n"
            + style_ban +
            "GOLD TONE (@sochozaratv style — intimate second-person story, ZERO tech tutorial jargon, ZERO pushy sales pitch):\n"
            "  b0: \"Every shortcut feels like a superpower at two in the morning.\"\n"
            "  b1: \"One click finishes ten tasks while you sit back feeling unstoppable.\"\n"
            "  b2: \"Then the laptop closes, and friends ask what you actually think.\"\n"
            "  b3: \"Suddenly your pen freezes over blank paper because borrowed clarity disappears fast.\"\n"
            "  b4: \"Confidence never comes from having answers; it comes from surviving friction.\"\n"
            "  cta: \"Keep the hard reps yours. Follow Jayant Digital Studio for the next story.\"\n"
            "Return ONLY valid JSON with keys:\n"
            "  'beats': [{'id':'b0','cue':'w','text':'...'},{'id':'b1','cue':'w','text':'...'},{'id':'b2','cue':'w','text':'...'},{'id':'b3','cue':'w','text':'...'},{'id':'b4','cue':'w','text':'...'},{'id':'cta','cue':'w','text':'...'}],\n"
            "  'story': {'kicker':'PSYCHOLOGY · MIND TRAPS','title':'SHORT HOOK TITLE','title_gold':'HIGHLIGHT WORD','panel_prompts':['6 concise graphic-novel scene art descriptions without text']},\n"
            "  'top_badge': '@jayant.digitalstudio',\n"
            "  'youtube_title': 'Emotional curiosity title under 56 chars', 'instagram_summary': '2 warm reflective sentences for caption', 'hashtags': ['#psychology','#mindset','#ai','#storytelling']"
        )
    if archetype == "sketch_paradox":
        return (
            "Write a gripping 24-30 second hand-drawn whiteboard paradox Reel script (65-95 spoken words, 6 beats, The Trade-Off Paradox / Attention Residue style).\n"
            + style_ban +
            "GOLD TONE (calm, sharp human psychology truth, visual metaphor sketched live on parchment):\n"
            "  b0: \"You tell yourself checking one message only takes three seconds.\"\n"
            "  b1: \"So you pick the easy path and let the algorithm interrupt.\"\n"
            "  b2: \"But twenty-three minutes of deep focus quietly bleed into nothing.\"\n"
            "  b3: \"Psychologists call it attention residue, your brain stays trapped behind.\"\n"
            "  b4: \"A life with zero friction sounds free until your edge quietly fades.\"\n"
            "  cta: \"Protect your attention like your life depends on it.\"\n"
            "Return ONLY valid JSON matching crisp concrete labels (NEVER copy placeholder hints!):\n"
            "  'beats': [{'id':'b0','cue':'w','text':'...'},{'id':'b1','cue':'w','text':'...'},{'id':'b2','cue':'w','text':'...'},{'id':'b3','cue':'w','text':'...'},{'id':'b4','cue':'w','text':'...'},{'id':'cta','cue':'w','text':'...'}],\n"
            "  'sketch': {\n"
            "    'title_line1': 'TOP LINE CAPS (e.g. THE ATTENTION)', 'title_gold': 'GOLD WORD', 'title_line2': 'SECOND LINE CAPS (e.g. RESIDUE TRAP)',\n"
            "    'z0': {'actor':'YOU','action':'3 SEC CHECK','struck':'DEEP FOCUS','alt':'SHALLOW LOOP'},\n"
            "    'z1': {'left_box':'STAY WITH WORK','right_box':'FAST DISTRACTION','verdict':'NO FREE SWITCHES'},\n"
            "    'z2': {'stat':'23 MIN','sub':'FOCUS COST PER CHECK','crossed':'QUICK MULTITASK','truth':'ATTENTION RESIDUE'},\n"
            "    'z3': {'thesis_top':'THE PARADOX OF','thesis_big':'ZERO FRICTION','strike_line':'easy effortlessness','stamp':'DOESN\\'T EXIST'},\n"
            "    'z4': {'left_lbl':'BORROWED SPEED','right_lbl':'OWNED SKILL','center_tag':'KEEP REPS'}\n"
            "  },\n"
            "  'top_badge': '@jayant.digitalstudio',\n"
            "  'youtube_title': 'Sharp curiosity paradox title under 56 chars', 'instagram_summary': '2 clear psychology insight sentences', 'hashtags': ['#psychology','#focus','#mindtraps','#selfimprovement']"
        )
    if archetype == "editorial_showcase":
        return (
            "Write a high-retention 28-36s tech editorial Reel script (80-115 spoken words, 7 beats) rendered with live UI cards.\n"
            + style_ban +
            "GOLD CADENCE (conversational flow, mixing short punches with fluent explanations — NO choppy robot bullets):\n"
            "  b0: \"Everyone says local AI replaces the cloud, until it hits one silent bottleneck.\"\n"
            "  b1: \"Here is the real difference between keeping data on a single GPU versus routing hard tasks to frontier models.\"\n"
            "  b2..b5: Cover concrete conflict, numbers/metrics, A/B setup comparison, and real-world nuance.\n"
            "  cta: \"Comment STACK for the full setup blueprint. Follow Jayant Digital Studio for tomorrow's teardown.\"\n"
            "ANTI-PLACEHOLDER RULE (STRICT): NEVER output literal labels like 'Chip 1', 'Label A', 'Label B', 'Stat 1', 'Setup ... close', 'line1', or 'Option A'. Fill EVERY card field with concrete, specific numbers and engineering facts from the topic!\n"
            "Return ONLY valid JSON with keys:\n"
            "  'beats': [{'id':'b0','cue':'w','text':'...'},{'id':'b1','cue':'w','text':'...'},{'id':'b2','cue':'w','text':'...'},{'id':'b3','cue':'w','text':'...'},{'id':'b4','cue':'w','text':'...'},{'id':'b5','cue':'w','text':'...'},{'id':'cta','cue':'w','text':'...'}],\n"
            "  'hook_prefix': '2-4 words', 'hook_accent': '1-2 words',\n"
            "  'terminal': {'filename':'config file name','status':'SHORT ALERT BADGE','lines':['> real command or config 1','> real metric line 2','> concrete routing rule 3','> outcome status 4'],'toasts':['Concrete metric chip','Real status chip']},\n"
            "  'proof_prefix': '2-3 words', 'proof_accent': '1-2 words',\n"
            "  'proof_card': {'source':'BENCHMARK OR REPORT NAME','date':'DEC 2026','title':'Specific Headline','before_txt':'Even tuned local models still hit ','highlight_txt':'a hard ceiling on multi-step tool calls','after_txt':', pushing heavy tasks back to cloud APIs.'},\n"
            "  'conflict_card': {'headline_prefix':'2-3 words','headline_accent':'1-2 words','bad_rules':[{'text':'Specific failure 1','tag':'BOTTLENECK'},{'text':'Specific failure 2','tag':'COST'}],'good_rule':{'text':'Specific architectural fix','tag':'VERIFIED'}},\n"
            "  'metric_card': {'headline_prefix':'2-3 words','headline_accent':'1-2 words','title':'REAL METRIC COMPARISON TITLE','bar_1':{'label':'Specific Old Setup','value':100,'display':'Specific Number/Cost','color':'#EF4444'},'bar_2':{'label':'Specific Hybrid Setup','value':32,'display':'Specific Lower Cost/Gain','color':'#10B981'},'badges':['Real Concrete Stat','Real Benefit Pill']},\n"
            "  'ab_card': {'headline_prefix':'2-3 words','headline_accent':'1-2 words','bad_title':'OLD FRAGILE SETUP','bad_lines':['Specific pain point 1','Specific pain point 2'],'good_title':'HYBRID ARCHITECTURE','good_lines':['Specific win 1','Specific win 2']},\n"
            "  'steps_card': {'headline_prefix':'2-3 words','headline_accent':'1-2 words','steps':[{'title':'Actionable step 1','sub':'Short technical detail'},{'title':'Actionable step 2','sub':'Short technical detail'},{'title':'Actionable step 3','sub':'Short technical detail'}]},\n"
            "  'top_badge': '@jayant.digitalstudio', 'cta_kicker': 'Want the setup?', 'cta_keyword': 'STACK',\n"
            "  'youtube_title': 'Curiosity title under 56 chars', 'instagram_summary': '2 clear sentences summarizing the video without promo links', 'hashtags': ['#aiengineering','#localai','#devtools','#coding']"
        )
    if archetype == "eli5_dialogue":
        return (
            "You write hilarious, super relatable 22-26 second 3D character dialogue skits ('learner' asking blunt human questions + 'mentor' explaining with an unforgettable everyday analogy on a whiteboard, @canwebuildthis style).\n"
            + style_ban +
            "GOLD REFERENCE TONE (@canwebuildthis energy — casual, funny, ZERO dry SaaS jargon):\n"
            "  learner: \"Wait, if AI writes all my ideas, am I getting twice as smart?\"\n"
            "  mentor: \"Easy question. Imagine going to the gym and letting a robot lift your barbell.\"\n"
            "  learner: \"Hey, no sweat, heavier weights, right?\"\n"
            "  mentor: \"Sure, until the barbell moves... and your arms stay the same size.\"\n"
            "  learner: \"Wait, what happens when a real problem shows up?\"\n"
            "  mentor: \"Your brain never practiced the friction. Use the tool to coach your form, never skip the lift.\"\n"
            "  learner: \"So skip the struggle and lose the muscle?\"\n"
            "  mentor: \"Exactly. Keep the hard reps yours, and follow for part two.\"\n"
            "Return ONLY valid JSON matching ALL keys cleanly (8 dialogue items totaling 60-85 words):\n"
            "  'dialogue': [\n"
            "    {'id':'d0','speaker':'learner','board_mode':'intro','text':'curious funny opening question'},\n"
            "    {'id':'d1','speaker':'mentor','board_mode':'intro','text':'punchy everyday analogy opener'},\n"
            "    {'id':'d2','speaker':'learner','board_mode':'problem','text':'cheeky naive assumption'},\n"
            "    {'id':'d3','speaker':'mentor','board_mode':'problem','text':'sharp humorous reality check'},\n"
            "    {'id':'d4','speaker':'learner','board_mode':'steps','text':'curious follow-up question'},\n"
            "    {'id':'d5','speaker':'mentor','board_mode':'steps','text':'vivid explanation of the analogy'},\n"
            "    {'id':'d6','speaker':'learner','board_mode':'summary','text':'short realization contrast'},\n"
            "    {'id':'d7','speaker':'mentor','board_mode':'summary','text':'clean punchline + follow Jayant Digital Studio'}\n"
            "  ],\n"
            "  'whiteboard': {\n"
            "    'title': 'SHORT ANALOGY HEADER',\n"
            "    'jargon_words': ['buzzword1', 'buzzword2', 'buzzword3'],\n"
            "    'intro_line2': 'Okay. Think of a gym.',\n"
            "    'problem_badge': 'OUTSOURCED',\n"
            "    'problem_quote': '\"Zero sweat = zero strength\"',\n"
            "    'metaphor_nodes': [{'role':'YOU','eq':'watched','color':'#2563EB'},{'role':'ROBOT','eq':'lifted','color':'#EF4444'},{'role':'EDGE','eq':'zero','color':'#0F172A'}],\n"
            "    'summary_old': 'SKIP THE WORK = STAY WEAK',\n"
            "    'summary_new': 'KEEP THE REPS = REAL EDGE ✓',\n"
            "    'cta_line': 'FOLLOW FOR PART 2'\n"
            "  },\n"
            "  'top_badge': 'ELI5 · MIND TRAPS', 'cta_keyword': 'MINDSET',\n"
            "  'youtube_title': 'Relatable curiosity title under 56 chars', 'instagram_summary': '2 clear engaging sentences', 'hashtags': ['#psychology','#aithinking','#explained','#mindset']"
        )
    elif archetype == "warroom_arch":
        return (
            "You write tight 22-26 second 3D system-architecture Shorts (4-Node AI War Room visualization).\n"
            + style_ban +
            "GOLD REFERENCE TONE (match this razor-sharp pacing, adapted to the given topic):\n"
            "  b0: \"Stop forcing one monolithic model to juggle five engineering jobs alone.\"\n"
            "  b1: \"Watch what happens when four specialist nodes split the pipeline cleanly.\"\n"
            "  b2: \"Node one ingests live files with zero guessing.\"\n"
            "  ...\n"
            "CRITICAL WORD COUNT REQUIREMENT:\n"
            "- Write EXACTLY 7 spoken narrator sentences (beats b0, b1, b2, b3, b4, b5, cta).\n"
            "- EVERY sentence must be 8 to 12 vivid spoken English words explaining real architecture mechanics.\n"
            "- TOTAL SPOKEN WORDS across all 7 beats MUST BE 56 to 74 WORDS.\n"
            "- Return ONLY valid JSON with ALL 7 beat objects cleanly:\n"
            "  'beats': [\n"
            "    {'id':'b0','cue':'word','text':'8-11 word hook explaining the failure or trigger'},\n"
            "    {'id':'b1','cue':'word','text':'8-11 word reveal introducing the 4-node architecture'},\n"
            "    {'id':'b2','cue':'word','text':'8-11 word breakdown of stage 1 data ingest'},\n"
            "    {'id':'b3','cue':'word','text':'8-11 word breakdown of stage 2 planning/routing'},\n"
            "    {'id':'b4','cue':'word','text':'8-11 word breakdown of stage 3 execution/tool calls'},\n"
            "    {'id':'b5','cue':'word','text':'8-11 word explanation of verification and isolated safety'},\n"
            "    {'id':'cta','cue':'stack','text':'7-10 word CTA telling viewer to comment keyword and follow'}\n"
            "  ],\n"
            "  'node_labels': ['01 INGEST', '02 PLANNER', '03 EXECUTOR', '04 VERIFIER'],\n"
            "  'top_badge': 'JDS // SYSTEM MAP',\n"
            "  'status_overload': '● MONOLITH OVERLOAD',\n"
            "  'status_online': '● 4 NODES ONLINE',\n"
            "  'status_locked': '● VERIFIED OUTPUT',\n"
            "  'cta_kicker': 'STEAL THIS ARCHITECTURE',\n"
            "  'cta_keyword': 'WORKFLOW',\n"
            "  'youtube_title': 'Sharp curiosity title under 58 chars naming the architecture',\n"
            "  'instagram_summary': '2 clear technical sentences explaining how these 4 stages work together',\n"
            "  'hashtags': ['#aiagents', '#systemdesign', '#automation', '#devtools']"
        )
    else:
        return (
            "You write high-craft 22-26 second 3D X-ray mechanism Shorts ('Inside Tech': glowing 3D keycap -> shattering cubes -> neural lattice -> tool ports -> iridescent crystal).\n"
            + style_ban +
            "GOLD REFERENCE TONE (match this sensory millisecond-by-millisecond pacing, adapted to the given topic):\n"
            "  b0: \"You hit Enter. Zero point four seconds later, live code compiles.\"\n"
            "  b1: \"Here is what actually happens inside the stack right now.\"\n"
            "  b2: \"First, your raw query shatters into searchable math vectors, not strings.\"\n"
            "  ...\n"
            "CRITICAL WORD COUNT REQUIREMENT:\n"
            "- Write EXACTLY 7 full narrated sentences (b0, b1, b2, b3, b4, b5, cta).\n"
            "- EVERY sentence MUST be 8 to 12 vivid spoken English words. TOTAL SPOKEN WORDS: 56 to 74 WORDS!\n"
            "- Return ONLY valid JSON with ALL 7 beat objects cleanly:\n"
            "  'beats': [\n"
            "    {'id':'b0','cue':'word','text':'8-11 word kinetic opener on triggering the system'},\n"
            "    {'id':'b1','cue':'word','text':'7-10 word dive inside what fires under the hood'},\n"
            "    {'id':'b2','cue':'word','text':'8-11 word breakdown of tokenizing or decomposing inputs'},\n"
            "    {'id':'b3','cue':'word','text':'8-11 word breakdown of neural routing across layers'},\n"
            "    {'id':'b4','cue':'word','text':'8-11 word breakdown of plugging into live external tools'},\n"
            "    {'id':'b5','cue':'word','text':'8-11 word explanation of collapsing to verified output'},\n"
            "    {'id':'cta','cue':'stack','text':'7-10 word CTA inviting comment keyword and follow'}\n"
            "  ],\n"
            "  'keycap_label': 'RUN ↵',\n"
            "  'stages': ['01 // INPUT', '02 // DECODE', '03 // VECTOR', '04 // ROUTE', '05 // TOOLS', '06 // LOCK', '07 // BLUEPRINT'],\n"
            "  'top_badge': 'TOPIC NAME · 3D',\n"
            "  'cta_kicker': 'INSIDE THE ARCHITECTURE',\n"
            "  'cta_keyword': 'STACK',\n"
            "  'youtube_title': 'Curiosity title under 58 chars naming the topic mechanism',\n"
            "  'instagram_summary': '2 clear engineering sentences explaining what happens under the hood',\n"
            "  'hashtags': ['#aiarchitecture', '#machinelearning', '#coding', '#techexplained']"
        )


def _count_beats_words(items: list[dict]) -> int:
    return len(" ".join(_clean_spoken(x.get("text", "")) for x in (items or [])).split())


def run_script_agent(
    dossier_path: str = "assets/research_dossier.json",
    cta_keyword: str = "STACK",
    research_dossier: dict = None,
) -> dict:
    print("=" * 65)
    print("✍️ [AGENT 2: SCRIPT AGENT] Writing Tight 3D Visual Script & Clean Metadata...")
    print("=" * 65)

    if research_dossier:
        dossier = research_dossier
    elif os.path.exists(dossier_path):
        with open(dossier_path, "r") as f:
            dossier = json.load(f)
    else:
        raise FileNotFoundError(f"Dossier {dossier_path} not found.")

    items = dossier.get("items", [])
    hero = items[0] if items else {
        "name": "AI Execution Loop",
        "title": "How AI agents verify outputs",
        "description": "Separating planning from verification stops silent drift.",
    }
    archetype = dossier.get("archetype", "inside_tech")
    topic_name = hero.get("name", "AI Stack")
    topic_desc = hero.get("description", "")
    topic_angle = hero.get("title", topic_name)

    accent = ACCENTS[(hash(topic_name) + int(dossier.get("slot_id", 1))) % len(ACCENTS)]
    clean_kw = re.sub(r"[^A-Z0-9]", "", (cta_keyword or "MAP").upper())[:12] or "MAP"
    spoken_topic = _clean_spoken(topic_name, end_punct=False)

    creator_ctx = ""
    if dossier.get("mode") == "creator_upgrade" or dossier.get("source_transcript"):
        sc = dossier.get("source_creator") or {}
        ub = dossier.get("upgraded_brief") or {}
        creator_ctx = (
            f"\nUPGRADE MANDATE: You are outperforming {sc.get('name', 'a creator')}'s video ('{sc.get('original_title', topic_name)}').\n"
            f"Write a MUCH punchier, clearer, faster Fireship-grade 3D breakdown stripping all conversational filler.\n"
            f"UPGRADED BRIEF: {json.dumps(ub)}\n"
            f"SOURCE TRANSCRIPT FACTS:\n{(dossier.get('source_transcript') or '')[:2600]}\n"
        )

    sys_p = _build_archetype_prompt(archetype, clean_kw)
    usr_p = (
        f"TOPIC: {topic_name}\n"
        f"ANGLE: {topic_angle}\n"
        f"DETAILS: {topic_desc}\n"
        f"CTA KEYWORD: {clean_kw}\n"
        f"{creator_ctx}"
        f"Remember: fluid natural spoken English totaling {'85 to 115' if archetype == 'editorial_showcase' else '56 to 76'} words."
    )

    llm_out = call_json_llm(sys_p, usr_p, temperature=0.6)
    list_key = "dialogue" if archetype == "eli5_dialogue" else "beats"
    raw_items = (llm_out or {}).get(list_key) if isinstance(llm_out, dict) else None

    min_wc = 55 if archetype == "editorial_showcase" else 42
    # Enforce rich spoken script range directly before falling back
    if not raw_items or _count_beats_words(raw_items) < min_wc or len(raw_items) < 6:
        cur_w = _count_beats_words(raw_items or [])
        print(f"[!] LLM draft too short ({cur_w}w / {len(raw_items or [])} items). Requesting full bespoke spoken expansion...")
        need_count = 8 if archetype == "eli5_dialogue" else 7
        target_wc = "85 to 115" if archetype == "editorial_showcase" else "60 to 75"
        expand_p = (
            f"TOPIC: {topic_name}\n"
            f"ANGLE: {topic_angle}\n"
            f"DETAILS: {topic_desc}\n"
            f"CTA KEYWORD: {clean_kw}\n"
            f"{creator_ctx}"
            f"Your previous JSON was rejected because it only had {cur_w} spoken words across {len(raw_items or [])} items.\n"
            f"Return the FULL JSON containing ALL {need_count} items in '{list_key}', totaling {target_wc} natural conversational spoken words.\n"
            f"Explain the REAL mechanics of {topic_name} specifically."
        )
        llm_retry = call_json_llm(sys_p, expand_p, temperature=0.55)
        if llm_retry and isinstance(llm_retry.get(list_key), list):
            llm_out = llm_retry
            raw_items = llm_retry.get(list_key)

    has_weak_filler = bool(
        raw_items and any(wf in " ".join(str(x.get("text", "")).lower() for x in raw_items) for wf in WEAK_FILLERS)
    )
    use_llm = bool(raw_items and len(raw_items) >= 6 and not has_weak_filler and 42 <= _count_beats_words(raw_items) <= 135)
    if not use_llm:
        print("[*] Using calibrated 62-word spoken architecture fallback tailored to topic.")

    if archetype == "comic_story":
        raw_b = raw_items if use_llm else [
            {"id": "b0", "cue": "midnight", "text": "Every shortcut feels like a superpower at two in the morning."},
            {"id": "b1", "cue": "tap", "text": "One fingertip spins out ten polished answers while you sit back feeling unstoppable."},
            {"id": "b2", "cue": "morning", "text": "Then the laptop closes, and friends across the table ask what you actually think."},
            {"id": "b3", "cue": "freeze", "text": "Suddenly your pen freezes over a blank page because borrowed clarity disappears fast."},
            {"id": "b4", "cue": "friction", "text": "Real confidence never comes from having answers; it comes from surviving friction."},
            {"id": "cta", "cue": "edge", "text": "Keep the hard reps yours. Follow Jayant Digital Studio for tomorrow's story."},
        ]
        beats = [{"id": b.get("id", f"b{i}"), "cue": str(b.get("cue", "")).lower(), "text": _clean_spoken(b.get("text", ""))} for i, b in enumerate(raw_b)]
        st = (llm_out or {}).get("story") or {}
        if not st.get("title"):
            st = {
                "kicker": "PSYCHOLOGY · MIND TRAPS",
                "title": topic_name.upper()[:34],
                "title_gold": (topic_name.upper().split()[-2] if len(topic_name.split()) >= 2 else topic_name.upper()),
                "panel_prompts": [],
            }
        scene_meta = {
            "archetype": "comic_story",
            "accent_hex": "#FACC15",
            "top_badge": (llm_out or {}).get("top_badge") or "@jayant.digitalstudio",
            "story": st,
        }
    elif archetype == "sketch_paradox":
        raw_b = raw_items if use_llm else [
            {"id": "b0", "cue": "check", "text": "You tell yourself glancing at one message only costs three seconds."},
            {"id": "b1", "cue": "split", "text": "So you take the quick shortcut and break deep work for a moment."},
            {"id": "b2", "cue": "residue", "text": "Look closer: twenty-three minutes of real concentration bleed straight into the void."},
            {"id": "b3", "cue": "paradox", "text": "Researchers call it attention residue, part of your mind stays stuck behind."},
            {"id": "b4", "cue": "edge", "text": "An effortless mind sounds free until every difficult problem feels impossible."},
            {"id": "cta", "cue": "focus", "text": "Protect your friction and your focus. Follow Jayant Digital Studio for part two."},
        ]
        beats = [{"id": b.get("id", f"b{i}"), "cue": str(b.get("cue", "")).lower(), "text": _clean_spoken(b.get("text", ""))} for i, b in enumerate(raw_b)]
        sk = (llm_out or {}).get("sketch") or {}
        if not sk.get("title_line1"):
            tw = topic_name.upper().split()
            sk = {
                "title_line1": " ".join(tw[:2]) if len(tw) >= 2 else topic_name.upper(),
                "title_gold": tw[1] if len(tw) >= 2 else tw[0],
                "title_line2": " ".join(tw[2:]) if len(tw) > 2 else "PARADOX",
                "z0": {"actor": "YOU", "action": "3 SEC CHECK", "struck": "DEEP FOCUS", "alt": "SHALLOW LOOP"},
                "z1": {"left_box": "STAY WITH WORK", "right_box": "QUICK DOPAMINE", "verdict": "NO FREE SWITCHES"},
                "z2": {"stat": "23 MIN", "sub": "FOCUS LOST PER CHECK", "crossed": "FREE MULTITASK", "truth": "ATTENTION RESIDUE"},
                "z3": {"thesis_top": "THE PARADOX OF", "thesis_big": "ZERO FRICTION", "strike_line": "growth without struggle", "stamp": "DOESN'T EXIST"},
                "z4": {"left_lbl": "BORROWED SPEED", "right_lbl": "OWNED SKILL", "center_tag": "KEEP REPS"},
            }
        scene_meta = {
            "archetype": "sketch_paradox",
            "accent_hex": "#FACC15",
            "top_badge": (llm_out or {}).get("top_badge") or "@jayant.digitalstudio",
            "sketch": sk,
        }
    elif archetype == "editorial_showcase":
        raw_b = raw_items if use_llm else [
            {"id": "b0", "cue": "start", "text": f"Most teams misunderstand {spoken_topic}, and here is why the bottleneck hits hard in production."},
            {"id": "b1", "cue": "proof", "text": f"{_clean_spoken(topic_desc)}"},
            {"id": "b2", "cue": "clash", "text": "When workloads scale up, forcing one naive setup to handle every task causes cost spikes and brittle errors."},
            {"id": "b3", "cue": "metric", "text": "Instead of an all-or-nothing tradeoff, splitting predictable execution from complex reasoning slashes overhead cleanly."},
            {"id": "b4", "cue": "shift", "text": "Route fast sensitive steps through your local runtime while reserving heavyweight frontier weights strictly for hard synthesis."},
            {"id": "b5", "cue": "catch", "text": "You keep full privacy on routine traffic without giving up flagship accuracy when stakes jump."},
            {"id": "cta", "cue": clean_kw.lower(), "text": f"Comment {clean_kw} for the full architecture notes, and follow @jayant.digitalstudio for tomorrow's teardown."},
        ]
        beats = [{"id": b.get("id", f"b{i}"), "cue": str(b.get("cue", "")).lower(), "text": _clean_spoken(b.get("text", ""))} for i, b in enumerate(raw_b)]
        lo = llm_out or {}
        scene_meta = {
            "archetype": "editorial_showcase",
            "accent_hex": "#10B981",
            "top_badge": lo.get("top_badge") or "@jayant.digitalstudio",
            "hook_prefix": lo.get("hook_prefix") or f"{_clip_words(topic_name, 22)}:",
            "hook_accent": lo.get("hook_accent") or "Inside Look",
            "terminal": lo.get("terminal") or {
                "filename": f"{re.sub(r'[^a-z0-9]+', '_', topic_name.lower())[:16]}.yml",
                "status": "PIPELINE ROUTING",
                "lines": ["mode: hybrid_execution", f"focus: {_clip_words(topic_name, 24)}", "privacy: local_verified", "escalation: frontier_fallback"],
                "toasts": ["Low Latency", "Isolated Context"],
            },
            "proof_prefix": lo.get("proof_prefix") or "The core",
            "proof_accent": lo.get("proof_accent") or "insight",
            "proof_card": lo.get("proof_card") or {
                "source": "ENGINEERING BREAKDOWN",
                "date": datetime.datetime.now(datetime.timezone.utc).strftime("%b %Y").upper(),
                "title": _clip_words(topic_angle or topic_name, 56),
                "before_txt": "Takeaway: ",
                "highlight_txt": _clip_words(topic_desc or "Hybrid execution pairs speed with reliability.", 115),
                "after_txt": ".",
            },
            "conflict_card": lo.get("conflict_card") or {
                "headline_prefix": "Why monoliths",
                "headline_accent": "stall",
                "bad_rules": [
                    {"text": "All-cloud token bleed", "tag": "COST"},
                    {"text": "All-local capacity ceiling", "tag": "LIMIT"},
                ],
                "good_rule": {"text": "Hybrid Routing + Verification", "tag": "VERIFIED"},
            },
            "metric_card": lo.get("metric_card") or {
                "headline_prefix": "Smarter route,",
                "headline_accent": "lower overhead",
                "title": "NAIVE SETUP VS HYBRID STACK",
                "bar_1": {"label": "Naive Routing", "value": 100, "display": "High Overhead", "color": "#EF4444"},
                "bar_2": {"label": "Hybrid Split", "value": 30, "display": "Lean & Fast", "color": "#10B981"},
                "badges": ["Data Sovereignty", "Frontier Escalation"],
            },
            "ab_card": lo.get("ab_card") or {
                "headline_prefix": "Stop",
                "headline_accent": "guessing",
                "bad_title": "OLD PIPELINE",
                "bad_lines": ["Single-tier brute forcing", "Unchecked raw outputs"],
                "good_title": "HYBRID STACK",
                "good_lines": ["Fast private local pass", "Verified escalation"],
            },
            "steps_card": lo.get("steps_card") or {
                "headline_prefix": "3-Step",
                "headline_accent": "Rollout",
                "steps": [
                    {"title": "Classify private vs complex load", "sub": "Route sensitive tasks locally"},
                    {"title": "Automate objective verification", "sub": "Gate outputs with deterministic checks"},
                    {"title": "Escalate only hard edge cases", "sub": "Keep cost & latency predictable"},
                ],
            },
            "cta_kicker": lo.get("cta_kicker") or "Want the blueprint?",
        }
    elif archetype == "eli5_dialogue":
        dlg = raw_items if use_llm else [
            {"id": "d0", "speaker": "learner", "board_mode": "intro", "text": "Wait, if AI writes all my ideas, am I getting twice as smart?"},
            {"id": "d1", "speaker": "mentor", "board_mode": "intro", "text": "Easy question. Imagine going to the gym and letting a robot lift your barbell."},
            {"id": "d2", "speaker": "learner", "board_mode": "problem", "text": "Hey, zero sweat and heavier weights sounds great right?"},
            {"id": "d3", "speaker": "mentor", "board_mode": "problem", "text": "Sure, until the barbell moves while your own arms stay tiny."},
            {"id": "d4", "speaker": "learner", "board_mode": "steps", "text": "Wait, so what breaks when a hard problem shows up?"},
            {"id": "d5", "speaker": "mentor", "board_mode": "steps", "text": "Your brain never practiced the friction. Let AI spot your form, never skip the lift."},
            {"id": "d6", "speaker": "learner", "board_mode": "summary", "text": "So skipping the struggle just kills the muscle?"},
            {"id": "d7", "speaker": "mentor", "board_mode": "summary", "text": "Exactly. Keep the hard reps yours, and follow Jayant Digital Studio for part two."},
        ]
        beats = [
            {
                "id": d.get("id", f"d{i}"),
                "speaker": d.get("speaker", "mentor" if i % 2 else "learner"),
                "board_mode": d.get("board_mode", "intro"),
                "text": _clean_spoken(d.get("text", "")),
            }
            for i, d in enumerate(dlg)
        ]
        wb = (llm_out or {}).get("whiteboard") or {}
        if not wb.get("title"):
            wb = {
                "title": topic_name.upper()[:24],
                "jargon_words": ["shortcuts", "prompts", "autopilot"],
                "intro_line2": "Okay. Think of a gym.",
                "problem_badge": "OUTSOURCED",
                "problem_quote": '"Zero sweat = zero growth"',
                "metaphor_nodes": [
                    {"role": "YOU", "eq": "watched", "color": "#2563EB"},
                    {"role": "ROBOT", "eq": "lifted", "color": "#EF4444"},
                    {"role": "EDGE", "eq": "zero", "color": "#0F172A"},
                ],
                "summary_old": "SKIP FRICTION = STAY WEAK",
                "summary_new": "KEEP REPS = REAL EDGE ✓",
                "cta_line": "FOLLOW @JAYANT.DIGITALSTUDIO",
            }
        else:
            pq = str(wb.get("problem_quote", ""))
            if not pq.strip() or "short sharp" in pq.lower() or "contrast" == pq.lower().strip():
                wb["problem_quote"] = '"Manual prompting breaks"'
            default_icons = ["🧠", "🔌", "⚡", "✅"]
            steps = wb.get("steps") or []
            seen_ic = set()
            for idx, st in enumerate(steps[:4]):
                ic = str(st.get("icon", "")).strip()
                if not ic or ic in seen_ic:
                    st["icon"] = default_icons[idx % len(default_icons)]
                seen_ic.add(st["icon"])
        scene_meta = {
            "archetype": "eli5_dialogue",
            "accent_hex": "#F59E0B",
            "top_badge": (llm_out or {}).get("top_badge") or f"ELI5 // {topic_name.upper()[:16]}",
            "whiteboard": wb,
        }
    elif archetype == "warroom_arch":
        raw_b = raw_items if use_llm else [
            {"id": "b0", "cue": "one", "text": "Forcing one giant prompt to juggle four engineering roles fails quietly."},
            {"id": "b1", "cue": "nodes", "text": f"Watch what changes when {spoken_topic} splits work across four nodes."},
            {"id": "b2", "cue": "pulls", "text": "Node one pulls verified live context without inventing fake numbers."},
            {"id": "b3", "cue": "locks", "text": "Node two locks the system blueprint before a single command runs."},
            {"id": "b4", "cue": "attacks", "text": "Node three writes clean execution code while node four attacks every bug."},
            {"id": "b5", "cue": "drift", "text": "Isolated context stops compounding drift and keeps production output deterministic."},
            {"id": "cta", "cue": clean_kw.lower(), "text": f"Comment {clean_kw} to grab the diagram, and follow for episode two."},
        ]
        beats = [{"id": b.get("id", f"b{i}"), "cue": str(b.get("cue", "")).lower(), "text": _clean_spoken(b.get("text", ""))} for i, b in enumerate(raw_b)]
        scene_meta = {
            "archetype": "warroom_arch",
            "accent_hex": "#38BDF8",
            "top_badge": (llm_out or {}).get("top_badge") or f"JDS // {topic_name.upper()[:16]}",
            "node_labels": (llm_out or {}).get("node_labels") or ["01 INGEST", "02 BLUEPRINT", "03 BUILD", "04 AUDIT"],
            "status_overload": (llm_out or {}).get("status_overload") or "● MONOLITH OVERLOAD",
            "status_online": (llm_out or {}).get("status_online") or "● 4 NODES ONLINE",
            "status_locked": (llm_out or {}).get("status_locked") or "● ZERO HALLUCINATIONS",
            "cta_kicker": (llm_out or {}).get("cta_kicker") or "STEAL THIS ARCHITECTURE",
        }
    else:
        raw_b = raw_items if use_llm else [
            {"id": "b0", "cue": "trigger", "text": f"You trigger {spoken_topic}. Milliseconds later, four hidden stages fire in sequence."},
            {"id": "b1", "cue": "inside", "text": "Here is what actually happens inside the architecture right now."},
            {"id": "b2", "cue": "splits", "text": "First, your raw request splits into structured vectors instead of plain words."},
            {"id": "b3", "cue": "scans", "text": "Next, core routing scans context across every active layer in parallel."},
            {"id": "b4", "cue": "ports", "text": "Need live truth? It plugs straight into external tool ports mid-thought."},
            {"id": "b5", "cue": "locks", "text": "Finally, noisy possibilities collapse into one verified deterministic response."},
            {"id": "cta", "cue": clean_kw.lower(), "text": f"Comment {clean_kw} for the 3D breakdown, and follow for part two."},
        ]
        beats = [{"id": b.get("id", f"b{i}"), "cue": str(b.get("cue", "")).lower(), "text": _clean_spoken(b.get("text", ""))} for i, b in enumerate(raw_b)]
        scene_meta = {
            "archetype": "inside_tech",
            "accent_hex": accent,
            "top_badge": (llm_out or {}).get("top_badge") or f"{topic_name.upper()[:18]} · 3D",
            "keycap_label": (llm_out or {}).get("keycap_label") or "RUN ↵",
            "stages": (llm_out or {}).get("stages") or [
                "01 // TRIGGER",
                "02 // ENTERING CORE",
                "03 // VECTOR SPLIT",
                "04 // ROUTING MATRIX",
                "05 // LIVE TOOL PORTS",
                "06 // CONVERGENCE",
                "07 // FULL BLUEPRINT",
            ],
            "cta_kicker": (llm_out or {}).get("cta_kicker") or "INSIDE THE ARCHITECTURE",
        }

    if any(b in beats[0]["text"].lower() for b in BANNED_OPENERS) or "revolutionizes" in beats[0]["text"].lower():
        beats[0]["text"] = f"Watch how {spoken_topic} automates what used to take hours."

    cta_kw_final = re.sub(r"[^A-Z0-9]", "", str((llm_out or {}).get("cta_keyword") or clean_kw).upper())[:12] or clean_kw
    if beats:
        beats[-1]["text"] = re.sub(r"\bfollow\s+(?:inside\s+tech|war\s*room)\b", "follow for part two", beats[-1]["text"], flags=re.IGNORECASE)
    if beats and archetype in ("inside_tech", "warroom_arch", "editorial_showcase") and "comment" not in beats[-1]["text"].lower():
        beats[-1]["text"] = f"Comment {cta_kw_final} for the full breakdown, and follow for part two."

    full_script = " ".join(b["text"] for b in beats)
    # Guard against placeholder echoes like "<=22CH"
    tb = str(scene_meta.get("top_badge", ""))
    if "<=" in tb or "UPPERCASE" in tb or "TOPIC NAME" in tb or len(tb.strip()) < 3:
        scene_meta["top_badge"] = f"{topic_name.upper()[:20]} · 3D"
    kc = str(scene_meta.get("cta_kicker", ""))
    if "<=" in kc or "UPPERCASE" in kc:
        scene_meta["cta_kicker"] = "INSIDE THE ARCHITECTURE"
    scene_meta["cta_keyword"] = cta_kw_final
    scene_meta["cta_sub"] = "Follow @jayant.digitalstudio · Part 2 Next"

    default_yt = (
        topic_name
        if topic_name.lower().startswith(("how ", "why ", "the ", "what ", "inside "))
        else f"How {topic_name} Works Under the Hood"
    )
    raw_yt = re.sub(r"[#*\n]", "", str((llm_out or {}).get("youtube_title") or default_yt)).strip()
    if len(raw_yt) < 16:
        raw_yt = default_yt
    yt_title = raw_yt[:58].rsplit(" ", 1)[0].rstrip(",;:-") if len(raw_yt) > 58 else raw_yt

    raw_ig_sum = re.sub(r"https?://\S+", "", str((llm_out or {}).get("instagram_summary") or topic_desc))
    ig_summary = re.sub(r"[*\n]", " ", raw_ig_sum).strip()
    hashtags = (llm_out or {}).get("hashtags") or ["#aiengineering", "#devtools", "#machinelearning", "#jayantdigitalstudio"]
    hashtags = [h if h.startswith("#") else f"#{h}" for h in hashtags[:4]]

    script_data = {
        "archetype": archetype,
        "topic_name": topic_name,
        "hook": beats[0]["text"],
        "beats": beats,
        "full_script": full_script,
        "word_count": len(full_script.split()),
        "cta_keyword": cta_kw_final,
        "youtube_title": yt_title,
        "instagram_summary": ig_summary,
        "hashtags": hashtags,
        "scene_meta": scene_meta,
    }

    os.makedirs("assets", exist_ok=True)
    with open("assets/viral_script.json", "w") as f:
        json.dump(script_data, f, indent=2)

    print(f"[✓] Script Locked [{archetype}] ({script_data['word_count']} words)")
    print(f"    YT Title: {yt_title}")
    print(f"    Hook:     {script_data['hook']}")
    return script_data


if __name__ == "__main__":
    run_script_agent()
