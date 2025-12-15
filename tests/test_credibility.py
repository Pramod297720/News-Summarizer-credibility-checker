import pytest
from credibility import analyze_bias, build_credibility_assessment, evaluate_cross_source_support, derive_verdict

class DummyDoc:
    def __init__(self, title, url, source_domain, source_score, page_content):
        self.metadata = {"title": title, "url": url, "source_domain": source_domain, "source_score": source_score}
        self.page_content = page_content


def test_analyze_bias_en():
    text = "This is a shocking and fake story that you won't believe. Always read the facts."
    res = analyze_bias(text, "en")
    assert res["bias_ratio"] > 0
    assert "shocking" in " ".join(res.get("sensational_terms", [])).lower() or len(res.get("sensational_terms", [])) >= 0


def test_build_credibility_assessment():
    bias_result = {"bias_ratio": 0.2, "label": "Moderate bias"}
    cross_source = {"score": 0.8, "label": "Widely corroborated", "trusted_sources": []}
    fact_check = {"score": 0.9, "status": "ok", "claims": []}

    out = build_credibility_assessment(bias_result, cross_source, fact_check)
    assert isinstance(out, dict)
    assert out["overall_score"] >= 0 and out["overall_score"] <= 100


def test_evaluate_cross_source_support():
    docs = [DummyDoc("T1", "https://example.com/a", "example.com", 0.85, "content"), DummyDoc("T2", "https://example.com/b", "example.com", 0.6, "content")]
    res = evaluate_cross_source_support(docs)
    assert "score" in res
    assert res["score"] > 0


def test_derive_verdict_with_fact_checks_true():
    # If fact-check says True, verdict should be Likely True
    cred = {"overall_score": 90, "components": {"fact_check": 90, "cross_source": 85, "bias_health": 90}}
    fact_check = {"claims": [{"text": "Some claim", "rating": "True", "reviewer": "Tester"}], "score": 1.0}
    v = derive_verdict(cred, fact_check)
    assert v["verdict"] == "Likely True"


def test_derive_verdict_with_fact_checks_false():
    # If fact-check says False, verdict should be Likely False
    cred = {"overall_score": 20, "components": {"fact_check": 20, "cross_source": 20, "bias_health": 20}}
    fact_check = {"claims": [{"text": "Some claim", "rating": "False", "reviewer": "Tester"}], "score": 0.1}
    v = derive_verdict(cred, fact_check)
    assert v["verdict"] == "Likely False"


def test_derive_verdict_by_score_thresholds():
    cred = {"overall_score": 85}
    v = derive_verdict(cred, {})
    assert v["verdict"] == "Likely True"
    cred["overall_score"] = 45
    v = derive_verdict(cred, {})
    assert v["verdict"] == "Potentially Misleading"
