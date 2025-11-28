# 📰 AI-Driven Nepali News Credibility Checker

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

| Layer | Tools |
|-------|-------|
| UI & charts | `streamlit`, custom CSS |
| Article ingestion | `newspaper3k`, `readability-lxml`, `BeautifulSoup`, `langdetect` |
| NLP intelligence | `google-generativeai` (Gemini 1.5 Flash + text-embedding-004) |
| Evidence store | `langchain`, `chromadb` |
| Fact-checking | Google Fact Check Tools API + keyword bias heuristics |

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
- ❌ Cross-source evidence errors → Ensure `deep-translator` installed: `pip install deep-translator` (optional)

---

## 🧠 Credibility Formula

| Component | Weight | Data source |
|-----------|--------|-------------|
| Fact-check verdicts | 45 % | Google Fact Check Tools API (fall back to heuristic 55 % when unavailable) |
| Cross-source corroboration | 35 % | Gemini embeddings + ChromaDB trusted outlets |
| Bias health | 20 % | Nepali/English keyword lexicons penalize sensational tone |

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

---

## 🧭 Deployment & Storage Tips

- No Hugging Face caches needed anymore—Gemini handles NLP remotely.
- Keep `HF_HOME` unset; we don’t download large checkpoints.
- Clear `chroma_db/` to reclaim disk if you want a fresh knowledge base.
- Document Gemini API usage & quotas in your thesis/report.

---

## 🤝 Responsible Use & Ethics

- Automated scores are advisory. Always involve human editors for high-stakes publishing.
- Fact-check APIs may not cover every Nepali claim; highlight “no results” cases transparently (the app already does).
- Expand the bias lexicon with community input and keep track of false positives.
- Cite Gemini/Google APIs in your methodology chapter.

---

## 📄 License

MIT License © Boddu Sri Vishnu

