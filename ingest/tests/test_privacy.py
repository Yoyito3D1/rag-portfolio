"""Fitness function: data/profile/ is published, so it must never contain private details.

Everything in data/profile/ ends up in worker/src/index.json and on the explainer page.
This test fails the build if a contact detail, home address or salary slips in.
"""

from pathlib import Path

import pytest

from ingest.privacy import find_private_data

PROFILE_DIR = Path(__file__).resolve().parents[2] / "data" / "profile"


@pytest.mark.parametrize("path", sorted(PROFILE_DIR.glob("*.md")), ids=lambda p: p.name)
def test_published_profile_has_no_private_data(path: Path):
    findings = find_private_data(path.read_text(encoding="utf-8"))
    assert findings == [], f"{path.name} contains private data: {findings}"


@pytest.mark.parametrize(
    "text",
    [
        "Write to jon.example@gmail.com",
        "Call me on +34 612 345 678",
        "Phone: 612345678",
        "Lives at Carrer Major 12, Tarragona",
        "Postcode 43005",
        "Salary expectation: 28,000",
        "Target €24,000–29,000 gross/year",
        "Expects 30k EUR",
    ],
)
def test_detects_private_data(text: str):
    assert find_private_data(text), f"should have flagged: {text!r}"


@pytest.mark.parametrize(
    "text",
    [
        "Degree in Computer Science (2020 – 2025)",
        "Reduced report preparation time from two days to one hour",
        "Mentored first-year students",
        "Universitat Rovira i Virgili, Tarragona",
        "Ask about salary? The assistant says it has no information.",
        "Cambridge B2 First (FCE)",
    ],
)
def test_ignores_ordinary_cv_text(text: str):
    assert find_private_data(text) == []
