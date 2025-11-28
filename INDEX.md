# 📚 Documentation Index

Your project now has comprehensive setup and troubleshooting guides. **Start here:**

---

## 🚀 **I want to run the app RIGHT NOW**

👉 **Read:** [`QUICK_START_POWERSHELL.md`](./QUICK_START_POWERSHELL.md) (5 min)

Quick copy-paste commands for Windows PowerShell. Just follow steps 1–5 and you're done.

---

## 🔧 **I need detailed setup help**

👉 **Read:** [`SETUP_GUIDE.md`](./SETUP_GUIDE.md) (15 min)

Complete Windows-focused guide with:
- Virtual environment setup
- Dependency installation troubleshooting
- Environment variable configuration
- Common errors and fixes
- Conda alternative
- PowerShell diagnostic commands

---

## 📋 **Something is broken / I'm getting errors**

👉 **Run:** `python diagnose.py` (instant)

Diagnostic script that checks:
- Python version
- Virtual environment activation
- All package installations
- Environment variables
- Project files
- API key configuration

Then check `SETUP_GUIDE.md` → **"Common Issues & Fixes"** for your error.

---

## 📖 **I want to understand what was fixed**

👉 **Read:** [`FIXES_SUMMARY.md`](./FIXES_SUMMARY.md) (10 min)

Full breakdown of:
- Problems addressed
- Code changes made
- Files modified
- How to use the fixes
- Next steps

---

## 🎯 **Quick Reference for Windows PowerShell**

👉 **Bookmark:** [`QUICK_START_POWERSHELL.md`](./QUICK_START_POWERSHELL.md)

One-liner commands, shortcuts, and copy-paste fixes for common errors.

---

## 📘 **Main Project README**

👉 **For context:** [`README.md`](./README.md)

Original project documentation with:
- Feature highlights
- Tech stack
- Credibility formula
- How to use the dashboard
- Deployment tips

---

## 🔑 **Key Files Changed**

| File | What | Why |
|------|------|-----|
| `app.py` | Added error handling in cross-source evidence tab | Prevents crashes on missing data |
| `requirements.txt` | Added versions + clarified optional deps | Better dependency clarity |
| `README.md` | Added Windows troubleshooting section | Clearer first-time experience |

---

## 🆕 **New Files Added**

| File | Purpose |
|------|---------|
| `SETUP_GUIDE.md` | Comprehensive Windows setup guide |
| `QUICK_START_POWERSHELL.md` | Quick reference for PowerShell users |
| `diagnose.py` | Environment diagnostic script |
| `FIXES_SUMMARY.md` | Summary of all fixes made |
| `INDEX.md` | This file – navigation guide |

---

## ⚡ **30-Second Start (if you already have Python)**

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process; `
python -m venv .venv; `
.\.venv\Scripts\Activate.ps1; `
pip install -r requirements.txt; `
python diagnose.py; `
python -m streamlit run app.py
```

Then:
1. Go to https://aistudio.google.com/app/apikeys and get your key
2. Create `.env` file with: `GEMINI_API_KEY=your_key_here`
3. Restart the app: `python -m streamlit run app.py`

---

## 🆘 **I'm Still Stuck**

1. **Run:** `python diagnose.py` – see what's missing
2. **Search:** `SETUP_GUIDE.md` for your error message
3. **Check:** PowerShell activation: `.\.venv\Scripts\Activate.ps1` (prompt should show `(.venv)`)
4. **Verify:** API key set: `type .\.env` (should show your GEMINI_API_KEY)

---

## 📞 **Common Questions**

**Q: Why do I need a venv?**
A: Isolates dependencies so your global Python stays clean.

**Q: Where do I get GEMINI_API_KEY?**
A: https://aistudio.google.com/app/apikeys (free tier available)

**Q: What if torch installation fails?**
A: Use CPU-only: `pip install torch --index-url https://download.pytorch.org/whl/cpu`

**Q: Can I skip deep-translator?**
A: Yes, cross-source evidence will display in English only.

**Q: Why is the app slow on first run?**
A: Gemini and models are downloading. Subsequent runs are faster.

---

## 📊 **File Organization**

```
News-Summarizer-credibility-checker/
├── 📄 app.py                          # Main Streamlit app (fixed)
├── 📄 requirements.txt                # Dependencies (improved)
├── 📄 README.md                       # Project info (updated)
├── 📄 credibility.py                  # Credibility scoring
├── 📄 news_utils.py                   # Article extraction
├── 📄 summarizer.py                   # Gemini summarization
├── 📄 vector_store.py                 # ChromaDB integration
├── 📄 translation_utils.py            # Language translation
├── 🆕 diagnose.py                     # Environment checker
├── 🆕 SETUP_GUIDE.md                  # Detailed Windows setup
├── 🆕 QUICK_START_POWERSHELL.md       # Quick reference
├── 🆕 FIXES_SUMMARY.md                # Summary of fixes
├── 🆕 INDEX.md                        # This file
├── 📁 .venv/                          # Virtual environment
├── 📁 chroma_db/                      # Vector store (auto-created)
└── .env                               # API keys (you create)
```

---

## 🎓 **Learning Path**

1. Start: `QUICK_START_POWERSHELL.md` (5 min)
2. If issues: Run `diagnose.py` (2 min)
3. If still stuck: Read relevant section in `SETUP_GUIDE.md` (10 min)
4. For deep understanding: Read `FIXES_SUMMARY.md` (10 min)
5. For project context: Read `README.md` (5 min)

---

## ✅ **Ready to Start?**

Pick your path:
- **🏃 Fast?** → `QUICK_START_POWERSHELL.md`
- **🚶 Careful?** → `SETUP_GUIDE.md`
- **🔍 Debugging?** → Run `python diagnose.py` first

---

**Last Updated:** November 2025  
**Status:** ✓ Fixed and ready for production

