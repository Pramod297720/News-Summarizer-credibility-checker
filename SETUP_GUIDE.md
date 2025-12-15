# 🚀 Complete Setup Guide for Windows PowerShell

## Prerequisites

- Python 3.10+ (verify: `python --version`)
- Internet connection for API keys and model downloads
- ~2GB free disk space (for Gemini embeddings cache)

---

## Step 1: Create & Activate Virtual Environment

Open PowerShell **in this directory** and run:

```powershell
# Allow script execution for this session only
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process

# Create virtual environment
python -m venv .venv

# Activate it
.\.venv\Scripts\Activate.ps1
```

**Expected:** Your prompt should show `(.venv)` prefix.

---

## Step 2: Install Dependencies

```powershell
# Upgrade pip, setuptools, wheel
python -m pip install --upgrade pip setuptools wheel

# Install all requirements
python -m pip install -r requirements.txt
```

### Troubleshooting `pip install` failures:

**Problem: `No module named pip`**

- Run: `python -m ensurepip --upgrade`
- If that fails, download `get-pip.py` from https://bootstrap.pypa.io/get-pip.py and run: `python .\get-pip.py`

**Problem: PyTorch fails to install (large file, slow)**

- PyTorch can be 500MB+. If it fails:
  ```powershell
  # Remove torch from requirements, install CPU-only version
  python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
  ```
- Or use: `python -m pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cpu`

**Problem: `transformers` or `sentence-transformers` fail**

- These are optional for the cross-source evidence feature. You can continue without them initially:
  ```powershell
  python -m pip install -r requirements.txt --ignore-installed transformers
  ```

---

## Step 3: Configure Environment Variables

### **Critical: Set `GEMINI_API_KEY`**

1. Go to: https://aistudio.google.com/app/apikeys
2. Click **Create API Key**
3. Copy the key

Then, create a `.env` file in your project root:

```env
GEMINI_API_KEY=your_key_here
GOOGLE_API_KEY=your_key_here
GOOGLE_FACT_CHECK_API_KEY=optional_key_here
GEMINI_SUMMARY_MODEL=gemini-1.5-flash
GEMINI_EMBED_MODEL=text-embedding-004
```

**For PowerShell (one-time per session):**

```powershell
# Set environment variable temporarily
$env:GEMINI_API_KEY = "your_key_here"

# Or permanently (requires Admin and restart):
[Environment]::SetEnvironmentVariable("GEMINI_API_KEY", "your_key_here", [EnvironmentVariableTarget]::User)
```

---

## Step 4: Verify Installation

```powershell
# With venv still active, run:
python -m streamlit --version
python -c "import chromadb; print('✓ ChromaDB OK')"
python -c "import google.generativeai; print('✓ Gemini SDK OK')"
python -c "import langchain; print('✓ LangChain OK')"
```

---

## Step 5: Run the App

```powershell
# From repo root with .venv activated:
python -m streamlit run app.py
```

**Expected Output:**

```
  You can now view your Streamlit app in your browser.

  Local URL: http://localhost:8501
  Network URL: http://192.168...
```

Open **http://localhost:8501** in your browser.

---

## Common Issues & Fixes

### ❌ Error: `ModuleNotFoundError: No module named 'streamlit'`

**Fix:**

- Confirm venv is activated (prompt shows `(.venv)`).
- Reinstall: `python -m pip install streamlit`

### ❌ Error: `GEMINI_API_KEY is required for embeddings`

**Fix:**

1. Verify `.env` file exists in repo root with `GEMINI_API_KEY=...`
2. Or set in PowerShell: `$env:GEMINI_API_KEY = "your_key"`
3. Restart Streamlit: `python -m streamlit run app.py`

### ❌ Error: `No module named deep_translator` (cross-source evidence tab)

**Fix:**

- This is optional. The app falls back gracefully.
- To enable bilingual snippets: `python -m pip install deep-translator`

### ❌ Error: `Permission denied` on `.venv\Scripts\Activate.ps1`

**Fix:**

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process
.\.venv\Scripts\Activate.ps1
```

### ❌ Error: `torch` or `transformers` installation hangs/fails

**Fix:**

- Use CPU-only PyTorch: `python -m pip install torch --index-url https://download.pytorch.org/whl/cpu`
- Or skip for now and add later.

### ❌ Error: `chromadb` import fails or `chroma_db` folder corrupted

**Fix:**

```powershell
# Clear the vector store
Remove-Item -Recurse -Force .\chroma_db\

# Restart Streamlit
python -m streamlit run app.py
```

---

## Optional: Conda Users

```powershell
conda create -n newsapp python=3.11 -y
conda activate newsapp
pip install -r requirements.txt
# Set GEMINI_API_KEY in .env (same as above)
python -m streamlit run app.py
```

---

## Optional: Global Streamlit (Not Recommended)

If you want `streamlit` available globally (outside venv):

```powershell
# Install globally
python -m pip install streamlit

# Then run from anywhere
streamlit run app.py
```

⚠️ **Not recommended** because dependencies may conflict with other projects.

---

## Next Steps

1. **Test with a sample URL:**

   - Open the app and paste: `https://www.onlinekhabar.com/`
   - Click "Run credibility scan"

2. **Add reference articles** (to improve cross-source evidence):

   - Paste multiple Nepali news URLs
   - The app stores them in `chroma_db/`

3. **Monitor API usage:**
   - Gemini API has free tier limits. Check https://aistudio.google.com/app/usage

---

## Useful PowerShell Commands

```powershell
# Show which Python & pip are active
Get-Command python
python -V

# Show venv activation status
if ($env:VIRTUAL_ENV) { "✓ Virtual environment active: $env:VIRTUAL_ENV" } else { "✗ No venv active" }

# List installed packages
pip list

# Show environment variables
dir env: | grep -i gemini

# Kill Streamlit (if it hangs)
Stop-Process -Name streamlit -Force
```

---

## Support / Troubleshooting

If you hit an error not listed here:

1. Copy the **full error message** (from terminal or Streamlit UI).
2. Check your `.env` file: `type .\.env` (mask your API key).
3. Run diagnostics: `python -V; pip list | grep -E 'streamlit|langchain|chromadb|google'`
4. Check internet connectivity: `Test-NetConnection aistudio.google.com -Port 443`

---

## 📚 Resources

- Gemini API: https://aistudio.google.com/
- Streamlit Docs: https://docs.streamlit.io/
- LangChain: https://python.langchain.com/
- ChromaDB: https://docs.trychroma.com/

database ' POstsql

create new dataabse name Rishan

CREATE TABLE IF NOT EXISTS users (
id SERIAL PRIMARY KEY,
email VARCHAR(320) UNIQUE NOT NULL,
display_name VARCHAR(120) NOT NULL DEFAULT 'User',
password_hash VARCHAR(255) NOT NULL,
is_admin BOOLEAN DEFAULT FALSE,
is_active BOOLEAN DEFAULT TRUE
);
