"""Attachment metadata signals. Attachments are never executed or opened."""

from __future__ import annotations

from ..models import Evidence, MessageEnvelope, Signal

SUSPICIOUS_EXTENSIONS = {
    ".exe",
    ".scr",
    ".bat",
    ".cmd",
    ".com",
    ".pif",
    ".js",
    ".jse",
    ".vbs",
    ".vbe",
    ".wsf",
    ".wsh",
    ".ps1",
    ".hta",
    ".jar",
    ".iso",
    ".img",
    ".msi",
    ".html",
    ".htm",
    ".svg",
    ".lnk",
    ".reg",
    ".dll",
}
MACRO_EXTENSIONS = {".docm", ".xlsm", ".pptm", ".dotm"}
ARCHIVE_EXTENSIONS = {".zip", ".rar", ".7z", ".tar", ".gz"}


def check_attachments(envelope: MessageEnvelope) -> list[Signal]:
    signals: list[Signal] = []
    for att in envelope.attachments:
        name = att.filename.lower()
        ext = name.rsplit(".", 1)[-1] if "." in name else ""
        ext = "." + ext
        if ext in SUSPICIOUS_EXTENSIONS:
            signals.append(
                Signal(
                    signal_id="attachment.executable_type",
                    category="attachment",
                    description=f"Attachment has an executable/script extension: {ext}",
                    evidence=[Evidence(source="attachment_meta", detail=att.filename)],
                    severity="high",
                    limitations="File was not opened or executed; assessment is metadata-only.",
                )
            )
        elif ext in MACRO_EXTENSIONS:
            signals.append(
                Signal(
                    signal_id="attachment.macro_enabled",
                    category="attachment",
                    description=f"Attachment is a macro-enabled Office document: {ext}",
                    evidence=[Evidence(source="attachment_meta", detail=att.filename)],
                    severity="moderate",
                    limitations="Macros are not executed; many legitimate docs use them.",
                )
            )
        # double extension e.g. invoice.pdf.exe
        parts = name.split(".")
        if (
            len(parts) >= 3
            and "." + parts[-1] in SUSPICIOUS_EXTENSIONS
            and "." + parts[-2]
            in {
                ".pdf",
                ".doc",
                ".docx",
                ".xls",
                ".xlsx",
                ".jpg",
                ".png",
                ".txt",
            }
        ):
            signals.append(
                Signal(
                    signal_id="attachment.double_extension",
                    category="attachment",
                    description="Attachment uses a double extension to disguise its real type",
                    evidence=[Evidence(source="attachment_meta", detail=att.filename)],
                    severity="high",
                    limitations="Filename-based heuristic only.",
                )
            )
    body = envelope.body_text.lower()
    mentions_password = (
        "password-protected" in body or "passwortgeschützt" in body or "protegido con contraseña" in body
    )
    has_archive = any(
        (att.filename.lower().rsplit(".", 1)[-1] if "." in att.filename else "") in {"zip", "rar", "7z"}
        for att in envelope.attachments
    )
    if mentions_password and has_archive:
        signals.append(
            Signal(
                signal_id="attachment.password_protected_archive",
                category="attachment",
                description="Password-protected archive mentioned; a common malware-delivery pattern",
                evidence=[Evidence(source="body_scan", detail="password-protected archive")],
                severity="moderate",
                limitations="Also used legitimately for sensitive documents.",
            )
        )
    return signals
