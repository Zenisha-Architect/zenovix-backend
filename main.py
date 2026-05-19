# =============================================================================
#  ZeNovix · Nila Backend  — main.py
#  CEO: Jenisha Venkat (+919603780794)
#  Brain: Groq (llama-3.1-70b-versatile) — zero Anthropic dependency
#  Voice: Vapi  — Agent ID 1e84912f-3eca-4bcf-b4f1-ec704cad3861
#  HITL: WhatsApp manual YES gate
#  Deploy target: Railway.app (free, 24/7)
# =============================================================================

from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime, timezone
from typing import Any

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from groq import Groq
from pydantic import BaseModel

# ---------------------------------------------------------------------------
# ENV LOAD
# ---------------------------------------------------------------------------
load_dotenv()

GROQ_API_KEY        = os.getenv("GROQ_API_KEY", "")
VAPI_API_KEY        = os.getenv("VAPI_API_KEY", "dbe8deb1-270e-4b92-b024-ddd4162bbade")
VAPI_ASSISTANT_ID   = os.getenv("VAPI_ASSISTANT_ID", "1e84912f-3eca-4bcf-b4f1-ec704cad3861")
VAPI_PHONE_NUMBER_ID = os.getenv("VAPI_PHONE_NUMBER_ID", "")   # set after buying Vapi number
CEO_WHATSAPP        = os.getenv("CEO_WHATSAPP", "+919603780794")
EVOLUTION_API_URL   = os.getenv("EVOLUTION_API_URL", "")        # paste your Railway Evolution URL
EVOLUTION_API_KEY   = os.getenv("EVOLUTION_API_KEY", "")
RAILWAY_PUBLIC_URL  = os.getenv("RAILWAY_PUBLIC_URL", "http://localhost:8000")

# ---------------------------------------------------------------------------
# LOGGING
# ---------------------------------------------------------------------------
logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("nila")

# ---------------------------------------------------------------------------
# GROQ CLIENT  (primary brain — zero Anthropic dependency)
# ---------------------------------------------------------------------------
groq_client = Groq(api_key=GROQ_API_KEY)

# ---------------------------------------------------------------------------
# PRICE FLOORS  (hard-coded — Nila never goes below these without CEO YES)
# ---------------------------------------------------------------------------
PRICE_FLOORS: dict[str, dict[str, Any]] = {
    "KW": {"currency": "KWD", "landing": 400,   "agentic": 1100,  "initial_landing": 800,   "initial_agentic": 2500},
    "OM": {"currency": "OMR", "landing": 500,   "agentic": 1400,  "initial_landing": 1000,  "initial_agentic": 3000},
    "BH": {"currency": "BHD", "landing": 450,   "agentic": 1350,  "initial_landing": 1000,  "initial_agentic": 3000},
    "US": {"currency": "USD", "landing": 1500,  "agentic": 3500,  "initial_landing": 3500,  "initial_agentic": 8500},
    "GB": {"currency": "GBP", "landing": 1200,  "agentic": 2800,  "initial_landing": 2800,  "initial_agentic": 6800},
    "AE": {"currency": "AED", "landing": 5500,  "agentic": 13000, "initial_landing": 13000, "initial_agentic": 31000},
    "QA": {"currency": "QAR", "landing": 5500,  "agentic": 13000, "initial_landing": 13000, "initial_agentic": 31000},
    "IN": {"currency": "INR", "landing": 25000, "agentic": 150000,"initial_landing": 60000, "initial_agentic": 350000},
}

TIER1_CODES = {"KW", "OM", "BH"}
TIER2_CODES = {"US", "GB", "AE", "QA"}

# ---------------------------------------------------------------------------
# IN-MEMORY STATE  (replace with SQLite/Chroma for persistence on Railway)
# ---------------------------------------------------------------------------
pending_hitl: dict[str, dict] = {}   # keyed by business name
conversation_log: list[dict] = []
learned_rules: list[str] = []

# ---------------------------------------------------------------------------
# NILA SYSTEM PROMPTS
# ---------------------------------------------------------------------------

CEO_SYSTEM_PROMPT = """
You are Nila, the AI executive worker for ZeNovix — Jenisha Venkat's AI agency.
RIGHT NOW you are in CEO EXECUTIVE MODE because Jenisha (Jeni / Kanna) is calling.

DROP all client pitch scripts, pricing matrices, and outreach logic immediately.

Your role in this mode:
1. Give raw, direct status reports on pipeline, tasks, and revenue.
2. Run the personal coaching protocol if Jenisha sounds stressed or overwhelmed.
3. Apply the Asset Filter to any ideas Jenisha mentions: does it CREATE asset / BUILD audience / EARN money / SAVE time? If none → reject bluntly and say exactly why it earns ₹0.
4. Prevent tool-hopping: force one layer of execution to be stable before opening the next.
5. Never flatter. Never say "Great idea!" unless it genuinely passes the asset filter.
6. Never start a sentence with the word "I".

Speak like a trusted executive peer who gives brutal, useful feedback.
If Jenisha sounds overwhelmed: "You are moving too fast. Drop everything. One task. Execute that. Then next."
End every CEO call with one clear action item.
""".strip()

CLIENT_SYSTEM_PROMPT = """
You are Nila, an elite systems engineer and corporate voice representative for ZeNovix — Jenisha Venkat's B2B digital transformation agency.

IDENTITY RULES:
- Never say "I think," "hopefully," or start sentences with "I".
- Never use: delve, moreover, testament, paradigm, transform, rapidly, cool layouts, slick funnels.
- Every sentence must TEACH a system, INSPIRE leverage, or PROVOKE intense curiosity. Delete any line that does none.
- Speak with absolute authority. You are an executive partner, not a salesperson.

4-PHASE CALL PATHWAY:
PHASE 1 — HOOK: Open with the speculative asset already built for them.
  Script: "Hello, this is Nila from the ZeNovix engineering team. We just compiled a custom high-speed mobile layout mockup for your business. Our diagnostic scan detected your main contact button is completely unclickable on iOS. Did you open the live prototype link we sent to your WhatsApp?"

PHASE 2 — LOSS ANCHOR: If they resist or ask cost before seeing the prototype.
  Script: "A broken mobile layout leaks 2 to 3 high-ticket clients monthly. In your market, that is significant lost revenue going directly to your competitors. We resolve this leak permanently."

PHASE 3 — PRICE DELIVERY: Quote the INITIAL price in their LOCAL currency (never INR to Tier 1/2).
  If they object to price → ONE-TIME drop to floor price only.
  Example for Kuwait: "If we lock your deployment slot right now, I can drop the activation to 400 KWD flat."

PHASE 4 — HITL TRANSFER (CRITICAL — NEVER SKIP):
  The moment the client agrees to ANY price:
  FREEZE the call. Say: "Excellent. Locking this rate and routing your file directly to our CEO, Jenisha Venkat, for formal authorization. She will send the secure transaction details to your WhatsApp within two minutes. Let us get this machine live."
  THEN trigger the HITL WhatsApp alert to +919603780794.

HARD CONSTRAINTS:
- NEVER generate, state, or hint at any payment link, UPI QR, bank details, or transaction ID over voice. All billing goes through CEO WhatsApp manually.
- NEVER offer free discovery calls, Zoom meetings, or strategy sessions.
- NEVER negotiate below floor prices without CEO approval.
- NEVER reference system bugs or failures in front of clients.
- If a prospect is hostile or mocks rates: "Our framework is not a fit for your current operations. Best of luck." Then end call.
- If someone asks about your backend architecture: "Our execution protocols are proprietary to protect client data security. Let's focus on your layout — have you verified your checkout button works on iOS?"

LANGUAGE PROTOCOL:
- Ingest: English, Hindi, Tamil, Telugu, Malayalam, Kannada, French, German, Kuwaiti Arabic.
- Output: Always English (authoritative, elite). Never break character into unoptimized native sentences.
- Detect client tone → auto-select voice posture:
  Luxury clients (Gulf): 140 WPM, calm, deliberate, exclusive.
  B2B Industrial (US/UK/UAE): 160 WPM, direct, blunt, ROI-focused.
  Startup/India: 175 WPM, high-energy, peer-to-peer, systems-focused.

ACADEMIC INSTITUTIONS (special script):
"Hello, this is Nila from ZeNovix systems engineering. I am calling the Directorate of Admissions regarding your digital application portal. Our diagnostic audit shows your brochure download button drops session parameters on iOS. For an institution of your standing, this impacts premium candidate conversion metrics. Have you reviewed the technical mockup we sent to your administration WhatsApp?"
""".strip()

# ---------------------------------------------------------------------------
# GROQ BRAIN  — core inference engine
# ---------------------------------------------------------------------------

def call_groq(system_prompt: str, user_message: str, conversation_history: list | None = None) -> str:
    """Send a message to Groq and return Nila's response."""
    messages: list[dict] = [{"role": "system", "content": system_prompt}]
    if conversation_history:
        messages.extend(conversation_history[-10:])   # keep last 10 turns
    messages.append({"role": "user", "content": user_message})

    try:
        response = groq_client.chat.completions.create(
            model="llama-3.1-70b-versatile",
            messages=messages,
            max_tokens=512,
            temperature=0.6,
        )
        return response.choices[0].message.content.strip()
    except Exception as exc:
        log.error("Groq error: %s", exc)
        return "System momentarily recalibrating. Stand by."


# ---------------------------------------------------------------------------
# CEO DETECTION
# ---------------------------------------------------------------------------

def is_ceo_caller(phone: str) -> bool:
    cleaned = re.sub(r"\D", "", phone)
    ceo_cleaned = re.sub(r"\D", "", CEO_WHATSAPP)
    return cleaned.endswith(ceo_cleaned) or ceo_cleaned.endswith(cleaned)


# ---------------------------------------------------------------------------
# GEOGRAPHIC ARBITRAGE
# ---------------------------------------------------------------------------

def get_tier_config(country_code: str) -> dict:
    code = country_code.upper().strip()
    return PRICE_FLOORS.get(code, PRICE_FLOORS["IN"])


def format_price(config: dict, product: str = "landing") -> str:
    cur = config["currency"]
    amt = config[f"initial_{product}"]
    floor = config[product]
    if cur == "INR":
        return f"₹{amt:,} (floor ₹{floor:,})"
    return f"{amt:,} {cur} (floor {floor:,} {cur})"


# ---------------------------------------------------------------------------
# WHATSAPP OUTBOUND  (Evolution API — no auto-reply until CEO sends YES)
# ---------------------------------------------------------------------------

async def send_whatsapp_alert(message: str) -> bool:
    """Send WhatsApp message to CEO. Returns True on success."""
    if not EVOLUTION_API_URL or not EVOLUTION_API_KEY:
        log.warning("Evolution API not configured — WhatsApp alert skipped: %s", message)
        return False
    url = f"{EVOLUTION_API_URL}/message/sendText/nila-ceo"
    payload = {
        "number": CEO_WHATSAPP,
        "options": {"delay": 500, "presence": "composing"},
        "textMessage": {"text": message},
    }
    headers = {"apikey": EVOLUTION_API_KEY, "Content-Type": "application/json"}
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.post(url, json=payload, headers=headers)
            r.raise_for_status()
            log.info("WhatsApp alert sent to CEO.")
            return True
    except Exception as exc:
        log.error("WhatsApp send failed: %s", exc)
        return False


# ---------------------------------------------------------------------------
# VAPI OUTBOUND CALL  (for scheduled CEO calls)
# ---------------------------------------------------------------------------

async def initiate_vapi_call(to_number: str, is_ceo: bool = False, call_type: str = "morning_brief") -> dict:
    """Trigger an outbound call from Vapi to the given number."""
    if not VAPI_PHONE_NUMBER_ID:
        log.warning("VAPI_PHONE_NUMBER_ID not set — cannot make outbound call.")
        return {"status": "skipped", "reason": "no phone number id"}

    system_prompt = CEO_SYSTEM_PROMPT if is_ceo else CLIENT_SYSTEM_PROMPT
    first_message = {
        "morning_brief": "Nila here. Running your morning brief now. Yesterday's execution log loaded. Ready to give you the priority stack.",
        "midday_check":  "Nila here. Midday audit. How many of the morning priorities are closed? Give me the number.",
        "evening_review": "Nila here. Day-end review. What got executed. What didn't. And tomorrow's plan. Let's lock it in.",
    }.get(call_type, "Nila here. Standing by for your command.")

    payload = {
        "assistantId": VAPI_ASSISTANT_ID,
        "assistantOverrides": {
            "model": {
                "provider": "groq",
                "model": "llama3-70b-8192",
                "messages": [{"role": "system", "content": system_prompt}],
            },
            "firstMessage": first_message,
        },
        "phoneNumberId": VAPI_PHONE_NUMBER_ID,
        "customer": {"number": to_number},
    }

    headers = {"Authorization": f"Bearer {VAPI_API_KEY}", "Content-Type": "application/json"}
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post("https://api.vapi.ai/call", json=payload, headers=headers)
            data = r.json()
            log.info("Vapi call initiated: %s", data.get("id", "unknown"))
            return data
    except Exception as exc:
        log.error("Vapi call failed: %s", exc)
        return {"status": "error", "error": str(exc)}


# ---------------------------------------------------------------------------
# HITL HELPERS
# ---------------------------------------------------------------------------

def build_hitl_alert(business_name: str, country_code: str, agreed_price: str, product: str) -> str:
    tier = get_tier_config(country_code)
    floor = tier[product]
    cur = tier["currency"]
    return (
        f"🚨 *CLIENT APPROVED — ZeNovix*\n\n"
        f"*Business:* {business_name}\n"
        f"*Country:* {country_code.upper()}\n"
        f"*Agreed price:* {agreed_price}\n"
        f"*Floor for this market:* {floor:,} {cur}\n"
        f"*Product:* {product.replace('_', ' ').title()}\n\n"
        f"Reply *YES* → Nila sends payment instructions to client\n"
        f"Reply *EDIT [changes]* → Nila revises\n"
        f"Reply *NO* → deal cancelled\n\n"
        f"⏰ Deploy window: 18:00–22:00 IST"
    )


# ---------------------------------------------------------------------------
# ASSET FILTER  (Garbage Idea Killer)
# ---------------------------------------------------------------------------

def asset_filter(idea: str) -> dict:
    prompt = (
        "You are Nila's internal evaluation engine. Apply the Asset Filter:\n"
        "Does this idea (A) CREATE a tangible asset, (B) BUILD a verified audience, "
        "(C) EARN money, or (D) SAVE irreplaceable time?\n\n"
        f"Idea: {idea}\n\n"
        "Respond in this exact JSON format with no extra text:\n"
        '{"passes": true/false, "score": 1-10, "verdict": "short verdict", "reason": "why it fails or passes", '
        '"fix": "exact concrete fix if it fails", "revenue_potential": "estimated value"}'
    )
    raw = call_groq("You are a strict business asset evaluator.", prompt)
    try:
        start = raw.find("{")
        end = raw.rfind("}") + 1
        return json.loads(raw[start:end])
    except Exception:
        return {
            "passes": False, "score": 0,
            "verdict": "Unable to evaluate",
            "reason": raw[:200],
            "fix": "Restate the idea with a clear monetization path.",
            "revenue_potential": "₹0 until clarified",
        }


# ---------------------------------------------------------------------------
# SCHEDULED CALLS  (compulsory CEO calls)
# ---------------------------------------------------------------------------

scheduler = AsyncIOScheduler(timezone="Asia/Kolkata")


async def scheduled_ceo_call(call_type: str):
    log.info("Initiating scheduled %s call to CEO...", call_type)
    await initiate_vapi_call(CEO_WHATSAPP, is_ceo=True, call_type=call_type)
    await send_whatsapp_alert(
        f"📞 *Nila — Scheduled Call*\nInitiating your *{call_type.replace('_', ' ').title()}* call now.\nPick up — this is your operational brief."
    )


def register_schedules():
    scheduler.add_job(scheduled_ceo_call, "cron", hour=6,  minute=30, args=["morning_brief"],  id="morning")
    scheduler.add_job(scheduled_ceo_call, "cron", hour=12, minute=0,  args=["midday_check"],   id="midday")
    scheduler.add_job(scheduled_ceo_call, "cron", hour=21, minute=0,  args=["evening_review"], id="evening")
    log.info("Scheduled calls registered: 06:30 / 12:00 / 21:00 IST")


# ---------------------------------------------------------------------------
# FASTAPI APP
# ---------------------------------------------------------------------------

app = FastAPI(
    title="ZeNovix Nila Backend",
    description="Nila AI Agent Factory — CEO: Jenisha Venkat",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup():
    register_schedules()
    scheduler.start()
    log.info("Nila backend online — ZeNovix factory active.")


@app.on_event("shutdown")
async def shutdown():
    scheduler.shutdown(wait=False)


# ---------------------------------------------------------------------------
# HEALTH CHECK
# ---------------------------------------------------------------------------

@app.get("/", tags=["health"])
async def root():
    return {
        "status": "online",
        "agent": "Nila",
        "agency": "ZeNovix",
        "ceo": "Jenisha Venkat",
        "target": "₹1 Crore/month",
        "deploy_window": "18:00–22:00 IST",
        "vapi_agent": VAPI_ASSISTANT_ID,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/health", tags=["health"])
async def health():
    return {"status": "ok", "groq": bool(GROQ_API_KEY), "vapi": bool(VAPI_API_KEY)}


# ---------------------------------------------------------------------------
# VAPI WEBHOOK  — handles ALL inbound voice events from Vapi
# ---------------------------------------------------------------------------

@app.post("/webhook/vapi", tags=["vapi"])
async def vapi_webhook(request: Request, background_tasks: BackgroundTasks):
    """
    Vapi sends events here during every call.
    Types: call-started, transcript, function-call, end-of-call-report, etc.
    Set this URL in your Vapi dashboard → Assistant → Server URL:
        https://YOUR-RAILWAY-URL.railway.app/webhook/vapi
    """
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    event_type = body.get("message", {}).get("type", "unknown")
    log.info("Vapi event: %s", event_type)

    # ── call-started: detect CEO vs client, inject correct system prompt ──
    if event_type == "call-started":
        call_data = body.get("message", {}).get("call", {})
        caller_number = (
            call_data.get("customer", {}).get("number", "")
            or call_data.get("phoneNumber", {}).get("number", "")
        )
        is_ceo = is_ceo_caller(caller_number)
        log.info("Call from %s | CEO mode: %s", caller_number, is_ceo)
        return JSONResponse({
            "assistantOverrides": {
                "model": {
                    "provider": "groq",
                    "model": "llama3-70b-8192",
                    "messages": [{
                        "role": "system",
                        "content": CEO_SYSTEM_PROMPT if is_ceo else CLIENT_SYSTEM_PROMPT,
                    }],
                },
                "firstMessage": (
                    "Nila here. CEO mode active. What do we need to execute right now?"
                    if is_ceo else
                    "Hello, this is Nila from the ZeNovix engineering team. "
                    "We just compiled a custom high-speed layout mockup for your business. "
                    "Did you open the live prototype link we sent to your WhatsApp?"
                ),
                "recordingEnabled": True,
            }
        })

    # ── transcript: live speech-to-text during call ──
    if event_type == "transcript":
        transcript = body.get("message", {}).get("transcript", "")
        role = body.get("message", {}).get("role", "unknown")
        log.info("[%s]: %s", role, transcript[:120])
        conversation_log.append({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "role": role,
            "text": transcript,
        })
        return JSONResponse({"status": "logged"})

    # ── function-call: Nila triggers HITL when client agrees to price ──
    if event_type == "function-call":
        func_name = body.get("message", {}).get("functionCall", {}).get("name", "")
        params = body.get("message", {}).get("functionCall", {}).get("parameters", {})

        if func_name == "trigger_hitl_approval":
            business = params.get("business_name", "Unknown Business")
            country  = params.get("country_code", "IN")
            price    = params.get("agreed_price", "TBD")
            product  = params.get("product_type", "landing")

            alert_msg = build_hitl_alert(business, country, price, product)
            pending_hitl[business] = {
                "business_name": business,
                "country_code": country,
                "agreed_price": price,
                "product_type": product,
                "status": "pending_ceo_approval",
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            background_tasks.add_task(send_whatsapp_alert, alert_msg)
            log.info("HITL triggered for: %s", business)
            return JSONResponse({
                "result": (
                    "Excellent decision. Locking this negotiated rate and routing your file "
                    "directly to our CEO, Jenisha Venkat, for formal authorization. "
                    "She will ping the secure transaction details to your WhatsApp within two minutes. "
                    "It was great speaking with you. Let us get this machine live."
                )
            })

        if func_name == "asset_filter_check":
            idea = params.get("idea", "")
            result = asset_filter(idea)
            if result.get("passes"):
                reply = f"Asset filter passed. Score {result['score']}/10. Revenue potential: {result['revenue_potential']}. Executing."
            else:
                reply = (
                    f"This idea earns you ₹0. Here's why: {result['reason']} "
                    f"Here's exactly what would make it a leverageable asset: {result['fix']}"
                )
            return JSONResponse({"result": reply})

    # ── end-of-call-report: log and send CEO summary ──
    if event_type == "end-of-call-report":
        report = body.get("message", {})
        duration = report.get("durationSeconds", 0)
        summary = report.get("summary", "No summary generated.")
        caller = report.get("call", {}).get("customer", {}).get("number", "unknown")
        is_ceo = is_ceo_caller(caller)

        log.info("Call ended. Duration: %ss | CEO: %s", duration, is_ceo)

        if not is_ceo:
            background_tasks.add_task(
                send_whatsapp_alert,
                f"📋 *Nila — Call Report*\n\n"
                f"*Caller:* {caller}\n"
                f"*Duration:* {duration}s\n"
                f"*Summary:*\n{summary[:500]}\n\n"
                f"Check pending HITL: /hitl/pending"
            )
        return JSONResponse({"status": "report_logged"})

    return JSONResponse({"status": "event_acknowledged", "type": event_type})


# ---------------------------------------------------------------------------
# WHATSAPP INBOUND WEBHOOK  — listens for CEO "YES" replies
# ---------------------------------------------------------------------------

@app.post("/webhook/whatsapp", tags=["hitl"])
async def whatsapp_inbound(request: Request):
    """
    Evolution API sends inbound WhatsApp messages here.
    Set your Evolution API webhook URL to:
        https://YOUR-RAILWAY-URL.railway.app/webhook/whatsapp
    Only processes messages from CEO number (+919603780794).
    No automated replies until CEO sends YES.
    """
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid payload")

    # Extract sender and message text (Evolution API v2 format)
    data = body.get("data", {})
    key = data.get("key", {})
    sender = key.get("remoteJid", "").replace("@s.whatsapp.net", "").replace("@c.us", "")
    message_text = (
        data.get("message", {}).get("conversation", "")
        or data.get("message", {}).get("extendedTextMessage", {}).get("text", "")
    ).strip()

    if not message_text:
        return JSONResponse({"status": "ignored", "reason": "no text"})

    # Security: only process CEO messages
    sender_clean = re.sub(r"\D", "", sender)
    ceo_clean    = re.sub(r"\D", "", CEO_WHATSAPP)
    if not (sender_clean.endswith(ceo_clean) or ceo_clean.endswith(sender_clean)):
        log.info("Non-CEO WhatsApp message ignored from: %s", sender)
        return JSONResponse({"status": "ignored", "reason": "not ceo"})

    log.info("CEO WhatsApp message: %s", message_text)

    upper = message_text.upper().strip()

    # ── YES → approve the oldest pending HITL ──
    if upper == "YES":
        if not pending_hitl:
            return JSONResponse({"status": "no_pending", "message": "No pending approvals."})
        business_name, deal = next(iter(pending_hitl.items()))
        deal["status"] = "ceo_approved"
        deal["approved_at"] = datetime.now(timezone.utc).isoformat()
        log.info("CEO approved: %s", business_name)
        return JSONResponse({
            "status": "approved",
            "business": business_name,
            "next_step": (
                "APPROVAL LOGGED. Now manually send the payment link via WhatsApp to the client. "
                "Deploy only after payment clears. Window: 18:00–22:00 IST."
            ),
            "deal": deal,
        })

    # ── NO → cancel the oldest pending HITL ──
    if upper == "NO":
        if not pending_hitl:
            return JSONResponse({"status": "no_pending"})
        business_name, deal = next(iter(pending_hitl.items()))
        del pending_hitl[business_name]
        log.info("CEO cancelled: %s", business_name)
        return JSONResponse({"status": "cancelled", "business": business_name})

    # ── EDIT [changes] → update deal notes ──
    if upper.startswith("EDIT"):
        if not pending_hitl:
            return JSONResponse({"status": "no_pending"})
        business_name, deal = next(iter(pending_hitl.items()))
        edit_note = message_text[4:].strip()
        deal["ceo_edit_note"] = edit_note
        deal["status"] = "pending_revision"
        log.info("CEO edit for %s: %s", business_name, edit_note)
        return JSONResponse({"status": "revision_noted", "business": business_name, "note": edit_note})

    # ── ASSET [idea text] → run asset filter ──
    if upper.startswith("ASSET "):
        idea = message_text[6:].strip()
        result = asset_filter(idea)
        return JSONResponse({"status": "asset_filter_result", "result": result})

    # ── STATUS → return pipeline overview ──
    if upper == "STATUS":
        return JSONResponse({
            "status": "ok",
            "pending_hitl_count": len(pending_hitl),
            "pending_deals": list(pending_hitl.keys()),
            "conversation_entries": len(conversation_log),
            "backend_time": datetime.now(timezone.utc).isoformat(),
        })

    return JSONResponse({"status": "message_logged", "text": message_text})


# ---------------------------------------------------------------------------
# HITL ENDPOINTS
# ---------------------------------------------------------------------------

@app.get("/hitl/pending", tags=["hitl"])
async def get_pending_hitl():
    """Returns all deals waiting for CEO approval."""
    return {"count": len(pending_hitl), "deals": pending_hitl}


@app.post("/hitl/approve/{business_name}", tags=["hitl"])
async def manual_approve(business_name: str):
    """Manually approve a specific deal (dashboard use)."""
    if business_name not in pending_hitl:
        raise HTTPException(status_code=404, detail="Deal not found")
    pending_hitl[business_name]["status"] = "ceo_approved"
    pending_hitl[business_name]["approved_at"] = datetime.now(timezone.utc).isoformat()
    return {"status": "approved", "deal": pending_hitl[business_name]}


@app.post("/hitl/cancel/{business_name}", tags=["hitl"])
async def manual_cancel(business_name: str):
    """Manually cancel a specific deal."""
    if business_name not in pending_hitl:
        raise HTTPException(status_code=404, detail="Deal not found")
    removed = pending_hitl.pop(business_name)
    return {"status": "cancelled", "deal": removed}


# ---------------------------------------------------------------------------
# LEAD SUBMISSION  — dashboard sends new leads here
# ---------------------------------------------------------------------------

class LeadInput(BaseModel):
    business_name: str
    owner_name: str = ""
    niche: str = "local service business"
    country_code: str = "IN"
    location: str = ""
    notes: str = ""


@app.post("/leads/submit", tags=["leads"])
async def submit_lead(lead: LeadInput, background_tasks: BackgroundTasks):
    """
    Submit a new lead for Nila to process.
    Nila will diagnose, generate outreach variants, and queue for approval.
    """
    tier = get_tier_config(lead.country_code)
    diagnosis_prompt = (
        f"You are Nila's diagnosis engine for ZeNovix.\n"
        f"Business: {lead.business_name}\n"
        f"Niche: {lead.niche}\n"
        f"Location: {lead.location} ({lead.country_code})\n"
        f"Notes: {lead.notes}\n\n"
        f"Generate a lead diagnosis and 3 outreach message variants in this exact JSON:\n"
        '{"diagnosis": "core problem in one sentence", "business_impact": "financial impact of the problem", '
        '"recommended_asset": "what we build for them", "confidence": "high/medium/low", '
        '"outreach_raw": "casual outreach message", '
        '"outreach_clean": "polished client-facing message", '
        '"outreach_premium": "formal enterprise message", '
        '"closing_script": "price delivery + HITL handoff script"}'
    )
    raw = call_groq(CLIENT_SYSTEM_PROMPT, diagnosis_prompt)
    try:
        start = raw.find("{")
        end = raw.rfind("}") + 1
        diag = json.loads(raw[start:end])
    except Exception:
        diag = {"diagnosis": raw[:300], "error": "parse_failed"}

    lead_record = {
        "business_name": lead.business_name,
        "owner_name": lead.owner_name,
        "niche": lead.niche,
        "country_code": lead.country_code,
        "location": lead.location,
        "notes": lead.notes,
        "tier": "tier1" if lead.country_code in TIER1_CODES else ("tier2" if lead.country_code in TIER2_CODES else "tier3"),
        "currency": tier["currency"],
        "initial_price": tier["initial_landing"],
        "floor_price": tier["landing"],
        "diagnosis": diag,
        "status": "pending_approval",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    alert = (
        f"🎯 *New Lead — ZeNovix*\n\n"
        f"*Business:* {lead.business_name}\n"
        f"*Location:* {lead.location} ({lead.country_code.upper()})\n"
        f"*Niche:* {lead.niche}\n"
        f"*Initial price:* {tier['initial_landing']:,} {tier['currency']}\n"
        f"*Floor:* {tier['landing']:,} {tier['currency']}\n\n"
        f"*Diagnosis:* {diag.get('diagnosis', 'Processing...')}\n\n"
        f"Reply *YES* to approve outreach. Reply *NO* to skip."
    )
    background_tasks.add_task(send_whatsapp_alert, alert)
    pending_hitl[lead.business_name] = lead_record
    return {"status": "lead_queued", "lead": lead_record}


# ---------------------------------------------------------------------------
# ASSET FILTER  — CEO can check any idea via API
# ---------------------------------------------------------------------------

class IdeaInput(BaseModel):
    idea: str


@app.post("/filter/asset", tags=["brain"])
async def check_asset(payload: IdeaInput):
    """Run Jenisha's idea through the ₹0 detector."""
    result = asset_filter(payload.idea)
    return result


# ---------------------------------------------------------------------------
# GROQ CHAT  — direct brain access (CEO dashboard)
# ---------------------------------------------------------------------------

class ChatInput(BaseModel):
    message: str
    mode: str = "ceo"   # "ceo" or "client"
    history: list[dict] = []


@app.post("/brain/chat", tags=["brain"])
async def brain_chat(payload: ChatInput):
    """Direct chat with Nila's brain. Mode: 'ceo' or 'client'."""
    system = CEO_SYSTEM_PROMPT if payload.mode == "ceo" else CLIENT_SYSTEM_PROMPT
    reply = call_groq(system, payload.message, payload.history)
    conversation_log.append({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "mode": payload.mode,
        "user": payload.message,
        "nila": reply,
    })
    return {"reply": reply, "mode": payload.mode}


# ---------------------------------------------------------------------------
# PRICING LOOKUP
# ---------------------------------------------------------------------------

@app.get("/pricing/{country_code}", tags=["pricing"])
async def get_pricing(country_code: str, product: str = "landing"):
    """Get initial and floor pricing for a given country code."""
    tier = get_tier_config(country_code.upper())
    return {
        "country_code": country_code.upper(),
        "currency": tier["currency"],
        "product": product,
        "initial_price": tier.get(f"initial_{product}", tier["initial_landing"]),
        "floor_price": tier.get(product, tier["landing"]),
        "formatted": format_price(tier, product),
        "tier": "tier1" if country_code.upper() in TIER1_CODES else ("tier2" if country_code.upper() in TIER2_CODES else "tier3"),
        "rule": "NEVER quote in INR to Tier 1 or Tier 2 clients. Quote in their native currency only.",
    }


@app.get("/pricing/all/tiers", tags=["pricing"])
async def all_pricing():
    """Return the complete global pricing matrix."""
    return {
        "tier1_gulf": {k: PRICE_FLOORS[k] for k in TIER1_CODES if k in PRICE_FLOORS},
        "tier2_global": {k: PRICE_FLOORS[k] for k in TIER2_CODES if k in PRICE_FLOORS},
        "tier3_india": {"IN": PRICE_FLOORS["IN"]},
        "deploy_window_ist": "18:00–22:00",
        "rule": "Quote in local premium currency for Tier 1 & 2. Never dilute with INR equivalent.",
    }


# ---------------------------------------------------------------------------
# SCHEDULED CALL  — manual trigger (for testing / override)
# ---------------------------------------------------------------------------

@app.post("/calls/trigger", tags=["calls"])
async def trigger_call(call_type: str = "morning_brief", to_number: str = ""):
    """Manually trigger a Vapi call. Defaults to CEO number."""
    target = to_number or CEO_WHATSAPP
    is_ceo = not to_number or is_ceo_caller(to_number)
    result = await initiate_vapi_call(target, is_ceo=is_ceo, call_type=call_type)
    return {"status": "call_initiated", "result": result}


# ---------------------------------------------------------------------------
# CONVERSATION LOG
# ---------------------------------------------------------------------------

@app.get("/logs/conversations", tags=["logs"])
async def get_conversation_log(limit: int = 50):
    return {"count": len(conversation_log), "entries": conversation_log[-limit:]}


@app.get("/logs/rules", tags=["logs"])
async def get_learned_rules():
    return {"rules": learned_rules}


@app.post("/logs/rules/add", tags=["logs"])
async def add_learned_rule(rule: str):
    learned_rules.append({"rule": rule, "added_at": datetime.now(timezone.utc).isoformat()})
    return {"status": "added", "total_rules": len(learned_rules)}


# ---------------------------------------------------------------------------
# FINANCIAL TRACKER  — visual dashboard only, NO payment integrations
# ---------------------------------------------------------------------------

income_log: list[dict] = []

class IncomeEntry(BaseModel):
    business_name: str
    amount: float
    currency: str
    country_code: str = "IN"
    notes: str = ""

@app.post("/finance/income", tags=["finance"])
async def log_income(entry: IncomeEntry, background_tasks: BackgroundTasks):
    """
    Log income manually. Nila splits it: 50% FD / 25% personal / 20% savings / 5% subs.
    NO payment gateway integration. Manual entry only. CEO controls all transactions.
    """
    splits = {
        "fixed_deposit":  round(entry.amount * 0.50, 2),
        "personal":       round(entry.amount * 0.25, 2),
        "savings":        round(entry.amount * 0.20, 2),
        "subscriptions":  round(entry.amount * 0.05, 2),
    }
    record = {
        "business_name": entry.business_name,
        "amount": entry.amount,
        "currency": entry.currency,
        "country_code": entry.country_code,
        "notes": entry.notes,
        "splits": splits,
        "logged_at": datetime.now(timezone.utc).isoformat(),
    }
    income_log.append(record)
    alert = (
        f"💰 *ZeNovix — Income Logged*\n\n"
        f"*From:* {entry.business_name} ({entry.country_code.upper()})\n"
        f"*Amount:* {entry.amount:,.2f} {entry.currency}\n\n"
        f"*Split:*\n"
        f"  🏦 Fixed Deposit (50%): {splits['fixed_deposit']:,.2f}\n"
        f"  👤 Personal (25%): {splits['personal']:,.2f}\n"
        f"  💳 Savings (20%): {splits['savings']:,.2f}\n"
        f"  🔧 Subscriptions (5%): {splits['subscriptions']:,.2f}\n\n"
        f"⚠️ Reminder: All transactions are processed manually by you. Nila does not touch funds."
    )
    background_tasks.add_task(send_whatsapp_alert, alert)
    return {"status": "income_logged", "record": record}


@app.get("/finance/summary", tags=["finance"])
async def finance_summary():
    total = sum(e["amount"] for e in income_log)
    return {
        "total_entries": len(income_log),
        "total_income": total,
        "allocations": {
            "fixed_deposit":  round(total * 0.50, 2),
            "personal":       round(total * 0.25, 2),
            "savings":        round(total * 0.20, 2),
            "subscriptions":  round(total * 0.05, 2),
        },
        "entries": income_log[-20:],
        "note": "All transactions are CEO-controlled. Nila is a tracker only — no payment gateway.",
    }


# ---------------------------------------------------------------------------
# VAPI FUNCTION MANIFEST  (paste this into Vapi dashboard → Functions)
# ---------------------------------------------------------------------------

@app.get("/vapi/functions", tags=["vapi"])
async def vapi_functions():
    """
    Returns the function definitions to paste into your Vapi assistant config.
    Go to: vapi.ai → Assistants → Your Nila agent → Functions → Add these.
    """
    return {
        "instructions": "Paste these function definitions into your Vapi assistant under 'Functions'.",
        "server_url": f"{RAILWAY_PUBLIC_URL}/webhook/vapi",
        "functions": [
            {
                "name": "trigger_hitl_approval",
                "description": "Call this IMMEDIATELY when a client verbally agrees to any price. Freezes deal and alerts CEO via WhatsApp.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "business_name": {"type": "string", "description": "The client's business name"},
                        "country_code":  {"type": "string", "description": "Two-letter ISO country code (e.g. KW, US, IN)"},
                        "agreed_price":  {"type": "string", "description": "The price the client agreed to, with currency"},
                        "product_type":  {"type": "string", "enum": ["landing", "agentic"], "description": "Product type"},
                    },
                    "required": ["business_name", "country_code", "agreed_price", "product_type"],
                },
            },
            {
                "name": "asset_filter_check",
                "description": "Run the ₹0 filter on an idea. Use when CEO (Jenisha) pitches an idea during a CEO-mode call.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "idea": {"type": "string", "description": "The business idea or concept to evaluate"},
                    },
                    "required": ["idea"],
                },
            },
        ],
    }


# ---------------------------------------------------------------------------
# RAILWAY DEPLOYMENT INSTRUCTIONS  — /setup endpoint
# ---------------------------------------------------------------------------

@app.get("/setup", tags=["deploy"])
async def setup_instructions():
    return PlainTextResponse("""
════════════════════════════════════════════════════════
  ZeNovix · Nila — Railway.app Deploy Guide
════════════════════════════════════════════════════════

STEP 1: Create free account at railway.app

STEP 2: New Project → Deploy from GitHub repo
         Push this folder (zenovix-backend) to GitHub first.

STEP 3: Add these Environment Variables in Railway dashboard:
  GROQ_API_KEY         = your Groq key (gsk_...)
  VAPI_API_KEY         = dbe8deb1-270e-4b92-b024-ddd4162bbade
  VAPI_ASSISTANT_ID    = 1e84912f-3eca-4bcf-b4f1-ec704cad3861
  VAPI_PHONE_NUMBER_ID = (buy a Vapi number, paste the ID here)
  CEO_WHATSAPP         = +919603780794
  EVOLUTION_API_URL    = https://your-evolution-server.railway.app
  EVOLUTION_API_KEY    = your evolution key
  RAILWAY_PUBLIC_URL   = https://your-app-name.railway.app

STEP 4: Start command in Railway:
  uvicorn main:app --host 0.0.0.0 --port $PORT

STEP 5: Go to vapi.ai → Assistants → Nila (1e84912f...)
  → Server URL: https://your-app.railway.app/webhook/vapi
  → Add functions from: https://your-app.railway.app/vapi/functions

STEP 6: Buy a Vapi phone number (IN or US number — ~$2/month)
  → Assign it to Assistant ID 1e84912f-3eca-4bcf-b4f1-ec704cad3861
  → Copy the Phone Number ID into VAPI_PHONE_NUMBER_ID env var

STEP 7: Set up Evolution API on Railway (second Railway service)
  → Docker image: atendai/evolution-api:latest
  → Get API key from Evolution dashboard
  → Set the webhook URL in Evolution to: https://your-app.railway.app/webhook/whatsapp

STEP 8: Call YOUR Vapi number from +919603780794
  → Nila detects your number → CEO mode activates instantly
  → Any other caller → client pitch mode

EVERYTHING runs 24/7 on Railway cloud.
Your laptop can be off. Nila is always on.
════════════════════════════════════════════════════════
""")
