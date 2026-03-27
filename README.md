# 📰 NewsVeritas — AI-Driven Nepali News Credibility Checker

Final-year research project that demonstrates how AI + fact-check APIs can reduce misinformation in Nepali media. Paste any article URL and the dashboard will:

- ✂️ Summarize the story via **Google Gemini** (Nepali + English aware).
- ✅ Query Google Fact Check Tools API (optional) and compare with vetted Nepali outlets stored in **ChromaDB**.
- ⚖️ Score credibility using bias, corroboration, and fact-check signals.
- 📊 Visualize everything in a sleek Streamlit UI for editors, researchers, and policy teams.

---

## 🚀 Feature Highlights

- **Zero heavy downloads** – Gemini handles summarization & embeddings, so no local 1.5 GB models.
- **Explainable scoring** – 45 % fact-check verdicts, 35 % cross-source agreement, 20 % bias health.
- **Bias radar** – Nepali + English lexicons flag sensational/loaded wording with chips.
- **Evidence archive** – LangChain + Chroma store trusted Nepali references and resurface the closest matches.
- **Modern UI** – gradient hero, metric cards, tabs for summary / radar / evidence / fact-checks.

---

## 🛠️ Tech Stack

| Layer             | Tools                                                            |
| ----------------- | ---------------------------------------------------------------- |
| UI & charts       | `streamlit`, custom CSS                                          |
| Article ingestion | `newspaper3k`, `readability-lxml`, `BeautifulSoup`, `langdetect` |
| NLP intelligence  | `google-generativeai` (Gemini 1.5 Flash + embedding-001)         |
| Evidence store    | `langchain`, `chromadb`                                          |
| Fact-checking     | Google Fact Check Tools API + keyword bias heuristics            |

Project layout:

```
.
├── app.py              # Streamlit dashboard & visual design
├── credibility.py      # Bias lexicon + scoring fusion
├── summarizer.py       # Gemini-based summarizer
├── vector_store.py     # Gemini embeddings + Chroma helper
├── news_utils.py       # URL extraction & language detection
├── requirements.txt
└── chroma_db/          # Local evidence store (gitignored)
```

---

## ⚙️ Setup & Configuration

### Quick Start (All Platforms)

1. **Clone + enter repo**

   ```bash
   git clone https://github.com/your-username/news-analyser-credibility-checker-with-Hugging-face.git
   cd news-analyser-credibility-checker-with-Hugging-face
   ```

2. **Create virtual environment (recommended)**

   ```bash
   python -m venv .venv

   # Linux / macOS
   source .venv/bin/activate

   # Windows PowerShell
   Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process
   .\.venv\Scripts\Activate.ps1
   ```

3. **Install dependencies**

   ```bash
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

4. **Configure API keys (create `.env`)**

   Get your **Gemini API key** from https://aistudio.google.com/app/apikeys

   ```env
   GEMINI_API_KEY=your-google-ai-studio-key
   GOOGLE_FACT_CHECK_API_KEY=optional-google-key
   # Optional: Newsdata.io key to enable the News section (latest Nepali headlines filtered by credibility > 60)
   NEWSDATA_API_KEY=your-newsdata-io-key
   ```

5. **Launch the dashboard**

   ```bash
   python -m streamlit run app.py
   ```

   Opens at: http://localhost:8501

6. **Seed the evidence store (optional)**
   - Paste articles from Setopati, The Himalayan Times, OnlineKhabar, BBC Nepali, etc.
   - Chroma stores embeddings inside `chroma_db/`; do NOT commit this folder.

### Windows PowerShell Troubleshooting

For detailed Windows setup, see [SETUP_GUIDE.md](./SETUP_GUIDE.md).

**Common issues:**

- ❌ `streamlit: The term 'streamlit' is not recognized` → Activate venv: `.\.venv\Scripts\Activate.ps1`
- ❌ `No module named pip` → Run: `python -m ensurepip --upgrade`
- ❌ `GEMINI_API_KEY is required` → Set: `$env:GEMINI_API_KEY = "your_key"`
- ❌ `torch` install fails → Use CPU-only: `pip install torch --index-url https://download.pytorch.org/whl/cpu`
- ❌ `newspaper3k` install fails with version mismatch → Install the latest compatible package directly: `python -m pip install newspaper3k==0.2.8` and then re-run `python -m pip install -r requirements.txt`.
- ❌ Cross-source evidence errors → Ensure `deep-translator` installed: `pip install deep-translator` (optional)

---

## 🧾 Automated run scripts

To make it easier to set up the environment and run the app, the project provides the following helper scripts:

- `run.ps1` — Windows PowerShell script that creates/activates a venv, installs dependencies, copies `.env.template` into a `.env` (if missing), runs `diagnose.py` (optional), and launches Streamlit.
- `run.sh` — Linux/macOS Bash script with similar behavior.

Usage (PowerShell):

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
.\run.ps1
### Caching

The app caches per-URL analysis results in `cache/analysis_cache.json` for 24 hours by default. If you'd like to re-run a live analysis and bypass the cache, click the **Refresh (re-run live checks)** button in the app when viewing a result, or clear the cache file under `cache/`.

```

Usage (Linux/macOS):

```bash
chmod +x ./run.sh
./run.sh
```

## 🧠 Credibility Formula

| Component                  | Weight | Data source                                                                |
| -------------------------- | ------ | -------------------------------------------------------------------------- |
| Fact-check verdicts        | 45 %   | Google Fact Check Tools API (fall back to heuristic 55 % when unavailable) |
| Cross-source corroboration | 35 %   | Gemini embeddings + ChromaDB trusted outlets                               |
| Bias health                | 20 %   | Nepali/English keyword lexicons penalize sensational tone                  |

Output labels:

- **Likely credible** ≥ 80 / 100
- **Needs manual review** 60–79
- **Potentially misleading** 40–59
- **High risk / Low credibility** < 40

---

## 🖥️ Using the Dashboard

1. Paste a Nepali URL (e.g. OnlineKhabar) and click **Run credibility scan**.
2. Watch Streamlit animate:
   - Gemini summary (executive bullet points).
   - Metric cards for score, bias level, corroboration verdict.
   - Tabs for **Summary**, **Credibility Radar** (bar chart + bias chips), **Evidence** (cards per similar article), **Fact-checks** (reviewer citations).
3. Add more URLs to grow your vector memory; subsequent analyses become richer.

> **Note:** Authentication (Sign In / Sign Up) is disabled by default in this development release to simplify onboarding. You can re-enable authentication by restoring the `require_auth()` logic in `app.py` and populating `DATABASE_URL` / `users.json`.

### Quick 'True / False' verdict

The app now displays a clear, color-coded verdict in the Overview: **Likely True**, **Likely False**, **Potentially Misleading** or **Needs manual review**. The verdict is derived from the following:

- Prioritize live `fact-check` results when available (True/Mostly True → Likely True; False/Mostly False → Likely False)
- Otherwise, the `credibility` score thresholds map to verdicts (>=80 Likely True; 60–79 Needs review; 40–59 Potentially Misleading; <40 Likely False)

Each verdict shows a confidence percentage and a short list of reasons (fact-check summary, cross-source corroboration, and bias flags). This is intended to make it quicker and easier for readers to evaluate the article at-a-glance.

### Evidence layout

Evidence cards are now shown in a two-column grid for readability, with article title, domain, reliability estimate, and snippet. Use the **Open article** link to read the supporting article in a separate tab.

### Visual updates & filters

- The credibility score is now shown as a circular visual in the Credibility tab alongside the bar chart and color-coded for red/amber/green thresholds.
- The Evidence tab now supports a **Trusted only** filter and you can select the number of columns (2 or 3) to control layout and improve readability.
- Evidence cards show the site's favicon and an `Open article ↗` link for quick verification.

---

## 🤝 Responsible Use & Ethics

- Automated scores are advisory. Always involve human editors for high-stakes publishing.
- Fact-check APIs may not cover every Nepali claim; highlight “no results” cases transparently (the app already does).
- Expand the bias lexicon with community input and keep track of false positives.
- Cite Gemini/Google APIs in your methodology chapter.

---

## 📄 License

.venv\Scripts\activate
streamlit run app.py

MIT License © Rishan Shrestha
