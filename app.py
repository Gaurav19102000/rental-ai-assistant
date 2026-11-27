"""
app.py  -  RentEase AI : voice-powered rental property assistant
Run locally with:   streamlit run app.py
"""

import io
import re
from datetime import date, timedelta

import pandas as pd
import streamlit as st

import agent
import database as db

st.set_page_config(page_title="RentEase AI", page_icon="🏠", layout="wide")

# Optional voice packages: the app still works (typing only) if they're missing.
try:
    from gtts import gTTS
    TTS_OK = True
except ImportError:
    TTS_OK = False

STEPS = {"request": "Rental request", "voice": "Talk to Riya",
         "results": "Recommendations", "chat": "Owner details & chat"}
STEP_ORDER = list(STEPS)

st.markdown("""
<style>
.block-container {padding-top: 2rem; max-width: 1150px;}
h1, h2, h3 {letter-spacing: -0.01em;}
.rent {font-size: 1.45rem; font-weight: 700; color: #1F4E5A;}
.muted {color: #5b6b6e; font-size: 0.92rem;}
.match {display:inline-block; padding:2px 10px; border-radius:999px;
        background:#E6F0EE; color:#1F4E5A; font-weight:600; font-size:0.85rem;}
.pref {padding:6px 0; border-bottom:1px dashed #d5dfdd;}
</style>
""", unsafe_allow_html=True)


# ------------------------------------------------------------------ state
@st.cache_resource
def setup_database():
    db.init_db()
    return True


def init_state():
    defaults = {"step": "request", "request_id": None, "user": {}, "prefs": {},
                "messages": [], "agent_state": {}, "done": False,
                "results": [], "selected": None, "chat": [],
                "speak_text": None, "voice_on": True, "voice_turn": 0}
    for k, v in defaults.items():
        st.session_state.setdefault(k, v)


def reset():
    for k in list(st.session_state.keys()):
        del st.session_state[k]
    init_state()


def go(step):
    st.session_state.step = step
    st.rerun()


# ------------------------------------------------------------------ voice out
@st.cache_data(show_spinner=False, max_entries=200)
def tts_mp3(text):
    buf = io.BytesIO()
    gTTS(text=text, lang="en", tld="co.in").write_to_fp(buf)
    return buf.getvalue()


def speak_pending():
    """Play the latest agent reply out loud (once)."""
    text = st.session_state.speak_text
    st.session_state.speak_text = None
    if text and TTS_OK and st.session_state.voice_on:
        clean = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)     # [label](link) -> label
        clean = re.sub(r"[*_#`>]|[\U0001F300-\U0001FAFF\u2600-\u27BF]", "", clean)
        try:
            st.audio(tts_mp3(clean), format="audio/mp3", autoplay=True)
        except Exception:
            st.caption("🔇 Voice reply unavailable right now (needs internet). Text is shown above.")


def transcribe(wav_bytes):
    """
    Turn recorded audio into text.
    Returns (text, error_message). Uses Groq Whisper if a key is set
    (most accurate), otherwise Google's free speech recognizer.
    """
    client, _ = agent.get_llm()
    if client:
        try:
            r = client.audio.transcriptions.create(
                file=("answer.wav", wav_bytes), model="whisper-large-v3-turbo", language="en",
                prompt="Rental search in India: PG, BHK, flat, villa, rupees, lakh, Bangalore, Mumbai, Pune, Delhi, Hyderabad.")
            if r.text.strip():
                return r.text.strip(), None
        except Exception as e:
            print("Whisper failed, trying free recognizer:", e)
    try:
        import speech_recognition as sr
    except ImportError:
        return None, "Run `python -m pip install SpeechRecognition`, then restart the app."
    rec = sr.Recognizer()
    try:
        with sr.AudioFile(io.BytesIO(wav_bytes)) as src:
            audio = rec.record(src)
        return rec.recognize_google(audio, language="en-IN"), None
    except sr.UnknownValueError:
        return None, "I couldn't hear any words. Speak a little louder and closer to the mic."
    except sr.RequestError:
        return None, "The speech service couldn't be reached. Check your internet connection."
    except OSError as e:
        if "FLAC" in str(e):
            return None, ("Your Mac needs one small tool for speech recognition. In Terminal run "
                          "`brew install flac`, then restart the app. (Or add a free Groq key.)")
        return None, f"Recording error: {e}"
    except Exception as e:
        return None, f"Recording error: {e}"


def voice_input(page, help_text):
    """Built-in Streamlit recorder (never disappears). Returns spoken text once, or None."""
    turn = st.session_state.voice_turn
    # A fresh key after every turn gives an empty recorder for the next answer.
    recording = st.audio_input(f"🎙️ Tap the mic, speak, then tap stop. {help_text}",
                               key=f"rec_{page}_{turn}")
    if recording is None:
        return None
    with st.spinner("Listening to your answer..."):
        text, err = transcribe(recording.getvalue())
    if err:
        st.warning(err)
        return None
    return text


def next_turn():
    st.session_state.voice_turn += 1


def agent_says(text):
    st.session_state.messages.append({"role": "assistant", "content": text})
    st.session_state.speak_text = text


# ------------------------------------------------------------------ sidebar
def sidebar():
    with st.sidebar:
        st.markdown("## 🏠 RentEase AI")
        st.caption("Find a rental by talking, not scrolling.")
        current = STEP_ORDER.index(st.session_state.step) if st.session_state.step in STEP_ORDER else -1
        for i, (key, label) in enumerate(STEPS.items()):
            icon = "✅" if i < current else ("👉" if i == current else "⬜")
            st.markdown(f"{icon} {i + 1}. {label}")
        st.divider()
        st.toggle("Speak replies aloud", key="voice_on")
        mode = "🧠 AI model (Groq)" if agent.llm_enabled() else "⚙️ Built-in rules (no API key)"
        st.caption(f"Understanding mode: {mode}")
        st.caption(f"{db.property_count()} properties in database")
        st.divider()
        if st.button("🔄 Start a new search", width="stretch"):
            reset()
            st.rerun()
        if st.button("📊 Admin dashboard", width="stretch"):
            if st.session_state.step != "admin":
                st.session_state.return_step = st.session_state.step
            go("admin")


# ------------------------------------------------------------------ step 1
def page_request():
    st.title("Find your next home with a quick conversation")
    st.write("Fill in your details, then talk to Riya, our voice assistant. "
             "She'll ask about your budget and needs and show matching homes in seconds.")
    with st.form("request_form"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Full name *")
        phone = c2.text_input("Phone number *", placeholder="+91 98xxxxxxxx")
        email = c1.text_input("Email")
        city = c2.selectbox("City *", ["Select a city"] + list(db.CITIES))
        move_in = c1.date_input("Move-in date", value=date.today() + timedelta(days=14),
                                min_value=date.today())
        notes = c2.text_area("Anything else? (optional)", height=100,
                             placeholder="e.g. near my office in Whitefield, need parking")
        submitted = st.form_submit_button("Submit and start voice chat 🎙️", type="primary",
                                          width="stretch")
    if submitted:
        if not name.strip() or not phone.strip() or city == "Select a city":
            st.error("Please enter your name, phone number and city to continue.")
            return
        rid = db.create_request(name.strip(), email.strip(), phone.strip(), city, move_in, notes)
        st.session_state.request_id = rid
        st.session_state.user = {"name": name.strip(), "phone": phone.strip()}
        prefs = {"city": city}
        if notes:
            prefs.update({k: v for k, v in agent.extract_rules(notes, prefs).items() if k != "city"})
        st.session_state.prefs = prefs
        agent_says(agent.greeting(name, prefs))
        go("voice")


# ------------------------------------------------------------------ step 2
PREF_LABELS = {"city": "City", "area": "Locality", "property_type": "Type",
               "bedrooms": "Bedrooms", "budget": "Max budget", "furnishing": "Furnishing",
               "pets": "Pet friendly", "parking": "Parking"}


def show_prefs(prefs):
    st.markdown("#### What Riya knows so far")
    for k, label in PREF_LABELS.items():
        v = prefs.get(k)
        if v in (None, ""):
            shown = "—" if k in agent.REQUIRED else "<span class='muted'>optional</span>"
        elif k == "budget":
            shown = f"₹{v:,}/month"
        elif isinstance(v, bool):
            shown = "Yes" if v else "No"
        else:
            shown = str(v).title() if k != "property_type" or v != "pg" else "PG"
        st.markdown(f"<div class='pref'><b>{label}:</b> {shown}</div>", unsafe_allow_html=True)
    missing = agent.missing_fields(prefs)
    st.progress((4 - len(missing)) / 4, text=f"{4 - len(missing)} of 4 essentials collected")


def handle_user_text(text):
    text = text.strip()
    if not text:
        return
    next_turn()
    hist = st.session_state.messages
    hist.append({"role": "user", "content": text})
    with st.spinner("Riya is thinking..."):
        reply, done = agent.process_message(text, st.session_state.prefs, hist[:-1],
                                            st.session_state.agent_state)
    agent_says(reply)
    st.session_state.done = done
    db.update_request_preferences(st.session_state.request_id, st.session_state.prefs)
    st.rerun()


def page_voice():
    st.title("🎙️ Talk to Riya")
    left, right = st.columns([3, 2], gap="large")

    with left:
        last = next((m["content"] for m in reversed(st.session_state.messages)
                     if m["role"] == "assistant"), "")
        with st.container(border=True):
            st.markdown(f"**🏠 Riya:** {last}")
            speak_pending()
            spoken = voice_input("voice", "Your answer sends automatically.")

        if st.session_state.done:
            if st.button("See my recommendations 🏡", type="primary", width="stretch"):
                st.session_state.results = db.search_properties(st.session_state.prefs)
                go("results")

        st.markdown("##### Conversation so far")
        with st.container(height=320):
            # newest first, so the latest exchange is always visible without scrolling
            for m in reversed(st.session_state.messages):
                with st.chat_message(m["role"], avatar="🏠" if m["role"] == "assistant" else "🙂"):
                    st.markdown(m["content"])

    with right:
        show_prefs(st.session_state.prefs)
        if not agent.missing_fields(st.session_state.prefs) and not st.session_state.done:
            if st.button("Skip the rest and search now", width="stretch"):
                st.session_state.done = True
                st.session_state.results = db.search_properties(st.session_state.prefs)
                go("results")
        st.caption("Tip: allow microphone access when Chrome asks. Prefer typing? "
                   "Use the box at the bottom.")

    typed = st.chat_input("Type your answer here...")
    if spoken:
        handle_user_text(spoken)
    elif typed:
        handle_user_text(typed)


# ------------------------------------------------------------------ step 3
def property_card(p, number, key_prefix="sel"):
    with st.container(border=True):
        st.markdown(f"**Option {number}** &nbsp; <span class='match'>{p['match']}% match</span>",
                    unsafe_allow_html=True)
        st.markdown(f"**{p['title']}**")
        st.markdown(f"<div class='muted'>📍 {p['area']}, {p['city']}</div>", unsafe_allow_html=True)
        st.markdown(f"<div class='rent'>₹{p['rent']:,}<span class='muted'> /month</span></div>",
                    unsafe_allow_html=True)
        st.markdown(f"🛏️ {p['bedrooms']} bed · 🛁 {p['bathrooms']} bath · 📐 {p['size_sqft']} sq ft")
        st.markdown(f"🪑 {p['furnishing'].title()} · "
                    f"{'🚗 Parking' if p['parking'] else 'No parking'} · "
                    f"{'🐾 Pets OK' if p['pets_allowed'] else 'No pets'}")
        with st.expander("More details"):
            st.write(p["description"])
            st.write(f"**Deposit:** ₹{p['deposit']:,}")
            st.write(f"**Amenities:** {p['amenities']}")
            st.write(f"**Available from:** {p['available_from']}")
        if st.button("Select this property", key=f"{key_prefix}_{p['id']}",
                     type="primary", width="stretch"):
            select_property(p)


def select_property(p):
    st.session_state.selected = p
    db.save_lead(st.session_state.request_id, p["id"])
    st.session_state.chat = [{"role": "assistant", "content": agent.owner_card(p)}]
    st.session_state.speak_text = (f"Great choice. I've shared {p['owner_name']}'s contact "
                                   "details and the full property information in the chat.")
    go("chat")


ORDINALS = {"first": 1, "1st": 1, "one": 1, "second": 2, "2nd": 2, "two": 2,
            "third": 3, "3rd": 3, "three": 3, "fourth": 4, "4th": 4, "four": 4,
            "fifth": 5, "5th": 5, "five": 5, "sixth": 6, "6th": 6, "six": 6,
            "last": -1}


def handle_results_command(text):
    """Voice/typed commands on the recommendations screen."""
    next_turn()
    t = text.lower()
    results = st.session_state.results
    prefs = st.session_state.prefs

    if re.search(r"\b(select|choose|pick|option|number|book|go with|take)\b", t) or \
       any(re.search(rf"\b{w}\b", t) for w in ("first", "second", "third", "fourth", "fifth", "sixth", "last")):
        idx = None
        m = re.search(r"\b(\d{1,2})\b", t)
        if m:
            idx = int(m.group(1))
        else:
            for w, v in ORDINALS.items():
                if re.search(rf"\b{w}\b", t):
                    idx = v
                    break
        if idx == -1 and results:
            idx = len(results)
        if idx and 1 <= idx <= len(results):
            select_property(results[idx - 1])
        st.session_state.speak_text = f"Please say an option number between 1 and {len(results)}."
        st.rerun()

    updates = {k: v for k, v in agent.extract_rules(text, prefs).items()}
    if updates:
        prefs.update(updates)
        if prefs.get("property_type") in ("studio", "pg"):
            prefs["bedrooms"] = 1
        st.session_state.results = db.search_properties(prefs)
        db.update_request_preferences(st.session_state.request_id, prefs)
        n = len(st.session_state.results)
        st.session_state.speak_text = (f"Updated. I found {n} options for {agent.describe(prefs)}."
                                       if n else "Nothing matches that yet. Try a higher budget.")
    elif "more" in t:
        st.session_state.results = db.search_properties(prefs, limit=len(results) + 6)
        st.session_state.speak_text = "Here are more options."
    else:
        st.session_state.speak_text = ('You can say select option two, show more, or change '
                                       'something like the budget or number of bedrooms.')
    st.rerun()


def page_results():
    prefs = st.session_state.prefs
    st.title("🏡 Homes picked for you")
    st.write(f"Showing the best matches for **{agent.describe(prefs)}**.")
    with st.container(border=True):
        speak_pending()
        spoken = voice_input("results", 'Say "select option 2", "show more", or "make the budget 40k".')
    results = st.session_state.results
    if not results:
        st.warning("No homes match those preferences yet. Try a higher budget or a different "
                   "property type. Tap **Change my preferences** to tell Riya.")
    else:
        cols = st.columns(3)
        for i, p in enumerate(results):
            with cols[i % 3]:
                property_card(p, i + 1)
    st.write("")
    typed = st.chat_input('Type here, e.g. "select option 2" or "budget 40k"')
    if spoken or typed:
        handle_results_command(spoken or typed)
    c1, c2 = st.columns(2)
    if c1.button("🎙️ Change my preferences", width="stretch"):
        st.session_state.done = False
        st.session_state.agent_state = {}
        agent_says("Sure. Tell me what you'd like to change, for example a different budget, area or number of bedrooms.")
        go("voice")
    if c2.button("➕ Show more options", width="stretch"):
        st.session_state.results = db.search_properties(prefs, limit=len(results) + 6)
        st.rerun()


# ------------------------------------------------------------------ step 4
def page_chat():
    p = st.session_state.selected
    if not p:
        go("results")
    st.title("💬 Owner details & chat")
    left, right = st.columns([2, 3], gap="large")
    with left:
        with st.container(border=True):
            st.markdown(f"### {p['title']}")
            st.markdown(f"<div class='rent'>₹{p['rent']:,}<span class='muted'> /month</span></div>",
                        unsafe_allow_html=True)
            st.markdown(f"📍 {p['address']}")
            st.markdown(f"👤 **{p['owner_name']}**  \n📞 {p['owner_phone']}  \n✉️ {p['owner_email']}")
        with st.container(border=True):
            speak_pending()
            spoken = voice_input("chat", 'Ask e.g. "what is the deposit?"')
        if st.button("⬅️ Back to recommendations", width="stretch"):
            go("results")
    with right:
        box = st.container(height=470)
        with box:
            for m in st.session_state.chat:
                with st.chat_message(m["role"], avatar="🏠" if m["role"] == "assistant" else "🙂"):
                    st.markdown(m["content"])
    typed = st.chat_input("Ask about this property (deposit, parking, visit...)")
    q = spoken or typed
    if q:
        next_turn()
        st.session_state.chat.append({"role": "user", "content": q})
        with st.spinner("Riya is checking..."):
            answer = agent.property_chat(q, p, st.session_state.chat[:-1])
        st.session_state.chat.append({"role": "assistant", "content": answer})
        st.session_state.speak_text = answer
        st.rerun()


# ------------------------------------------------------------------ admin
def page_admin():
    """
    Admin dashboard: lets the project owner see every rental request
    (name, phone, city, collected preferences) and every property a tenant
    selected (the "lead"), plus overall counts.
    """
    st.title("📊 Admin dashboard")
    back_to = st.session_state.get("return_step", "request")

    if not st.session_state.get("admin_ok"):
        st.write("See every rental request and every property tenants selected. "
                 "Enter the admin password to continue.")
        with st.form("admin_login"):
            pw = st.text_input("Admin password", type="password",
                               help="This is ADMIN_PASSWORD from .streamlit/secrets.toml, "
                                    "not your Groq API key. Default: admin123")
            unlock = st.form_submit_button("Unlock dashboard", type="primary")
        if unlock:
            if pw.strip() == str(agent._get_secret("ADMIN_PASSWORD", "admin123")).strip():
                st.session_state.admin_ok = True
                st.rerun()
            else:
                st.error("That password is wrong. Use the ADMIN_PASSWORD value from "
                         ".streamlit/secrets.toml, or admin123 if you never set one.")
        if st.button("⬅️ Back to app"):
            go(back_to)
        return

    reqs, leads = db.all_requests(), db.all_leads()
    c1, c2, c3 = st.columns(3)
    c1.metric("Rental requests", len(reqs))
    c2.metric("Properties selected", len(leads))
    c3.metric("Listings in database", db.property_count())

    st.subheader("Properties tenants selected")
    st.caption("Each row is a tenant who picked a property and received the owner's contact.")
    if leads:
        st.dataframe(pd.DataFrame(leads).rename(columns={
            "id": "Lead #", "created_at": "When", "tenant": "Tenant", "tenant_phone": "Tenant phone",
            "title": "Property", "city": "City", "rent": "Rent (₹)",
            "owner_name": "Owner", "owner_phone": "Owner phone"}),
            width="stretch", hide_index=True)
    else:
        st.info("No properties selected yet. Complete a search and tap Select this property to see one here.")

    st.subheader("Rental requests")
    st.caption("Everyone who submitted the form, with the preferences Riya collected.")
    if reqs:
        df = pd.DataFrame(reqs).rename(columns={
            "id": "Request #", "name": "Name", "email": "Email", "phone": "Phone", "city": "City",
            "move_in": "Move-in", "notes": "Notes", "preferences": "Preferences",
            "created_at": "Submitted"})
        st.dataframe(df, width="stretch", hide_index=True)
        st.download_button("⬇️ Download requests as CSV", df.to_csv(index=False),
                           "rental_requests.csv", "text/csv")
    else:
        st.info("No rental requests yet.")

    c1, c2 = st.columns(2)
    if c1.button("⬅️ Back to app", width="stretch"):
        go(back_to)
    if c2.button("🔒 Lock dashboard", width="stretch"):
        st.session_state.admin_ok = False
        st.rerun()


# ------------------------------------------------------------------ main
setup_database()
init_state()
sidebar()
{"request": page_request, "voice": page_voice, "results": page_results,
 "chat": page_chat, "admin": page_admin}[st.session_state.step]()
