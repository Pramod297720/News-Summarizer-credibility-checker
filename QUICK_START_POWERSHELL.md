# ⚡ Quick Reference: Running the App on Windows PowerShell

## TL;DR - 5 Steps

```powershell
# Step 1: Allow scripts
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process

# Step 2: Create & activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Step 3: Install dependencies
python -m pip install --upgrade pip
pip install -r requirements.txt

# Step 4: Get API key and create .env
# Go to https://aistudio.google.com/app/apikeys
# Create file: .env
# Add line: GEMINI_API_KEY=your_key_here

# Step 5: Run the app
python -m streamlit run app.py
# Opens at: http://localhost:8501
```

---

## One-Liner Verification

```powershell
# Check if everything is installed
python -c "import streamlit, chromadb, langchain, google.generativeai; print('✓ All good!')"
```

---

## Shortcuts

| Task | Command |
|------|---------|
| Activate venv | `.\.venv\Scripts\Activate.ps1` |
| Deactivate venv | `deactivate` |
| Check Python | `python -V` |
| Check pip | `pip --version` |
| Install one package | `pip install package_name` |
| Run diagnostic | `python diagnose.py` |
| Launch app | `python -m streamlit run app.py` |
| View installed packages | `pip list` |
| Kill stuck Streamlit | `Stop-Process -Name streamlit -Force` |

---

## Common Errors & Fixes

### Error: "streamlit is not recognized"
```powershell
# Make sure venv is activated (should see (.venv) in prompt)
.\.venv\Scripts\Activate.ps1

# If it's activated, use:
python -m streamlit run app.py
```

### Error: "GEMINI_API_KEY is required"
```powershell
# Option 1: Create .env file (best practice)
@'
GEMINI_API_KEY=your_key_here
'@ > .env

# Option 2: Set temporarily
$env:GEMINI_API_KEY = "your_key_here"

# Then run app
python -m streamlit run app.py
```

### Error: "No module named pip"
```powershell
# Reinstall pip
python -m ensurepip --upgrade
python -m pip install --upgrade pip
```

### Error: "torch installation fails / hangs"
```powershell
# Use CPU-only version (much smaller)
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
```

### Error: "deep-translator not found" (in cross-source evidence tab)
```powershell
# Optional - app still works without it (English only)
pip install deep-translator
```

---

## File Locations

```powershell
# View .env file
type .\.env

# Check venv location
echo $env:VIRTUAL_ENV

# List files
ls -la

# View requirements.txt
type .\requirements.txt
```

---

## Get Help

1. **Windows setup issues?** → Read `SETUP_GUIDE.md`
2. **Check environment** → Run `python diagnose.py`
3. **General troubleshooting** → See `README.md` section "Windows PowerShell Troubleshooting"
4. **API key help** → Visit https://aistudio.google.com/app/apikeys

---

## Pro Tips

- Keep `.env` file in project root (git-ignored by default)
- Create a PowerShell profile alias: `Set-Alias -Name 'newsapp' -Value 'python -m streamlit run app.py'`
- Clear browser cache if UI doesn't update: `Ctrl+Shift+Delete` in browser
- To seed articles faster, paste 5+ Nepali news URLs in succession
- Monitor Gemini API usage at: https://aistudio.google.com/app/usage

