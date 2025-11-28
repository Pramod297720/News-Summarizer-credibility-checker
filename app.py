
import pandas as pd
import streamlit as st

from credibility import (
    analyze_bias,
    build_credibility_assessment,
    evaluate_cross_source_support,
    estimate_source_reliability,
    run_fact_check,
)
from news_utils import extract_article_text, normalize_unicode
from translation_utils import normalize_lang_code, translate_text, translation_available
from summarizer import summarize_article
from vector_store import add_to_db, get_similar_articles
from auth import load_users, save_users, create_user, verify_user

st.set_page_config(
    page_title="AI News Credibility Radar",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

def require_auth():
    if "user" not in st.session_state:
        st.session_state["user"] = None
    if st.session_state["user"]:
        with st.sidebar:
            st.write(f"Signed in as {st.session_state['user']}")
            if st.button("Sign out"):
                st.session_state["user"] = None
                st.experimental_rerun()
        return True
    tabs = st.tabs(["Sign In", "Sign Up"])
    with tabs[0]:
        u = st.text_input("Username")
        p = st.text_input("Password", type="password")
        if st.button("Sign in", type="primary"):
            if verify_user(u, p):
                st.session_state["user"] = u
                st.experimental_rerun()
            else:
                st.error("Invalid credentials")
    with tabs[1]:
        nu = st.text_input("New username")
        npw = st.text_input("New password", type="password")
        if st.button("Create account"):
            ok = create_user(nu, npw)
            if ok:
                st.success("Account created. You can sign in now.")
            else:
                st.error("Username already exists")
    st.stop()

def credibility_badge(score: float, label: str):
    tone = "trusted"
    status = "Low risk — generally reliable."
    if score < 55:
        tone = "alert"
        status = "High risk — treat as potentially misleading."
    elif score < 75:
        tone = "review"
        status = "Medium risk — verify details manually."

    st.markdown(
        f"""
        <div class="cred-score" data-tone="{tone}">
            <div class="cred-score__value">{score:.1f} / 100</div>
            <div class="cred-score__label">{label}</div>
            <p class="cred-score__status">{status}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_summary_card(summary: str):
    clean_lines = [line.strip("• ").rstrip() for line in summary.splitlines() if line.strip()]
    if len(clean_lines) > 1:
        summary_html = "<ul>" + "".join(f"<li>{line}</li>" for line in clean_lines) + "</ul>"
    else:
        summary_html = clean_lines[0] if clean_lines else "Summary unavailable."
    st.markdown(
        f"<div class='summary-card'>{summary_html}</div>",
        unsafe_allow_html=True,
    )


def build_summary_variants(summary: str, detected_language: str) -> dict[str, str]:
    source_lang = normalize_lang_code(detected_language, default="auto")
    source_lang = "auto" if source_lang in {"unknown", "", None} else source_lang
    return {
        "ne": summary if source_lang == "ne" else translate_text(summary, "ne", source_lang),
        "en": summary if source_lang == "en" else translate_text(summary, "en", source_lang),
    }


require_auth()
st.markdown(
    """
    <style>
        :root {
            --surface: #ffffff;
            --surface-alt: #f5f7ff;
            --card: #ffffff;
            --card-border: rgba(15,23,42,0.08);
            --text-primary: #0f172a;
            --text-secondary: #475569;
            --brand: #1c4be7;
            --brand-soft: #e8edff;
        }
        .stApp, .stApp header {
            background: radial-gradient(circle at 10% 20%, #f5f6ff 0%, #fefefe 45%, #eef2ff 100%);
            color: var(--text-primary);
        }
        .stMarkdown, .stMarkdown p, .stMarkdown span, .stMarkdown li {
            color: var(--text-primary);
        }
        .hero-card {
            background: linear-gradient(120deg, #1c4be7, #6f9bf3);
            padding: 32px;
            border-radius: 24px;
            color: #fff;
            margin-bottom: 24px;
            box-shadow: 0 20px 45px rgba(28,75,231,0.25);
        }
        .hero-card h1 {
            margin-bottom: 10px;
        }
        .metric-card {
            background: var(--card);
            padding: 20px;
            border-radius: 18px;
            border: 1px solid var(--card-border);
            box-shadow: 0 10px 30px rgba(15,23,42,0.08);
            height: 100%;
        }
        .metric-card h3 {
            margin: 4px 0;
            font-size: 1.75rem;
            color: var(--text-primary);
        }
        .metric-card span {
            text-transform: uppercase;
            font-size: 0.75rem;
            color: #64748b;
            letter-spacing: 0.04em;
        }
        .chip {
            display: inline-block;
            padding: 4px 12px;
            border-radius: 999px;
            background: rgba(28,75,231,0.12);
            color: var(--brand);
            margin: 0 6px 6px 0;
            font-size: 0.85rem;
        }
        .evidence-card {
            background: var(--card);
            border-radius: 16px;
            padding: 18px;
            border: 1px solid var(--card-border);
            margin-bottom: 14px;
            box-shadow: 0 12px 26px rgba(15,23,42,0.07);
            color: var(--text-primary);
        }
        .evidence-card small {
            color: var(--text-secondary);
        }
        .fact-card {
            border-left: 4px solid #0ea5e9;
            padding-left: 12px;
            margin-bottom: 12px;
            background: var(--surface);
            color: var(--text-primary);
        }
        .summary-card {
            background: var(--card);
            border-radius: 18px;
            border: 1px solid var(--card-border);
            padding: 20px;
            box-shadow: 0 12px 24px rgba(15,23,42,0.06);
            line-height: 1.6;
            color: var(--text-primary);
        }
        .summary-card ul {
            margin: 0;
            padding-left: 1.1rem;
        }
        .summary-card li {
            margin-bottom: 6px;
        }
        .cred-score {
            border-radius: 20px;
            padding: 20px;
            margin: 12px 0 24px;
            border: 1px solid var(--card-border);
            background: var(--card);
            box-shadow: inset 0 0 0 1px rgba(255,255,255,0.2), 0 16px 32px rgba(15,23,42,0.08);
        }
        .cred-score__value {
            font-size: 2rem;
            font-weight: 700;
            color: var(--text-primary);
        }
        .cred-score__label {
            font-size: 1.1rem;
            font-weight: 600;
            margin-top: 6px;
        }
        .cred-score__status {
            margin: 6px 0 0;
            color: var(--text-secondary);
        }
        .stCaption, .stCaption p, .stCaption span {
            color: var(--text-secondary) !important;
        }
        [data-baseweb="tab-panel"] {
            background: transparent;
            color: var(--text-primary);
        }
        .cred-score[data-tone="trusted"] {
            border-color: rgba(34,197,94,0.4);
            background: linear-gradient(135deg, #ecfdf5, #ffffff);
        }
        .cred-score[data-tone="review"] {
            border-color: rgba(245,158,11,0.4);
            background: linear-gradient(135deg, #fff7ed, #ffffff);
        }
        .cred-score[data-tone="alert"] {
            border-color: rgba(248,113,113,0.5);
            background: linear-gradient(135deg, #fef2f2, #ffffff);
        }
        /* Tabs */
        div[data-baseweb="tab-list"] > div {
            gap: 6px;
        }
        button[data-baseweb="tab"] {
            border-radius: 999px;
            padding: 8px 18px;
            color: var(--text-secondary);
            font-weight: 600;
        }
        button[aria-selected="true"][data-baseweb="tab"] {
            background: var(--brand-soft);
            color: var(--brand);
        }
        /* Streamlit alerts */
        div[data-baseweb="notification"] {
            border-radius: 16px;
            border: 1px solid var(--card-border);
            background: var(--surface);
            color: var(--text-primary);
        }
    </style>
    """,
    unsafe_allow_html=True,
)


def metric_card(title: str, value: str, caption: str):
    st.markdown(
        f"""
        <div class="metric-card">
            <span>{title}</span>
            <h3>{value}</h3>
            <p style="color:#475569;margin:0;">{caption}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


with st.sidebar:
    st.header("How this radar works")
    st.write(
        """
        - Gemini summarizes the article & extracts tone signals.
        - Google Fact Check API (optional) surfaces reviewed claims.
        - LangChain + Chroma store Nepali reference articles for cross-source evidence.
        - All signals are blended into a transparent credibility score.
        """
    )
    st.success("Set `GEMINI_API_KEY` to enable Gemini models.")
    st.info("Optional: `GOOGLE_FACT_CHECK_API_KEY` for live fact-check claims.")

st.markdown(
    """
    <div class="hero-card">
        <p style="opacity:0.85;text-transform:uppercase;letter-spacing:0.18em;font-size:0.8rem;">AI-driven Nepali Media Intelligence</p>
        <h1>News Credibility Checker</h1>
        <p style="max-width:720px;font-size:1.05rem;">
            Paste any article URL to generate explainable summaries, cross-source corroboration
            and bias diagnostics—built for Nepali fact-check teams and civic researchers.
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)

input_col, action_col = st.columns([4, 1])
url = input_col.text_input(
    "Enter a news article URL",
    placeholder="https://www.onlinekhabar.com/...",
)
analyze = action_col.button("Run credibility scan", type="primary", use_container_width=True)

if analyze:
    article = extract_article_text(url)
    content = article.get("text", "")
    content = normalize_unicode(content)

    if not content:
        st.error("❌ Could not extract article content. Please verify the URL.")
    else:
        st.toast("Article captured. Running analysis pipeline...", icon="🛰️")
        st.caption(
            f"Source: {article.get('source_domain')} · Language detected: {article.get('language')} · Publish date: {article.get('publish_date') or 'N/A'}"
        )

        with st.spinner("Searching similar Nepali sources..."):
            related = get_similar_articles(content, k=4)

        with st.spinner("Summarizing via Gemini..."):
            summary = summarize_article(content, language_hint=article.get("language", "ne"))
            summary = normalize_unicode(summary)

        with st.spinner("Running fact-check APIs & scoring credibility..."):
            bias_result = analyze_bias(content, article.get("language", "ne"))
            fact_check = run_fact_check(article.get("title"), article.get("language", "ne"))
            cross_support = evaluate_cross_source_support(related)
            credibility = build_credibility_assessment(bias_result, cross_support, fact_check)

        stats_cols = st.columns(3)
        with stats_cols[0]:
            metric_card(
                "Credibility score",
                f"{credibility['overall_score']} / 100",
                credibility["label"],
            )
        with stats_cols[1]:
            metric_card(
                "Bias level",
                bias_result["label"],
                f"Risk {round(bias_result['bias_ratio'] * 100, 1)}%",
            )
        with stats_cols[2]:
            metric_card(
                "Cross-source verdict",
                cross_support["label"],
                f"{round(cross_support['score'] * 100, 1)}% trusted sources",
            )

        overview_tab, credibility_tab, evidence_tab, fact_tab = st.tabs(
            ["📝 Summary", "📊 Credibility Radar", "🔗 Evidence", "🕵️ Fact-checks"]
        )

        with overview_tab:
            st.subheader("Executive summary")
            summary_variants = build_summary_variants(summary, article.get("language"))
            summary_tabs = st.tabs(["नेपाली", "English"])
            with summary_tabs[0]:
                render_summary_card(summary_variants["ne"])
            with summary_tabs[1]:
                render_summary_card(summary_variants["en"])
            credibility_badge(float(credibility["overall_score"]), credibility["label"])
            meta_cols = st.columns(3)
            meta_cols[0].markdown(f"**Language:** {article.get('language')}")
            meta_cols[1].markdown(f"**Authors:** {', '.join(article.get('authors', [])[:2]) or 'Unknown'}")
            meta_cols[2].markdown(f"**Keywords:** {', '.join(article.get('keywords', [])[:4]) or '—'}")

        with credibility_tab:
            st.subheader("Credibility components")
            chart_df = pd.DataFrame(
                {
                    "dimension": ["Fact-check", "Cross-source", "Bias health"],
                    "score": [
                        credibility["components"]["fact_check"],
                        credibility["components"]["cross_source"],
                        credibility["components"]["bias_health"],
                    ],
                }
            )
            st.bar_chart(chart_df, x="dimension", y="score", use_container_width=True)

            st.markdown("#### Bias & tone analysis")
            st.write(f"Bias level: **{bias_result['label']}**")
            st.write(f"Sensational / bias risk: {round(bias_result['bias_ratio'] * 100, 1)}%")

            if bias_result["sensational_terms"]:
                st.write("Sensational language spotted:")
                st.markdown("".join(f"<span class='chip'>{term}</span>" for term in bias_result["sensational_terms"]), unsafe_allow_html=True)

            if bias_result["bias_terms"]:
                st.write("Loaded terms spotted:")
                st.markdown("".join(f"<span class='chip'>{term}</span>" for term in bias_result["bias_terms"]), unsafe_allow_html=True)

            if not (bias_result["sensational_terms"] or bias_result["bias_terms"]):
                st.success("No obvious sensational or biased terms detected.")

        with evidence_tab:
            st.subheader("Cross-source evidence")
            if not related:
                st.info("Vector store has no similar articles yet. Add more Nepali sources to improve cross-checking.")
            else:
                try:
                    # Translation is disabled by default to prevent UI freezing
                    st.caption("📌 Showing evidence in original language (translation disabled to prevent slowdowns)")
                    
                    if not related:
                        st.warning("No similar articles found.")
                    else:
                        for doc in related:
                            try:
                                meta = doc.metadata or {}
                                domain = meta.get("source_domain", "Unknown")
                                source_score = meta.get("source_score")
                                
                                if source_score is None:
                                    source_score = estimate_source_reliability(domain)
                                
                                reliability = round(source_score * 100, 1) if source_score else 50
                                
                                # Use snippet in original language (no translation blocking)
                                snippet = normalize_unicode((doc.page_content or "")[:280])
                                
                                title = normalize_unicode(meta.get("title", "Unknown title"))
                                st.markdown(
                                    f"""
                                    <div class="evidence-card">
                                        <strong>{title}</strong><br>
                                        <small>{domain or 'Unknown source'} · reliability {reliability}%</small>
                                        <p style="margin-top:8px;color:#475569;">{snippet}...</p>
                                    </div>
                                    """,
                                    unsafe_allow_html=True,
                                )
                            except Exception as e:
                                st.warning(f"⚠️ Error rendering evidence card: {str(e)[:100]}")
                                continue
                    
                    # Optional: Show link to enable translation if user wants it (expert mode)
                    with st.expander("🔧 Advanced: Enable bilingual evidence (slower, optional)"):
                        st.info(
                            "Bilingual evidence translation is **disabled by default** because GoogleTranslator blocks the UI. "
                            "To enable: set `ENABLE_TRANSLATION=true` in `.env` file, then restart the app. "
                            "⚠️ This may cause the app to freeze for a few seconds per translation."
                        )
                except Exception as e:
                    st.error(f"❌ Cross-source evidence error: {str(e)}")

        with fact_tab:
            st.subheader("Fact-check signals")
            if fact_check["status"] == "skipped":
                st.info("Fact-check API key not configured. Set `GOOGLE_FACT_CHECK_API_KEY` to enable live verification.")
            elif not fact_check["claims"]:
                st.warning("No fact-check results were found for this claim.")
            else:
                for claim in fact_check["claims"]:
                    st.markdown(
                        f"""
                        <div class="fact-card">
                            <strong>{claim['text']}</strong>
                            <p>Claimant: {claim.get('claimant') or 'Unknown'} · Reviewer: {claim['reviewer']} ({claim['rating']})</p>
                            <a href="{claim['url']}" target="_blank">Read review ↗</a>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

        metadata = {
            "url": article.get("url"),
            "language": article.get("language"),
            "source_domain": article.get("source_domain"),
            "source_score": estimate_source_reliability(article.get("source_domain")),
        }
        add_to_db(article.get("title", url), content, metadata)
