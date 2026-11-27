"""
agent.py
--------
The conversational "brain" of the assistant.

Two modes:
  1. LLM mode   - if a free GROQ_API_KEY is set, a Llama model understands
                  natural speech and writes friendly replies.
  2. Rule mode  - no key needed. Keyword/regex rules pull out city, budget,
                  bedrooms, etc. The app always works, even offline.

The *code* (not the LLM) decides which question comes next and when the
conversation is finished, so the flow is always predictable.
"""

import json
import os
import re

from database import CITIES, PROPERTY_TYPES

REQUIRED = ["city", "property_type", "bedrooms", "budget"]

CITY_ALIASES = {
    "bengaluru": "Bangalore", "bangalore": "Bangalore", "blr": "Bangalore",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "pune": "Pune", "poona": "Pune",
    "delhi": "Delhi", "new delhi": "Delhi",
    "hyderabad": "Hyderabad", "secunderabad": "Hyderabad",
}
WORD_NUM = {"one": 1, "single": 1, "two": 2, "double": 2, "three": 3,
            "four": 4, "five": 5}
NEGATIVE = re.compile(r"\b(no|nope|nothing|none|that'?s (it|all)|no other|"
                      r"doesn'?t matter|don'?t care|anything is fine|all good)\b")

AGENT_NAME = "Riya"


# ------------------------------------------------------------ API key lookup
def _get_secret(name, default=None):
    """Read a value from env vars or Streamlit secrets (whichever exists)."""
    if os.getenv(name):
        return os.getenv(name)
    try:
        import streamlit as st
        return st.secrets.get(name, default)
    except Exception:
        return default


def get_llm():
    key = _get_secret("GROQ_API_KEY")
    if not key:
        return None, None
    try:
        from groq import Groq
        return Groq(api_key=key), _get_secret("GROQ_MODEL", "llama-3.3-70b-versatile")
    except Exception:
        return None, None


def llm_enabled():
    return get_llm()[0] is not None


# ------------------------------------------------------------ rule extraction
def parse_budget(text):
    t = text.lower().replace(",", "").replace("₹", " ")
    best = None
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(k\b|thousand|lakhs|lakh|lacs|lac)?", t):
        num, suf = float(m.group(1)), m.group(2)
        after = t[m.end():m.end() + 10]
        if re.match(r"\s*(bhk|bed|br\b|room|bath|sq|year|day|month)", after) and not suf:
            continue
        if suf in ("k", "thousand"):
            num *= 1_000
        elif suf:
            num *= 100_000
        if num >= 1000:
            best = int(num)
    return best


def parse_bedrooms(text):
    t = text.lower()
    m = re.search(r"\b(\d|one|two|three|four|five|single|double)\s*-?\s*"
                  r"(bhk|bed|beds|bedroom|bedrooms|br|rk)\b", t)
    if m:
        v = m.group(1)
        return int(v) if v.isdigit() else WORD_NUM[v]
    # answer to "how many bedrooms?" can be just "2" or "two"
    m = re.fullmatch(r"\s*(\d|one|two|three|four|five)\s*\.?\s*", t)
    if m:
        v = m.group(1)
        return int(v) if v.isdigit() else WORD_NUM[v]
    return None


def parse_type(text):
    t = text.lower()
    if "studio" in t or re.search(r"\b1\s*rk\b", t):
        return "studio"
    # speech recognisers often hear "PG" as "PC", "P G" or "pee gee"
    if re.search(r"\b(pg|p\.?\s?g\.?|pc|p\.c\.|pee gee|paying guest|hostel|co-?living)\b", t):
        return "pg"
    if "villa" in t:
        return "villa"
    if re.search(r"\b(independent house|house|bungalow|row house|home)\b", t):
        return "house"
    if re.search(r"\b(apartment|flat|bhk|condo)\b", t):
        return "apartment"
    return None


def extract_rules(text, prefs):
    t = text.lower()
    found = {}

    for alias, city in CITY_ALIASES.items():
        if re.search(rf"\b{alias}\b", t):
            found["city"] = city
            break

    search_cities = [found.get("city") or prefs.get("city")] if (found.get("city") or prefs.get("city")) else list(CITIES)
    for c in search_cities:
        for area in CITIES.get(c, []):
            if area.lower() in t:
                found["area"] = area
                found.setdefault("city", c)
    if re.search(r"\b(any ?where|any area|any locality)\b", t):
        found["area"] = "any"

    ptype = parse_type(t)
    if ptype:
        found["property_type"] = ptype
    beds = parse_bedrooms(t)
    if beds:
        found["bedrooms"] = beds
    budget = parse_budget(t)
    if budget:
        found["budget"] = budget

    if re.search(r"\bsemi", t):
        found["furnishing"] = "semi-furnished"
    elif re.search(r"\b(unfurnished|not furnished|without furniture|empty)\b", t):
        found["furnishing"] = "unfurnished"
    elif "furnished" in t or "furniture" in t:
        found["furnishing"] = "furnished"

    if re.search(r"\b(pet|pets|dog|dogs|cat|cats)\b", t) and not re.search(r"\bno (pet|pets|dog|cat)", t):
        found["pets"] = True
    if re.search(r"\b(parking|car|bike|garage)\b", t) and not re.search(r"\bno (parking|car)", t):
        found["parking"] = True
    return found


# ------------------------------------------------------------ LLM extraction
def extract_llm(text, prefs, history):
    client, model = get_llm()
    if client is None:
        return None
    system = f"""You are {AGENT_NAME}, a warm, concise rental assistant talking by VOICE.
Your job: collect the user's rental preferences.
Known preferences so far: {json.dumps(prefs)}
Valid cities: {list(CITIES)}. Valid property_type values: {PROPERTY_TYPES}.
Read the user's latest message and return ONLY a JSON object:
{{
  "preferences": {{ only keys you learned from the LATEST message, from:
     "city" (one of the valid cities), "area" (locality name or "any"),
     "budget" (max monthly rent in INR as integer), "property_type",
     "bedrooms" (integer), "furnishing" ("furnished"|"semi-furnished"|"unfurnished"|"any"),
     "pets" (true/false), "parking" (true/false) }},
  "reply": "1-2 short spoken sentences. Acknowledge what they said, then ask for the
            next missing item among city, property type, bedrooms, budget.
            No markdown, no emojis, no lists."
}}
Convert '25k' to 25000 and '1.2 lakh' to 120000. Studios and PGs have 1 bedroom."""
    messages = [{"role": "system", "content": system}]
    for m in history[-8:]:
        messages.append({"role": m["role"], "content": m["content"]})
    messages.append({"role": "user", "content": text})
    try:
        resp = client.chat.completions.create(
            model=model, messages=messages, temperature=0.3,
            response_format={"type": "json_object"}, max_tokens=300)
        data = json.loads(resp.choices[0].message.content)
        return clean_prefs(data.get("preferences") or {}), (data.get("reply") or "").strip()
    except Exception as e:  # network error, bad key, bad JSON...
        print("LLM error, falling back to rules:", e)
        return None


def clean_prefs(raw):
    """Validate values coming from the LLM so bad data never reaches the DB."""
    out = {}
    city = raw.get("city")
    if isinstance(city, str):
        city = CITY_ALIASES.get(city.lower().strip(), city.title().strip())
        if city in CITIES:
            out["city"] = city
    if isinstance(raw.get("area"), str) and raw["area"].strip():
        out["area"] = raw["area"].strip()
    for k in ("budget", "bedrooms"):
        try:
            v = int(float(raw[k]))
            if (k == "budget" and v >= 1000) or (k == "bedrooms" and 1 <= v <= 10):
                out[k] = v
        except (KeyError, TypeError, ValueError):
            pass
    if raw.get("property_type") in PROPERTY_TYPES:
        out["property_type"] = raw["property_type"]
    if raw.get("furnishing") in ("furnished", "semi-furnished", "unfurnished", "any"):
        out["furnishing"] = raw["furnishing"]
    for k in ("pets", "parking"):
        if isinstance(raw.get(k), bool):
            out[k] = raw[k]
    return out


# ------------------------------------------------------------ conversation
QUESTIONS = {
    "city": "Which city would you like to rent in? I have listings in "
            "Bangalore, Mumbai, Pune, Delhi and Hyderabad.",
    "property_type": "What kind of place are you looking for: an apartment, "
                     "an independent house, a villa, a studio, or a PG?",
    "bedrooms": "How many bedrooms do you need?",
    "budget": "What is your maximum monthly budget, in rupees?",
}
EXTRAS_QUESTION = ("Got it. Anything else that matters to you, like a specific "
                   "locality, furnished or unfurnished, parking, or pet friendly? "
                   "You can also say no.")


def greeting(name, prefs):
    first = (name or "there").split()[0]
    missing = missing_fields(prefs)
    q = QUESTIONS[missing[0]] if missing else EXTRAS_QUESTION
    city_note = f" I see you're looking in {prefs['city']}." if prefs.get("city") else ""
    return f"Hi {first}, I'm {AGENT_NAME}, your rental assistant.{city_note} {q}"


def missing_fields(prefs):
    return [f for f in REQUIRED if not prefs.get(f)]


def describe(prefs):
    ptype = prefs.get("property_type", "place")
    label = {"apartment": "apartment", "house": "independent house", "villa": "villa",
             "studio": "studio", "pg": "PG"}.get(ptype, ptype)
    beds = f"{prefs['bedrooms']} BHK " if prefs.get("bedrooms") and ptype not in ("studio", "pg") else ""
    area = f" around {prefs['area']}" if prefs.get("area") and prefs["area"] != "any" else ""
    budget = f" under ₹{prefs['budget']:,}" if prefs.get("budget") else ""
    return f"a {beds}{label} in {prefs.get('city', 'your city')}{area}{budget}"


def process_message(text, prefs, history, state):
    """
    text    : what the user just said
    prefs   : dict of preferences collected so far (updated in place)
    history : list of {"role", "content"} messages
    state   : dict with flag "asked_extras"
    returns : (reply_text, is_done)
    """
    asked_extras_before = state.get("asked_extras", False)
    llm_reply = ""
    result = extract_llm(text, prefs, history)
    if result:
        updates, llm_reply = result
        # rules catch things the LLM sometimes misses (cheap safety net)
        for k, v in extract_rules(text, prefs).items():
            updates.setdefault(k, v)
    else:
        updates = extract_rules(text, prefs)

    prefs.update(updates)
    if prefs.get("property_type") in ("studio", "pg"):
        prefs["bedrooms"] = 1

    missing = missing_fields(prefs)
    if missing:
        if llm_reply:
            return llm_reply, False
        ack = "Thanks. " if updates else "Sorry, I didn't quite catch that. "
        return ack + QUESTIONS[missing[0]], False

    extras_given = any(k in updates for k in ("furnishing", "pets", "parking", "area"))
    if not asked_extras_before and not extras_given:
        state["asked_extras"] = True
        return EXTRAS_QUESTION, False

    return (f"Perfect. I'll look for {describe(prefs)}. "
            "Your matches are ready, tap See my recommendations."), True


# ------------------------------------------------------------ property chatbot
def owner_card(p):
    digits = re.sub(r"\D", "", p["owner_phone"])
    return (
        f"🎉 **Great choice!** Here are the details for **{p['title']}**.\n\n"
        f"**Owner contact**\n"
        f"- 👤 {p['owner_name']}\n"
        f"- 📞 {p['owner_phone']}  ·  [Chat on WhatsApp](https://wa.me/{digits})\n"
        f"- ✉️ [{p['owner_email']}](mailto:{p['owner_email']})\n\n"
        f"**Property details**\n"
        f"- 📍 {p['address']}\n"
        f"- 💰 Rent ₹{p['rent']:,}/month · Deposit ₹{p['deposit']:,}\n"
        f"- 🛏️ {p['bedrooms']} bed · 🛁 {p['bathrooms']} bath · {p['size_sqft']} sq ft · {p['furnishing'].title()}\n"
        f"- 🗓️ Available from {p['available_from']}\n"
        f"- ✨ {p['amenities']}\n\n"
        "Ask me anything else about this property, like the deposit, parking or how to book a visit."
    )


def property_chat(question, p, history):
    client, model = get_llm()
    if client:
        try:
            system = (f"You are {AGENT_NAME}, a helpful rental assistant. Answer ONLY using this "
                      f"property's data. If unknown, suggest asking the owner. Be brief.\n"
                      f"Property: {json.dumps(p)}")
            msgs = [{"role": "system", "content": system}]
            msgs += [{"role": m["role"], "content": m["content"]} for m in history[-6:]]
            msgs.append({"role": "user", "content": question})
            r = client.chat.completions.create(model=model, messages=msgs,
                                               temperature=0.3, max_tokens=300)
            return r.choices[0].message.content
        except Exception as e:
            print("LLM error, falling back to rules:", e)
    return property_chat_rules(question, p)


def property_chat_rules(q, p):
    q = q.lower()
    yes = lambda v: "Yes" if v else "No"
    if "deposit" in q or "advance" in q:
        return f"The security deposit is ₹{p['deposit']:,}."
    if any(w in q for w in ("contact", "phone", "call", "owner", "number", "email", "whatsapp")):
        return f"You can reach {p['owner_name']} at {p['owner_phone']} or {p['owner_email']}."
    if any(w in q for w in ("visit", "see", "schedule", "book", "tour")):
        return (f"Call or WhatsApp {p['owner_name']} on {p['owner_phone']} to fix a visit. "
                f"It's available from {p['available_from']}.")
    if any(w in q for w in ("rent", "price", "cost", "how much", "negotia")):
        return f"Rent is ₹{p['rent']:,} per month. For negotiation, talk to {p['owner_name']} directly."
    if "pet" in q or "dog" in q or "cat" in q:
        return f"Pets allowed: {yes(p['pets_allowed'])}."
    if "parking" in q or "car" in q or "bike" in q:
        return f"Parking available: {yes(p['parking'])}."
    if "furnish" in q or "furniture" in q:
        return f"It's {p['furnishing']}."
    if any(w in q for w in ("amenit", "facilit", "gym", "pool", "lift", "security")):
        return f"Amenities: {p['amenities']}."
    if any(w in q for w in ("where", "address", "location", "located")):
        return f"It's at {p['address']}."
    if any(w in q for w in ("available", "move", "when")):
        return f"It's available from {p['available_from']}."
    if any(w in q for w in ("size", "sq", "big", "bath")):
        return f"{p['size_sqft']} sq ft with {p['bedrooms']} bedroom(s) and {p['bathrooms']} bathroom(s)."
    return ("I can tell you about rent, deposit, amenities, parking, pets, location, "
            f"availability or the owner's contact. Or just call {p['owner_name']} on {p['owner_phone']}.")
