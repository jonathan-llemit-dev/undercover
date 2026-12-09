"""The policy wording and the claims manual, read a section at a time."""

import re
from typing import Any

from backend import db

DOCUMENTS: dict[str, tuple[str, str]] = {
    "policy_wording": ("policy_wording.md", "Policy wording"),
    "claims_manual": ("claims_manual.md", "Claims manual"),
}

HEADING = re.compile(r"^## (\d+)\. (.+)$")


def _read(document_id: str) -> list[dict[str, Any]]:
    """Split one document into its numbered sections."""
    name = DOCUMENTS[document_id][0]
    text = (db.DATA / name).read_text(encoding="utf-8")
    sections: list[dict[str, Any]] = []
    for line in text.splitlines():
        heading = HEADING.match(line)
        if heading is not None:
            sections.append(
                {"section": heading[1], "title": heading[2].strip(), "lines": [line]}
            )
        elif sections:
            sections[-1]["lines"].append(line)
    return [
        {
            "section": section["section"],
            "title": section["title"],
            "text": "\n".join(section["lines"]).rstrip(),
        }
        for section in sections
    ]


def _contents(document_id: str) -> dict[str, Any]:
    """One document's title and the headings of its sections."""
    return {
        "id": document_id,
        "title": DOCUMENTS[document_id][1],
        "sections": [
            {"section": section["section"], "title": section["title"]}
            for section in _read(document_id)
        ],
    }


def contents() -> list[dict[str, Any]]:
    """The contents of both documents, in the order a handler reads them."""
    return [_contents(document_id) for document_id in DOCUMENTS]


def one(document_id: str) -> dict[str, Any] | None:
    """One document's contents, or None when there is no such document."""
    if document_id not in DOCUMENTS:
        return None
    return _contents(document_id)


def section(document_id: str, number: str) -> dict[str, Any] | None:
    """One section with its heading and body, or None when it is not there."""
    if document_id not in DOCUMENTS:
        return None
    for found in _read(document_id):
        if found["section"] == number:
            return {
                "document": document_id,
                "section": number,
                "title": found["title"],
                "text": found["text"],
            }
    return None
