"""Rule-based AI risk classification + regulatory mapping engine for Stacklight."""

# ----- Intake catalogs (value -> weight / metadata) -----

DATA_TYPES = {
    "Public data": 1,
    "Internal business data": 2,
    "Customer / Client PII (names, contacts)": 3,
    "Employee / HR records": 4,
    "Confidential legal documents": 4,
    "Proprietary source code / trade secrets": 4,
    "Financial account data": 4,
    "Full account numbers / SSN / payment card": 5,
    "Protected Health Information (PHI)": 5,
    "Biometric data": 5,
}

DECISION_IMPACT = {
    "No decisions — informational only": 1,
    "Assists humans (advisory)": 2,
    "Human-in-the-loop (output reviewed before action)": 3,
    "Automated decision with human override": 4,
    "Fully automated decision (no human review)": 5,
}

HUMAN_OVERSIGHT = {
    "All outputs reviewed by a human": 1,
    "Sample / periodic human review": 3,
    "No human review": 5,
}

VENDOR_MATURITY = {
    "Mature (SOC 2 Type II, signed DPA, security certs)": 1,
    "Moderate (some certifications, standard terms)": 3,
    "Unknown / startup / no documentation": 5,
}

# Use case categories mapped to EU AI Act Annex III high-risk areas where relevant
USE_CASES = {
    "General productivity / content drafting": {"reg": 1, "annex": None},
    "Customer service / chatbot": {"reg": 2, "annex": None, "limited": True},
    "Marketing / sales content": {"reg": 2, "annex": None},
    "Software development / coding assistant": {"reg": 1, "annex": None},
    "Data analysis / reporting": {"reg": 2, "annex": None},
    "Fraud detection / AML / transaction monitoring": {"reg": 3, "annex": None},
    "Credit / lending / creditworthiness decisions": {"reg": 5, "annex": "Annex III(5)(b) — Creditworthiness & credit scoring"},
    "Insurance underwriting / pricing": {"reg": 5, "annex": "Annex III(5)(c) — Life & health insurance risk assessment"},
    "Employment — hiring / promotion / evaluation": {"reg": 5, "annex": "Annex III(4) — Employment, worker management"},
    "Healthcare diagnosis / clinical decision support": {"reg": 5, "annex": "Annex III(5)(a) — Access to essential healthcare"},
    "Access to essential services / benefits eligibility": {"reg": 5, "annex": "Annex III(5)(a) — Essential services eligibility"},
    "Education — admissions / scoring": {"reg": 5, "annex": "Annex III(3) — Education & vocational training"},
    "Biometric identification / categorization": {"reg": 5, "annex": "Annex III(1) — Biometric identification"},
}

PROHIBITED_PRACTICES = [
    "Social scoring of individuals",
    "Real-time remote biometric identification in public spaces",
    "Emotion recognition in workplace or education",
    "Predictive policing based on profiling",
    "Manipulative or deceptive subliminal techniques",
    "Untargeted scraping of facial images for recognition databases",
]

EU_AI_ACT_ARTICLES = [
    {"id": "art9", "label": "Article 9 — Risk management system"},
    {"id": "art10", "label": "Article 10 — Data & data governance"},
    {"id": "art11", "label": "Article 11 — Technical documentation"},
    {"id": "art12", "label": "Article 12 — Record-keeping & logging"},
    {"id": "art13", "label": "Article 13 — Transparency & user information"},
    {"id": "art14", "label": "Article 14 — Human oversight"},
    {"id": "art15", "label": "Article 15 — Accuracy, robustness & cybersecurity"},
]

NIST_FUNCTIONS = ["Govern", "Map", "Measure", "Manage"]

# Vendor risk scorecard — 12 questions, each option carries 0/1/2 points
VENDOR_QUESTIONS = [
    {"id": "dpa", "question": "Data Processing Agreement (DPA) in place?",
     "options": [{"label": "Yes — signed", "points": 2}, {"label": "In negotiation", "points": 1}, {"label": "None", "points": 0}]},
    {"id": "certs", "question": "Security certifications held?",
     "options": [{"label": "SOC 2 Type II / ISO 27001", "points": 2}, {"label": "In progress", "points": 1}, {"label": "None", "points": 0}]},
    {"id": "model_updates", "question": "Model update notification practice?",
     "options": [{"label": "Advance notice provided", "points": 2}, {"label": "Notified after the fact", "points": 1}, {"label": "No notification", "points": 0}]},
    {"id": "subprocessors", "question": "Subprocessor chain transparency?",
     "options": [{"label": "Full list published", "points": 2}, {"label": "Partial disclosure", "points": 1}, {"label": "None", "points": 0}]},
    {"id": "incident_sla", "question": "Incident notification SLA?",
     "options": [{"label": "Within 24 hours", "points": 2}, {"label": "Within 72 hours", "points": 1}, {"label": "Undefined", "points": 0}]},
    {"id": "deletion", "question": "Contractual data deletion rights?",
     "options": [{"label": "Yes — on request", "points": 2}, {"label": "Limited", "points": 1}, {"label": "No", "points": 0}]},
    {"id": "training", "question": "Use of customer inputs for model training?",
     "options": [{"label": "Never used for training", "points": 2}, {"label": "Opt-out available", "points": 1}, {"label": "Used for training", "points": 0}]},
    {"id": "jurisdiction", "question": "Data processing jurisdiction?",
     "options": [{"label": "EU / adequacy jurisdiction", "points": 2}, {"label": "Mixed", "points": 1}, {"label": "High-risk jurisdiction", "points": 0}]},
    {"id": "residency", "question": "Data residency / localization options?",
     "options": [{"label": "Yes", "points": 2}, {"label": "Partial", "points": 1}, {"label": "No", "points": 0}]},
    {"id": "encryption", "question": "Encryption at rest and in transit?",
     "options": [{"label": "Both", "points": 2}, {"label": "In transit only", "points": 1}, {"label": "Unclear", "points": 0}]},
    {"id": "audit", "question": "Audit / penetration-test reports available?",
     "options": [{"label": "Yes", "points": 2}, {"label": "On request", "points": 1}, {"label": "No", "points": 0}]},
    {"id": "financial", "question": "Cyber insurance / financial standing?",
     "options": [{"label": "Strong", "points": 2}, {"label": "Some coverage", "points": 1}, {"label": "Unknown", "points": 0}]},
]


def _max_weight(values, table, default=1):
    weights = [table.get(v, default) for v in (values or [])]
    return max(weights) if weights else default


def score_tool(payload: dict) -> dict:
    data_inputs = payload.get("data_inputs", []) or []
    decision_impact = payload.get("decision_impact", "")
    human_oversight = payload.get("human_oversight_level", "")
    vendor_maturity = payload.get("vendor_maturity", "")
    use_case = payload.get("use_case_category", "")
    prohibited = payload.get("prohibited_practices", []) or []

    data_sensitivity = _max_weight(data_inputs, DATA_TYPES, 1)
    decision_consequence = DECISION_IMPACT.get(decision_impact, 1)
    oversight_risk = HUMAN_OVERSIGHT.get(human_oversight, 3)
    vendor_risk = VENDOR_MATURITY.get(vendor_maturity, 3)

    uc = USE_CASES.get(use_case, {"reg": 1, "annex": None})
    regulatory_exposure = uc["reg"]
    if "Protected Health Information (PHI)" in data_inputs or "Biometric data" in data_inputs:
        regulatory_exposure = max(regulatory_exposure, 5)
    elif "Financial account data" in data_inputs or "Full account numbers / SSN / payment card" in data_inputs:
        regulatory_exposure = max(regulatory_exposure, 3)
    elif "Customer / Client PII (names, contacts)" in data_inputs:
        regulatory_exposure = max(regulatory_exposure, 2)

    dimensions = [
        {"name": "Data Sensitivity", "key": "data_sensitivity", "score": data_sensitivity,
         "rationale": f"Most sensitive data: {_top_data(data_inputs)}"},
        {"name": "Decision Consequence", "key": "decision_consequence", "score": decision_consequence,
         "rationale": decision_impact or "Not specified"},
        {"name": "Regulatory Exposure", "key": "regulatory_exposure", "score": regulatory_exposure,
         "rationale": uc["annex"] or "No sector-specific high-risk classification"},
        {"name": "Vendor Governance Maturity", "key": "vendor_governance", "score": vendor_risk,
         "rationale": vendor_maturity or "Not assessed"},
        {"name": "Human Oversight", "key": "human_oversight", "score": oversight_risk,
         "rationale": human_oversight or "Not specified"},
    ]

    overall = sum(d["score"] for d in dimensions)

    # Determine tier
    if prohibited:
        tier = "Prohibited"
    elif (regulatory_exposure >= 5 or overall >= 18 or
          (data_sensitivity == 5 and decision_consequence >= 4)):
        tier = "High"
    elif overall >= 11 or regulatory_exposure >= 3 or decision_consequence >= 4:
        tier = "Medium"
    else:
        tier = "Low"

    regulatory = build_regulatory(payload, tier, uc, data_inputs)

    return {
        "tier": tier,
        "overall_score": overall,
        "max_score": 25,
        "dimensions": dimensions,
        "regulatory": regulatory,
    }


def _top_data(data_inputs):
    if not data_inputs:
        return "None specified"
    ranked = sorted(data_inputs, key=lambda d: DATA_TYPES.get(d, 1), reverse=True)
    return ranked[0]


def build_regulatory(payload: dict, tier: str, uc: dict, data_inputs: list) -> dict:
    use_case = payload.get("use_case_category", "")
    prohibited = payload.get("prohibited_practices", []) or []
    oversight = payload.get("human_oversight_level", "")

    # EU AI Act
    if prohibited:
        eu_category = "Prohibited"
    elif uc.get("annex"):
        eu_category = "High-risk (Annex III)"
    elif uc.get("limited"):
        eu_category = "Limited risk (transparency)"
    else:
        eu_category = "Minimal risk"

    articles = []
    if eu_category == "High-risk (Annex III)":
        for art in EU_AI_ACT_ARTICLES:
            documented = False
            # Auto-mark Article 14 as documented if strong human oversight present
            if art["id"] == "art14" and oversight == "All outputs reviewed by a human":
                documented = True
            articles.append({"id": art["id"], "label": art["label"], "documented": documented})

    nist = [{"function": f, "status": "outstanding"} for f in NIST_FUNCTIONS]

    sectoral = {
        "hipaa": "Protected Health Information (PHI)" in data_inputs or "Healthcare" in use_case,
        "ll144": "Employment" in use_case,
        "financial_services": (
            "Financial account data" in data_inputs
            or "Full account numbers / SSN / payment card" in data_inputs
            or "Credit" in use_case or "Insurance" in use_case
            or "Fraud" in use_case
        ),
    }

    return {
        "eu_ai_act": {"category": eu_category, "annex_area": uc.get("annex")},
        "eu_articles": articles,
        "nist": nist,
        "sectoral": sectoral,
    }


def score_vendor(answers: dict) -> dict:
    total = 0
    max_total = len(VENDOR_QUESTIONS) * 2
    breakdown = []
    for q in VENDOR_QUESTIONS:
        chosen = answers.get(q["id"])
        pts = 0
        for opt in q["options"]:
            if opt["label"] == chosen:
                pts = opt["points"]
                break
        total += pts
        breakdown.append({"id": q["id"], "question": q["question"], "answer": chosen or "Not answered", "points": pts})
    pct = round((total / max_total) * 100) if max_total else 0
    if pct >= 80:
        rating = "Strong"
    elif pct >= 60:
        rating = "Adequate"
    elif pct >= 40:
        rating = "Weak"
    else:
        rating = "Inadequate"
    return {"score": pct, "rating": rating, "breakdown": breakdown}


def intake_options() -> dict:
    return {
        "data_types": list(DATA_TYPES.keys()),
        "decision_impacts": list(DECISION_IMPACT.keys()),
        "human_oversight_levels": list(HUMAN_OVERSIGHT.keys()),
        "vendor_maturity_levels": list(VENDOR_MATURITY.keys()),
        "use_cases": list(USE_CASES.keys()),
        "prohibited_practices": PROHIBITED_PRACTICES,
        "vendor_questions": VENDOR_QUESTIONS,
    }
