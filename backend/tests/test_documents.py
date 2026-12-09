"""The two documents, split into the sections a handler reads."""

from backend import documents


def test_both_documents_are_listed_with_their_sections():
    contents = documents.contents()
    assert [document["id"] for document in contents] == [
        "policy_wording",
        "claims_manual",
    ]
    assert [document["title"] for document in contents] == [
        "Policy wording",
        "Claims manual",
    ]
    assert [len(document["sections"]) for document in contents] == [12, 14]


def test_a_section_keeps_the_number_in_its_heading():
    wording = documents.contents()[0]["sections"]
    assert wording[2] == {"section": "3", "title": "Trip Delay"}
    manual = documents.contents()[1]["sections"]
    assert manual[8] == {"section": "9", "title": "Repeat claims"}
    assert manual[9] == {"section": "10", "title": "Meals without receipts"}


def test_a_section_is_its_heading_and_body_and_nothing_else():
    section = documents.section("policy_wording", "3")
    assert section is not None
    assert section["text"].startswith("## 3. Trip Delay")
    assert "## 4. " not in section["text"]
    assert section["title"] == "Trip Delay"


def test_a_section_of_the_manual_is_served():
    section = documents.section("claims_manual", "10")
    assert section is not None
    assert section["text"].startswith("## 10. Meals without receipts")
    assert "$35 per traveler" in section["text"]


def test_an_unknown_document_is_none():
    assert documents.section("claims_manual_v2", "1") is None


def test_an_unknown_section_is_none():
    assert documents.section("claims_manual", "99") is None
