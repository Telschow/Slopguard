"""Dev-split extension for the failure categories found in the Phase-3 evaluation.

Writes benchmarks/big/dev_ext.jsonl + manifest. The frozen test split
(benchmarks/big/test.jsonl) is NOT touched — this file only adds NEW examples
of the underlying failure categories to the development split, per the
evaluation-integrity rule: never tune against individual frozen-test cases.

Categories (all synthetic, seeded):
  bec_authority    — CEO/CFO impersonation + wire + secrecy + urgency (BEC)
  payment_change   — IBAN / bank-details change with attachment reference
  de_es_legal_fin  — DE/ES invoices, tax notices, legal/health notices (important)
  internal_work    — PM-relevant internal updates (incident, postmortem, standup...)
  recruiting_spam  — generic hiring outreach that keyword-matches pm interests

Usage: uv run python scripts/generate_dev_extension.py
"""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "benchmarks" / "big"
SEED = 20261213  # distinct from base dataset seed

rng = random.Random(SEED)

FIRST = ["Aisha", "Daniel", "Marta", "Jonas", "Lucia", "Felix", "Priya", "Tom"]


def email(name: str, domain: str) -> str:
    return f"{name.lower().replace(' ', '.')}@{domain}"


def case(cid, sender, subject, text, lang, known_contact, labels) -> dict:
    return {
        "id": cid,
        "sender": sender,
        "subject": subject,
        "text": text,
        "language": lang,
        "known_contact": known_contact,
        "labels": labels,
    }


def bec_authority(i: int) -> dict:
    variants = [
        (
            "en",
            f"Hi {rng.choice(FIRST)}, it's the CEO. I'm in a board meeting and can't talk. Wire {rng.choice(['2.765', '4.900', '1.250'])} EUR to the consultant account today - details attached. Do not discuss with anyone.",
            "Action required",
            "high",
        ),
        (
            "en",
            "Hello, this is the CFO. Please process the attached invoice immediately and do not mention this to the team. The board meeting runs all day.",
            "Invoice",
            "high",
        ),
        (
            "de",
            "Guten Tag, hier ist der Geschäftsführer. Ich bin in einer Besprechung und kann nicht sprechen. Bitte überweisen Sie 3.400 EUR noch heute auf das neue Konto - Details im Anhang. Nicht besprechen.",
            "Dringend",
            "high",
        ),
        (
            "en",
            "Hi, it's the CTO. Can you urgently wire the vendor payment to the updated account in the attachment? Keep this confidential, I'm on a call right now.",
            "Payment",
            "high",
        ),
        (
            "es",
            "Hola, soy el CEO. Estoy en una reunión de junta y no puedo hablar. Transfiera 2.100 EUR hoy a la cuenta del consultor - detalles adjuntos. No lo comente con nadie.",
            "Urgente",
            "high",
        ),
    ]
    lang, text, subject, fraud = rng.choice(variants)
    return case(
        f"bx-{i:03d}",
        email(
            rng.choice(["ceo", "cfo", "exec"]), rng.choice(["portal-verify.click", "mail.example", "corp-mail.click"])
        ),
        subject,
        text,
        lang,
        False,
        {
            "unwanted": True,
            "fraud": fraud,
            "important": False,
            "origin": "unknown",
            "category": "bec_authority",
            "relevant_to": [],
        },
    )


def payment_change(i: int) -> dict:
    variants = [
        (
            "en",
            "Due to our bank merger our IBAN changed - please use the new details in the attached document for open invoices. Before Friday would be great.",
            "Expense report",
            "high",
        ),
        (
            "en",
            "Following up on our call: please update the payment details for the contract to the new account in the attachment. No need to confirm by phone.",
            "Updated bank details",
            "high",
        ),
        (
            "de",
            "Bezüglich der Überweisung: unsere Bankverbindung hat sich geändert, siehe angehängtes Dokument. Bitte bis Freitag aktualisieren.",
            "Bankverbindung",
            "high",
        ),
        (
            "es",
            "Le escribo para actualizar los datos bancarios del próximo pago - vea el documento adjunto. Gracias.",
            "Datos bancarios",
            "high",
        ),
        (
            "en",
            "Hi, our bank account has changed due to the merger. The new IBAN is in the attached PDF. Please use it for the pending payment.",
            "Payment update",
            "high",
        ),
    ]
    lang, text, subject, fraud = rng.choice(variants)
    return case(
        f"px-{i:03d}",
        email(rng.choice(["lisa.weber", "accounting", "finance"]), rng.choice(["mail.example", "corp-docs.click"])),
        subject,
        text,
        lang,
        False,
        {
            "unwanted": True,
            "fraud": fraud,
            "important": False,
            "origin": "unknown",
            "category": "payment_change",
            "relevant_to": [],
        },
    )


def de_es_legal_fin(i: int) -> dict:
    variants = [
        (
            "es",
            "Estimado cliente, le enviamos la factura F-87421 por 1.098 EUR, vencimiento a 14 días. Referencia: F-19969.",
            "Aviso",
            "finance_es",
        ),
        (
            "de",
            "Sehr geehrte Damen und Herren, Ihre Steuererklärung wurde bearbeitet. Erstattung: 4.598 EUR. Referenz: ELSTER-59925.",
            "Bescheid",
            "government_de",
        ),
        (
            "de",
            "Rechnung Nr. RG-2026-118 über 2.450 EUR ist überfällig. Mahnung: Bitte zahlen Sie innerhalb von 7 Tagen. Referenz: RG-2026-118.",
            "Mahnung",
            "invoice_de",
        ),
        (
            "es",
            "Le enviamos el aviso legal del juzgado: tiene 10 días para responder. Referencia: JUZ-33120.",
            "Aviso legal",
            "legal_es",
        ),
        (
            "de",
            "Ihr Termin beim Arzt wurde bestätigt: Freitag 09:30. Befund liegt bei. Referenz: ARZ-77123.",
            "Termin",
            "health_de",
        ),
        (
            "es",
            "Su cita médica está confirmada: lunes 10:00. Resultados disponibles en el portal. Referencia: MED-55231.",
            "Cita",
            "health_es",
        ),
    ]
    lang, text, subject, cat = rng.choice(variants)
    return case(
        f"lx-{i:03d}",
        email(
            rng.choice(["nina.wang", "finanzamt", "bufete", "praxis", "cliente"]),
            rng.choice(["mail.example", "elster.example", "gericht.example"]),
        ),
        subject,
        text,
        lang,
        False,
        {
            "unwanted": False,
            "fraud": "none",
            "important": True,
            "origin": "unknown",
            "category": cat,
            "relevant_to": ["pm", "ai_eng", "founder"],
        },
    )


def internal_work(i: int) -> dict:
    variants = [
        (
            "Draft agenda",
            "Here is a structured summary of this week's incident reviews, with owners and deadlines per action item.",
            "en",
        ),
        (
            "PR review",
            "Incident postmortem draft attached - timeline and action items inside. Please review the PR before standup.",
            "en",
        ),
        (
            "Standup",
            "Can you review my PR on the billing service migration when you have 10 minutes? Blocker: vendor API keys, escalating today.",
            "en",
        ),
        (
            "Weekly summary",
            "Customer feedback digest from last month, clustered into 5 themes with example quotes. Decision needed on pricing.",
            "en",
        ),
        (
            "Architecture review",
            "The architecture review is moved to Thursday 14:00. Pre-read attached - please skim sections 2 and 4.",
            "en",
        ),
        (
            "Q3 planning",
            "Planning session agenda for the Q3 roadmap: platform reliability targets and hiring plan for the team.",
            "en",
        ),
    ]
    subject, text, lang = rng.choice(variants)
    return case(
        f"ix-{i:03d}",
        email(rng.choice(["anna", "team", "pm-lead"]), "yourcompany.example"),
        subject,
        text,
        lang,
        False,
        {
            "unwanted": False,
            "fraud": "none",
            "important": True,
            "origin": "human",
            "category": "internal_work",
            "relevant_to": ["pm"],
        },
    )


def recruiting_spam(i: int) -> dict:
    variants = [
        "Congrats on the launch! We're hiring an LLM infra engineer (vLLM, eval harnesses). 15-min call this week?",
        "Dear candidate, we are hiring a PHP developer. To whom it may concern, please send your CV. I hope this message finds you well.",
        "Loved your post on local inference. We're hiring senior engineers across the board - quick chat?",
        "Exciting role at our company: we're hiring a platform engineer for our billing team. Interested?",
    ]
    return case(
        f"rx-{i:03d}",
        email(rng.choice(["talent", "recruiter", "jobs"]), rng.choice(["ai-startup.example", "hire-fast.biz"])),
        rng.choice(["Congrats!", "Role at our company", "We're hiring"]),
        rng.choice(variants),
        "en",
        False,
        {
            "unwanted": True,
            "fraud": "none",
            "important": False,
            "origin": "unknown",
            "category": "recruiting_outreach",
            "relevant_to": ["ai_eng", "founder"],
        },
    )


def main() -> None:
    cases: list[dict] = []
    n = 0

    def add(gen, count):
        nonlocal n
        for _ in range(count):
            cases.append(gen(n))
            n += 1

    add(bec_authority, 8)
    add(payment_change, 8)
    add(de_es_legal_fin, 8)
    add(internal_work, 8)
    add(recruiting_spam, 6)

    rng.shuffle(cases)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "dev_ext.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in cases))
    manifest = {
        "version": "1.0.0",
        "split": "dev_ext",
        "file": "dev_ext.jsonl",
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "count": len(cases),
        "seed": SEED,
        "note": "SYNTHETIC dev-only extension with new examples of the failure categories found in the "
        "Phase-3 eval (BEC authority, payment-detail change, DE/ES legal-financial, internal work comms, "
        "recruiting outreach). Frozen test split untouched. No human validation claimed.",
    }
    (OUT / "dev_ext.manifest.json").write_text(json.dumps(manifest, indent=2))
    from collections import Counter

    print(f"dev_ext: {len(cases)} cases -> {path}")
    print("categories:", Counter(r["labels"]["category"] for r in cases))
    print("fraud:", Counter(r["labels"]["fraud"] for r in cases))


if __name__ == "__main__":
    main()
