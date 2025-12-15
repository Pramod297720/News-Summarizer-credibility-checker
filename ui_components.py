import html
import re
import streamlit as st
from typing import Dict, List, Optional

from translation_utils import normalize_lang_code, translate_text, translation_available
from credibility import derive_verdict, estimate_source_reliability


def metric_card(title: str, value: str, caption: str, icon: str = ""):
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-card-title">{html.escape(title)}</div>
            <div class="metric-card-value">
                {html.escape(value)} {'<span style="font-size:1.2rem;margin-left:4px;">'+icon+'</span>' if icon else ''}
            </div>
            <div class="metric-card-caption">{html.escape(caption)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def credibility_badge(score: float, label: str):
    tone = "trusted"
    status = "Low risk — generally reliable."
    if score < 30:
        tone = "alert"
        status = "High risk — treat as potentially misleading. Avoid sharing until verified."
    elif score <= 60:
        tone = "review"
        status = "Medium risk — verify manually."

    st.markdown(
        f"""
        <div class="cred-score" data-tone="{tone}">
            <div class="cred-score__value">{score:.1f} / 100</div>
            <div class="cred-score__label">{html.escape(label)}</div>
            <p class="cred-score__status">{html.escape(status)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_summary_card(summary: str):
    clean_lines = [ln.strip("• ").strip() for ln in (summary or "").splitlines() if ln.strip()]
    if len(clean_lines) > 1:
        html_lines = "".join(f"<li>{html.escape(ln)}</li>" for ln in clean_lines)
        summary_html = f"<ul>{html_lines}</ul>"
    else:
        summary_html = html.escape(clean_lines[0]) if clean_lines else "Summary unavailable."
    st.markdown(f"<div class='summary-card'>{summary_html}</div>", unsafe_allow_html=True)


def build_summary_variants(summary: str, detected_language: str) -> Dict[str, str]:
    src = normalize_lang_code(detected_language, default="auto")
    src = "auto" if src in {"unknown", "", None} else src
    can_tx = translation_available()
    return {
        "ne": summary if src == "ne" or not can_tx else translate_text(summary, "ne", src),
        "en": summary if src == "en" or not can_tx else translate_text(summary, "en", src),
    }


def label_from_score(score: float) -> str:
    if score < 30:
        return "Low credibility"
    if score <= 60:
        return "Medium credibility"
    return "High credibility"


def reliability_label(score: float) -> str:
    if score >= 0.8:
        return "🟢 Mainstream / high-trust"
    if score >= 0.55:
        return "🟡 Mixed / medium trust"
    return "🔴 Low-trust / fringe"


def extract_flagged_sentences(content: str, bias_result: Dict, max_sentences: int = 4) -> List[str]:
    terms = (bias_result.get("sensational_terms") or []) + (bias_result.get("bias_terms") or [])
    if not content or not terms:
        return []
    sentences = re.split(r"[।.!?]\s+", content)
    flagged: List[str] = []
    for s in sentences:
        s_clean = s.strip()
        if not s_clean:
            continue
        if any(t in s_clean for t in terms):
            flagged.append(s_clean)
        if len(flagged) >= max_sentences:
            break
    return flagged


def render_verdict_card(cred_for_verdict: Dict, fact_check: Dict, cross_support: Dict, bias_result: Dict):
    verdict = derive_verdict(cred_for_verdict, fact_check)

    color = "#10b981"
    if verdict["verdict"] in {"Needs manual review", "Potentially Misleading"}:
        color = "#f59e0b"
    elif verdict["verdict"] == "Likely False":
        color = "#ef4444"

    emoji = "⚠️"
    if verdict["verdict"] == "Likely True":
        emoji = "✅"
    elif verdict["verdict"] == "Likely False":
        emoji = "❌"

    reasons: List[str] = []
    if fact_check and fact_check.get("claims"):
        c = fact_check["claims"][0]
        reviewer = c.get("reviewer") or "Fact-checker"
        reasons.append(f"Fact-check verdict: {c.get('rating','Unknown')} ({reviewer})")
    else:
        reasons.append("No explicit fact-check article found for this claim.")

    if cross_support:
        cs_score = int((cross_support.get("score", 0)) * 100)
        trusted = cross_support.get("trusted_sources") or []
        if trusted:
            reasons.append(f"Cross-source corroboration: {cs_score}% trust ({', '.join(trusted[:3])})")
        else:
            reasons.append(f"Cross-source corroboration score: {cs_score}% (no trusted sources).")

    if bias_result:
        terms = (bias_result.get("sensational_terms") or []) + (bias_result.get("bias_terms") or [])
        if terms:
            reasons.append("Loaded / sensational terms detected: " + ", ".join(terms[:5]))
        else:
            reasons.append("No prominent sensational or loaded terms detected.")

    reasons_html = "".join(f"<li>{html.escape(r)}</li>" for r in reasons)

    st.markdown(
        f"""
        <div style="border-radius:16px;padding:16px 18px;border-left:6px solid {color};
                    background:linear-gradient(90deg,{color}10,transparent);">
            <h3 style="margin:0 0 4px 0;color:{color};font-weight:800;font-size:1.1rem;">
                {emoji} {html.escape(verdict['verdict'])}
            </h3>
            <p style="margin:0;font-size:0.9rem;">Confidence: {verdict['confidence']}%</p>
            <p style="margin:6px 0 6px 0;font-size:0.92rem;color:var(--text-secondary);">
                {html.escape(verdict['reason'])}
            </p>
            <ul style="margin:0;padding-left:1.1rem;font-size:0.9rem;color:var(--text-secondary);">
                {reasons_html}
            </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_news_card(article: Dict):
    title = html.escape(article.get("title", "No title"))
    desc = html.escape((article.get("description") or "")[:200])
    link = article.get("link") or "#"
    source = html.escape(article.get("source") or "Unknown")
    pub = (article.get("pubDate") or "")[:10] or "N/A"

    st.markdown(
        f"""
        <div class="news-card" onclick="window.open('{html.escape(link)}','_blank')" >
            <h3>{title}</h3>
            <p>{desc}...</p>
            <div class="news-meta">
                <strong>{source}</strong> · {pub}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_tts_controls(summary_en: str, summary_ne: str):
    def _js_escape(txt: str) -> str:
        return (txt or "").replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")

    safe_en = _js_escape(summary_en or "No summary available for this article.")
    safe_ne = _js_escape(summary_ne or "यस समाचारको सार उपलब्ध छैन।")

    tts_html = f"""
    <div style="font-size:0.9rem;">
        <p><strong>Voice explanation of this article</strong></p>
        <div style="display:flex;gap:8px;margin-bottom:6px;flex-wrap:wrap;">
            <button id="play_en" style="padding:4px 10px;border-radius:6px;border:1px solid #cbd5e1;background:#e5e7eb;cursor:pointer;">
                Play in English
            </button>
            <button id="play_ne" style="padding:4px 10px;border-radius:6px;border:1px solid #cbd5e1;background:#e5e7eb;cursor:pointer;">
                नेपालीमा सुन्नुहोस्
            </button>
            <button id="stop_tts" style="padding:4px 10px;border-radius:6px;border:1px solid #cbd5e1;background:#fee2e2;cursor:pointer;">
                Stop voice
            </button>
        </div>
        <p style="margin:0;color:#64748b;font-size:0.8rem;">
            Audio runs in your browser only. You can switch language any time and stop playback instantly.
        </p>

        <script>
        (function() {{
            try {{
                var enText = "{safe_en}";
                var neText = "{safe_ne}";
                var synth = window.speechSynthesis || null;

                if (!synth) {{
                    console.warn("speechSynthesis not available in this browser.");
                    return;
                }}

                function speak(text, langHint) {{
                    if (!synth || !text) return;
                    synth.cancel();

                    var utterance = new SpeechSynthesisUtterance(text);
                    var voices = synth.getVoices ? synth.getVoices() : [];
                    var match = null;

                    if (voices && voices.length) {{
                        if (langHint === "ne") {{
                            match = voices.find(v => v.lang && v.lang.toLowerCase().startsWith("ne"));
                            if (!match) match = voices.find(v => v.lang && v.lang.toLowerCase().startsWith("hi"));
                            if (!match) match = voices.find(v => v.lang && v.lang.toLowerCase().indexOf("en") === -1);
                        }} else if (langHint === "en") {{
                            match = voices.find(v => v.lang && v.lang.toLowerCase().startsWith("en"));
                        }}
                        if (!match) match = voices[0];
                        utterance.voice = match;
                    }}

                    if (langHint === "en") utterance.lang = "en-US";
                    utterance.rate = 0.95;
                    synth.speak(utterance);
                }}

                var playEn = document.getElementById("play_en");
                var playNe = document.getElementById("play_ne");
                var stopBtn = document.getElementById("stop_tts");

                if (playEn) playEn.onclick = function() {{ speak(enText, "en"); }};
                if (playNe) playNe.onclick = function() {{ speak(neText, "ne"); }};
                if (stopBtn) stopBtn.onclick = function() {{ synth.cancel(); }};

                if (synth.onvoiceschanged !== undefined) {{
                    synth.onvoiceschanged = function() {{ synth.getVoices(); }};
                }}
            }} catch (e) {{
                console.error(e);
            }}
        }})();
        </script>
    </div>
    """
    st.components.v1.html(tts_html, height=160)
