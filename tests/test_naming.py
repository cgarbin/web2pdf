import unicodedata
from datetime import date

import pytest

from web2pdf.naming import MAX_TITLE_BYTES, pdf_stem, sanitize, write_new_pdf


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("GPT-4.5 vs. Llama_3", "GPT-4.5 vs. Llama_3"),
        ("LLMs: a/b <test>?", "LLMs a b test"),
        ("Café über", "Café über"),
        (unicodedata.normalize("NFD", "Résumé"), "Résumé"),
        ("हिन्दी में", "हिन्दी में"),
        ("Title...", "Title"),
        ("???", "untitled"),
    ],
)
def test_sanitize(title, expected):
    assert sanitize(title) == expected


def test_sanitize_truncates_by_bytes():
    name = sanitize("語" * 500)
    assert len(name.encode()) <= MAX_TITLE_BYTES
    assert name == "語" * len(name)


def test_pdf_stem_appends_date():
    assert pdf_stem("A: B", date(2026, 12, 10)) == "A B 2026-12-10"


def test_write_new_pdf_adds_suffix_on_collision(tmp_path):
    paths = [write_new_pdf(tmp_path, "stem", data) for data in (b"1", b"2", b"3")]
    assert [p.name for p in paths] == ["stem.pdf", "stem 2.pdf", "stem 3.pdf"]
    assert paths[0].read_bytes() == b"1"
