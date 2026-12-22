# 🏠 RentEase AI: Voice-Powered Rental Property Assistant

A web app where a tenant fills a short rental request form, then **talks** to an AI
agent ("Bobby") right in the browser. Bobby collects the city, property type, bedrooms
and budget, searches a property database, recommends the best matches, and, once
the tenant selects one, shares the owner's contact and full property details in a chatbot.

No phone calls and no paid voice services are needed: speech recognition and the voice
reply both run in the browser for free.

---

## 1. How it works

```
Rental request form ──► Voice chat with Bobby ──► Matching & ranking ──► Select property ──► Chatbot shares owner contact
   (Streamlit form)      (browser mic → text)      (SQLite + scoring)                          (+ answers questions)
```

| Part | Technology | Cost |
|---|---|---|
| Web interface | Streamlit | Free |
| Voice → text | `streamlit-mic-recorder` (uses the browser's built-in Web Speech API) | Free |
| Text → voice | `gTTS` (Google Text-to-Speech) | Free |
| AI understanding | Groq API running Llama 3.3 (optional) **or** built-in rules | Free tier / free |
| Database | SQLite (a single file, no server needed) | Free |
| Hosting | Streamlit Community Cloud | Free |

**Two "brain" modes**

- **Without an API key**, the app uses built-in keyword rules. It understands things like
  "2 BHK flat in Bengaluru under 30k" or "semi furnished with parking". Good for testing.
- **With a free Groq API key**, a real language model understands natural, messy speech and
  replies more naturally. The chatbot can also answer free-form questions about the property.

In both modes the code decides which question to ask next, so the flow stays predictable.

### Project files

```
rental-ai-assistant/
├── app.py                         ← the Streamlit web app (all 4 screens + admin)
├── agent.py                       ← the AI agent: understands answers, asks questions, chatbot
├── database.py                    ← SQLite tables, property search & match scoring
├── data/properties.csv            ← 125 sample listings (edit in Excel to add your own)
├── requirements.txt               ← Python packages to install
├── .streamlit/config.toml         ← colours/theme
├── .streamlit/secrets.toml.example← template for your API key and admin password
└── .gitignore                     ← stops secrets and junk files going to GitHub
```

`rentals.db` is created automatically the first time you run the app.

---

## 2. Install the tools (one time only)

### 2.1 Python
1. Go to https://www.python.org/downloads/ and download **Python 3.11 or 3.12**.
2. **Windows:** run the installer and **tick "Add python.exe to PATH"** at the bottom of the
   first screen before clicking *Install Now*. This is the most common beginner mistake.
3. **Mac:** run the `.pkg` installer.
4. Check it worked. Open a terminal (Windows: press Start, type `cmd`, press Enter.
   Mac: press Cmd+Space, type `Terminal`) and run:
   ```bash
   python --version
   ```
   On Mac, if that fails, use `python3` instead of `python` everywhere in this guide.

### 2.2 Git
1. Download from https://git-scm.com/downloads and install with the default options.
2. Check: `git --version`

### 2.3 A code editor (recommended)
Install **VS Code** from https://code.visualstudio.com/. It has a built-in terminal
(menu *Terminal → New Terminal*), which makes everything easier.

### 2.4 Google Chrome or Microsoft Edge
Voice input uses the browser's speech recognition, which works in Chrome and Edge.
(Firefox doesn't support it; you can still type there.)

---

## 3. Run the project on your computer

### 3.1 Put the project in a folder
Unzip `rental-ai-assistant.zip` somewhere easy, e.g. `Documents/rental-ai-assistant`.
In VS Code: *File → Open Folder…* and pick that folder.

### 3.2 Open a terminal inside the folder
In VS Code: *Terminal → New Terminal*. The prompt should end with `rental-ai-assistant`.
If you use a normal terminal instead:
```bash
cd Documents/rental-ai-assistant
```

### 3.3 Create a virtual environment
A virtual environment is a private box for this project's packages.

**Windows**
```bash
python -m venv venv
venv\Scripts\activate
```
If PowerShell says *"running scripts is disabled"*, run this once, then try again:
```bash
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

**Mac / Linux**
```bash
python3 -m venv venv
source venv/bin/activate
```

You'll now see `(venv)` at the start of the prompt. **Every time** you open a new terminal
to work on this project, run the activate command again.

### 3.4 Install the packages
```bash
pip install -r requirements.txt
```
This takes 1–3 minutes.

### 3.5 (Optional but recommended) Add a free Groq API key
1. Go to https://console.groq.com and sign up (Google sign-in works).
2. Click **API Keys → Create API Key**, give it a name, and **copy** the key (starts with `gsk_`).
   You only see it once.
3. In the `.streamlit` folder, make a copy of `secrets.toml.example` and name it exactly
   `secrets.toml`.
4. Open `secrets.toml` and paste your key:
   ```toml
   GROQ_API_KEY = "gsk_paste_your_real_key_here"
   GROQ_MODEL = "llama-3.3-70b-versatile"
   ADMIN_PASSWORD = "choose-a-password"
   ```
Skip this step and the app runs in built-in rules mode.

> If Groq ever retires that model, pick a current one from https://console.groq.com/docs/models
> and change `GROQ_MODEL`. Nothing else needs to change.

### 3.6 Start the app
```bash
streamlit run app.py
```
Your browser opens at **http://localhost:8501**. If not, copy that address into Chrome.
To stop the app, click in the terminal and press **Ctrl + C**.

---

## 4. Try it out

1. **Rental request:** enter a name, phone and city (e.g. Bangalore), then click
   *Submit and start voice chat*.
2. **Talk to Bobby:** she greets you out loud. Click **🎙️ Tap to speak**, allow the microphone
   when Chrome asks, say *"I want a two BHK apartment"*, then click **⏹️ Stop and send**.
   Answer her questions: budget (*"thirty five thousand"* or *"35k"*), then any extras
   (*"semi furnished with parking"* or *"no"*). You can type in the box at the bottom instead.
   The right panel shows what she has understood.
3. **Recommendations:** click *See my recommendations*. Each card shows a match percentage.
   Use *Show more options* or *Change my preferences* if needed.
4. **Select:** click *Select this property*. The chatbot instantly shows the owner's name,
   phone, WhatsApp link and email, plus all property details. Ask follow-ups like
   *"what's the deposit?"* or *"is parking available?"*.
5. **Admin dashboard** (sidebar): enter the password (default `admin123`) to see every
   rental request and every property selection.

Sample cities: Bangalore, Mumbai, Pune, Delhi, Hyderabad. All owner names, phone numbers
and emails in the sample data are fake.

---

## 5. Put it on the internet (free deployed link)

We'll upload the code to GitHub, then let Streamlit Community Cloud host it.

### 5.1 Create a GitHub repository
1. Sign up at https://github.com.
2. Click **+ (top right) → New repository**.
3. Name it `rental-ai-assistant`, choose **Public**, leave everything else unticked,
   click **Create repository**. Keep this page open.

### 5.2 Upload your code with Git
In your project terminal (with the app stopped):
```bash
git init
git add .
git commit -m "First version of RentEase AI"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/rental-ai-assistant.git
git push -u origin main
```
Replace `YOUR-USERNAME` with your GitHub username.

- First time using Git? It may ask you to set your identity:
  ```bash
  git config --global user.name "Your Name"
  git config --global user.email "you@example.com"
  ```
- When asked to log in, a browser window opens. Sign in to GitHub and approve.

Refresh the GitHub page: you should see your files. Check that **`secrets.toml` is NOT
there** (`.gitignore` keeps it private). `secrets.toml.example` being there is fine.

### 5.3 Deploy on Streamlit Community Cloud
1. Go to https://share.streamlit.io and click **Continue with GitHub**. Approve access.
2. Click **Create app** → **Deploy a public app from GitHub**.
3. Fill in:
   - **Repository:** `YOUR-USERNAME/rental-ai-assistant`
   - **Branch:** `main`
   - **Main file path:** `app.py`
   - **App URL:** choose a name, e.g. `rentease-ai` → `https://rentease-ai.streamlit.app`
4. Click **Advanced settings**:
   - **Python version:** 3.11 or 3.12
   - **Secrets:** paste the same lines as your local `secrets.toml`:
     ```toml
     GROQ_API_KEY = "gsk_your_real_key"
     GROQ_MODEL = "llama-3.3-70b-versatile"
     ADMIN_PASSWORD = "choose-a-password"
     ```
   - Click **Save**.
5. Click **Deploy**. The first build takes 2–5 minutes. You'll get a live link like
   **https://rentease-ai.streamlit.app** that works on any phone or laptop.
   The microphone works there because the site uses HTTPS.

### 5.4 Updating the live app
Change your code, test locally, then:
```bash
git add .
git commit -m "Describe what you changed"
git push
```
Streamlit Cloud redeploys automatically within a minute.

> **Note about data on the free host:** the free server can restart (e.g. after inactivity or
> a redeploy), and then `rentals.db` is rebuilt from `data/properties.csv`. Listings come
> back, but saved requests/leads from before the restart are cleared. For permanent storage,
> swap SQLite for a free hosted database such as Supabase (PostgreSQL) later.

---

## 6. Use your own property listings

Open `data/properties.csv` in Excel or Google Sheets and add, edit or delete rows. Keep the
same column names. Allowed values:

- `property_type`: `apartment`, `house`, `villa`, `studio`, `pg`
- `furnishing`: `furnished`, `semi-furnished`, `unfurnished`
- `pets_allowed`, `parking`: `1` (yes) or `0` (no)
- `id`: a unique number for every row

Save as CSV, then **delete `rentals.db`** so the app reloads the file on the next start.
To add a new city, also add it (with its localities) to `CITIES` in `database.py` and to
`CITY_ALIASES` in `agent.py`.

To regenerate the original sample data: `python database.py`.

---

## 7. Troubleshooting

| Problem | Fix |
|---|---|
| `python` is not recognized | Reinstall Python and tick **Add to PATH**, or use `py` (Windows) / `python3` (Mac). |
| `streamlit` is not recognized | Activate the venv first (step 3.3), then `pip install -r requirements.txt`. |
| Mic button does nothing | Use Chrome/Edge, click the 🔒 icon in the address bar → allow Microphone, reload. |
| Bobby hears me but gets words wrong | Speak a bit slower and closer to the mic, or type the answer. |
| No voice reply | Check the "Speak replies aloud" toggle and your speakers. Voice reply needs internet. Some browsers block autoplay until you click on the page once. |
| Sidebar shows "Built-in rules" though I added a key | The file must be named exactly `.streamlit/secrets.toml` (not `.txt`). Restart the app. On the cloud, check *App settings → Secrets*. |
| "No homes match" | Budget may be too low for that city/type. Tap *Change my preferences* and say a higher budget. |
| Port 8501 already in use | `streamlit run app.py --server.port 8502` |
| Deploy fails on Streamlit Cloud | Open *Manage app* (bottom right) to read the log. Usually a typo in Secrets or a missing file in GitHub. |

---

## 8. Ideas to extend the project

- Login for tenants and owners, so owners can add listings through a form.
- Hosted database (Supabase/PostgreSQL) for permanent data.
- Map view of recommended properties.
- Email or WhatsApp notification to the owner when a tenant selects their property.
- Hindi or other languages: change `language="en-IN"` in `app.py` to e.g. `"hi-IN"` and
  `lang="en"` in the gTTS call to `"hi"`.
