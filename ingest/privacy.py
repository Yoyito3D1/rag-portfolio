"""Detect private details that must never be published in data/profile/.

Deliberately simple regexes, tuned for a CV written in English, Catalan or Spanish.
A false alarm is cheap (reword the line); a leak is not.
"""

from __future__ import annotations

import re

PATTERNS: dict[str, re.Pattern[str]] = {
    "email": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    "phone": re.compile(r"\+\d{2}[\s\d]{8,}|\b[6-9]\d{8}\b|\b\d{3}[\s.-]\d{3}[\s.-]\d{3}\b"),
    "street address": re.compile(
        r"\b(Carrer|Calle|C/|Avinguda|Avenida|Av\.|Pla[çc]a|Plaza|Passeig|Paseo|Street|Road)\s+[^\n.,]{1,40}?\d+",
        re.IGNORECASE,
    ),
    "postcode": re.compile(r"\b(0[1-9]|[1-4]\d|5[0-2])\d{3}\b"),
    "salary": re.compile(
        r"\b(salary|sou|salari|salario|sueldo|gross|brut|bruto)\b[^.\n]{0,40}\d"
        r"|€\s?\d|\d[\d.,]*\s?(€|EUR\b|euros?\b)|\b\d{2,3}\s?k\b",
        re.IGNORECASE,
    ),
}


def find_private_data(text: str) -> list[str]:
    """Return 'kind: match' for every suspicious snippet, or [] when the text is clean."""
    findings: list[str] = []
    for kind, pattern in PATTERNS.items():
        for match in pattern.finditer(text):
            findings.append(f"{kind}: {match.group(0).strip()}")
    return findings
