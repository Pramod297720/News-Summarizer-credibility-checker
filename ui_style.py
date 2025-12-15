import streamlit as st


def apply_global_style():
    st.markdown(
        """
        <style>
            :root {
                --surface: #f9fafb;
                --card: #ffffff;
                --card-border: rgba(15,23,42,0.08);
                --text-primary: #0f172a;
                --text-secondary: #64748b;
                --brand: #2563eb;
                --brand-soft: #dbeafe;
            }

            [data-theme="dark"] {
                --surface: #020617;
                --card: #020617;
                --card-border: rgba(148,163,184,0.35);
                --text-primary: #e5e7eb;
                --text-secondary: #9ca3af;
                --brand: #60a5fa;
                --brand-soft: rgba(37,99,235,0.2);
            }

            body, .stApp {
                background: radial-gradient(circle at 0% 0%, #e0f2fe 0, #f9fafb 45%, #e5e7eb 100%);
            }

            [data-theme="dark"] .stApp {
                background: radial-gradient(circle at 0% 0%, #020617 0, #020617 30%, #020617 100%);
            }

            .hero-main {
                background: linear-gradient(135deg, #1d4ed8, #7c3aed);
                border-radius: 22px;
                padding: 24px 26px;
                color: #fff;
                box-shadow: 0 24px 60px rgba(15,23,42,0.35);
                margin-bottom: 18px;
            }

            .hero-main h1 {
                margin: 0 0 6px 0;
                font-size: 2.1rem;
                font-weight: 800;
            }

            .hero-main p {
                margin: 0 0 10px 0;
                font-size: 0.98rem;
                opacity: 0.96;
            }

            .metric-card {
                background: var(--card);
                border-radius: 18px;
                border: 1px solid var(--card-border);
                padding: 16px 18px 14px;
                box-shadow: 0 12px 30px rgba(15,23,42,0.08);
            }

            .metric-card-title {
                font-size: 0.8rem;
                text-transform: uppercase;
                letter-spacing: 0.08em;
                color: var(--text-secondary);
            }

            .metric-card-value {
                font-size: 1.7rem;
                font-weight: 800;
                color: var(--text-primary);
            }

            .metric-card-caption {
                font-size: 0.88rem;
                color: var(--text-secondary);
            }

            .summary-card {
                background: var(--card);
                border-radius: 18px;
                border: 1px solid var(--card-border);
                padding: 18px;
                box-shadow: 0 12px 25px rgba(15,23,42,0.12);
                font-size: 0.98rem;
                color: var(--text-primary);
            }

            .summary-card ul {
                margin: 0;
                padding-left: 1.1rem;
            }

            .summary-card li {
                margin-bottom: 6px;
                line-height: 1.4;
            }

            .chip {
                display: inline-block;
                padding: 4px 10px;
                border-radius: 999px;
                background: var(--brand-soft);
                color: var(--brand);
                font-size: 0.8rem;
                margin: 0 6px 6px 0;
            }

            .news-card {
                background: var(--card);
                border-radius: 14px;
                border: 1px solid var(--card-border);
                padding: 12px 14px;
                margin-bottom: 10px;
                box-shadow: 0 8px 20px rgba(15,23,42,0.08);
                cursor: pointer;
            }

            .news-card h3 {
                margin: 0 0 4px 0;
                font-size: 1rem;
                color: var(--text-primary);
            }

            .news-card p {
                margin: 0 0 6px 0;
                font-size: 0.9rem;
                color: var(--text-secondary);
            }

            .news-meta {
                font-size: 0.78rem;
                color: var(--text-secondary);
            }
            .news-card a:hover { text-decoration: underline !important; }

        </style>
        """,
        unsafe_allow_html=True,
    )
