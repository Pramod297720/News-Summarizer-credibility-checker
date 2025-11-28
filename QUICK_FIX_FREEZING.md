# ⚡ QUICK FIX SUMMARY - Cross-Source Evidence Freezing

## What Was Wrong ❌
Clicking "English" in the cross-source evidence tab made the app freeze for 10-30 seconds because:
- Translation library was making slow network requests
- Streamlit UI froze while waiting for translations
- Each of 4 snippets took 2-5 seconds to translate = 8-20 second freeze

## What We Fixed ✅

### 1. Disabled Translation by Default
- **Before:** App tried to translate all snippets automatically
- **After:** Translation is OFF by default, evidence shown in original language

### 2. Removed the Freezing "English" Button
- **Before:** Clicking "English" triggered blocking translation calls
- **After:** No language selection button - snippets display instantly

### 3. Made Translation Optional (Expert Mode)
- Added expander menu for advanced users: "🔧 Advanced: Enable bilingual evidence (slower, optional)"
- Users who want translation can enable it in `.env` with `ENABLE_TRANSLATION=true`

## Test It Now ✅

```powershell
# 1. Run the app
python -m streamlit run app.py

# 2. Paste an article URL and click "Run credibility scan"

# 3. Go to "🔗 Evidence" tab

# 4. Cross-source evidence should appear INSTANTLY
# ✓ No more freezing!
# ✓ No language buttons
# ✓ Snippets shown in original language
```

## Files Changed

```
translation_utils.py  → Added ENABLE_TRANSLATION env var, early return if disabled
app.py                → Removed language radio button, show snippets as-is
.env                  → Added ENABLE_TRANSLATION=false setting
```

## If You Liked Bilingual Snippets (Optional)

```powershell
# 1. Edit .env
$env:ENABLE_TRANSLATION = "true"

# 2. Restart app
python -m streamlit run app.py

# ⚠️ Warning: App will be slower (2-5 second freeze per article)
# ✓ Evidence will show in English
```

## The Technical Problem (If You're Curious)

GoogleTranslator makes HTTP requests that block the entire UI:
```python
snippet = translate_text(snippet, "en", source_lang)  # ⏳ THIS FREEZES for 5 seconds
```

Solution: Don't call it by default.

```python
if ENABLE_TRANSLATION:  # Only if user explicitly enabled
    snippet = translate_text(snippet, "en", source_lang)
else:
    # Use snippet as-is - INSTANT
    pass
```

---

## ✅ YOU'RE ALL SET

Run the app and enjoy the **instant** cross-source evidence tab!

```powershell
python -m streamlit run app.py
```

No more freezing. No more restarting. Just fast, responsive evidence display.

---

For full details, see: `BUG_FIX_TRANSLATION_FREEZE.md`
