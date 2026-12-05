"""Lakeside Outfitters policy text: single source for PDFs, search chunks and the refund_policy skill."""
from __future__ import annotations

REMEDY_RULES = """\
Lakeside Outfitters remedy rules (apply in order):
1. Damaged on arrival: offer a free replacement or 100% store credit; a refund to the original payment method is given only if the customer asks for it. Photo evidence is required within 30 days of delivery.
2. Premium members: add a 10% goodwill store credit on top of any remedy for a damaged or late order.
3. Late delivery: if a shipment arrives more than 5 days after the promised date, offer 15% of the order value as store credit.
4. Approval: any single store credit above $150 needs approval from a Customer Care Lead before it is issued.
5. Always check the customer's saved preference (refund vs store credit) before proposing a remedy, and cite the policy document you used.
"""

POLICIES: dict[str, str] = {
    "Returns & Refunds": """\
Customers may return unused items within 60 days of delivery for a full refund or store credit.
Items that arrive damaged are covered in full: the customer may choose a free replacement or 100% store credit.
A refund to the original payment method is issued only when the customer asks for it, within 10 business days.
Damage must be reported with a photo within 30 days of delivery. Return shipping is free for damaged items.
""",
    "Shipping & Delays": """\
Standard delivery is promised within 5 business days; express within 2 business days.
If a shipment arrives more than 5 days after the promised delivery date, the customer is entitled to 15% of the order value as store credit.
Orders in transit for more than 14 days are treated as lost and replaced free of charge.
""",
    "Warranty": """\
Tents, backpacks and sleeping bags carry a 24-month warranty against manufacturing defects.
Footwear and apparel carry a 12-month warranty. Warranty repairs are free; if repair is impossible the item is replaced.
Normal wear and tear and misuse are not covered.
""",
    "Premium Membership": """\
Premium members receive free express shipping, early access to sales and priority support.
For any damaged or late order, Premium members receive an additional 10% goodwill store credit on top of the standard remedy.
Premium status is reviewed annually based on 12-month spend.
""",
    "Store Credit Terms": """\
Store credit never expires and can be used online or in store.
Store credit cannot be exchanged for cash.
Any single store credit above $150 must be approved by a Customer Care Lead before it is issued.
""",
}


def chunk_policies() -> list[dict]:
    """One chunk per non-empty line, keyed by document."""
    rows = []
    for doc, text in POLICIES.items():
        for i, line in enumerate(l.strip() for l in text.splitlines() if l.strip()):
            rows.append({"doc": doc, "chunk_id": i, "text": line})
    return rows
