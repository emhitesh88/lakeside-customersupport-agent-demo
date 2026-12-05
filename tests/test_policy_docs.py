from data.policy_text import POLICIES, REMEDY_RULES, chunk_policies
from data.policy_docs import render_pdf


def test_five_policies():
    assert set(POLICIES) == {"Returns & Refunds", "Shipping & Delays", "Warranty", "Premium Membership", "Store Credit Terms"}


def test_remedy_rules_cover_spec_values():
    r = REMEDY_RULES.lower()
    assert "damaged" in r and "100%" in r
    assert "premium" in r and "10%" in r
    assert "5 days" in r and "15%" in r
    assert "$150" in r


def test_no_vip_wording():
    text = (REMEDY_RULES + " ".join(POLICIES.values())).upper()
    assert "VIP" not in text


def test_chunks_have_doc_and_text():
    rows = chunk_policies()
    assert len(rows) >= len(POLICIES)
    assert {r["doc"] for r in rows} == set(POLICIES)
    assert all(r["text"].strip() for r in rows)


def test_render_pdf_bytes(tmp_path):
    path = render_pdf("Warranty", POLICIES["Warranty"], tmp_path)
    assert path.read_bytes()[:4] == b"%PDF"
