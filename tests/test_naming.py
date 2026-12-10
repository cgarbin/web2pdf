from datetime import date

from webpdf.naming import pdf_stem, sanitize, write_new


def test_sanitize_keeps_allowed_characters():
    assert sanitize("GPT-4.5 vs. Llama_3") == "GPT-4.5 vs. Llama_3"


def test_sanitize_replaces_other_characters_with_spaces():
    assert sanitize("LLMs: a/b <test>?") == "LLMs a b test"


def test_sanitize_keeps_non_ascii_letters():
    assert sanitize("Café über") == "Café über"


def test_sanitize_strips_leading_dots():
    assert sanitize("...hidden") == "hidden"


def test_sanitize_falls_back_when_nothing_is_left():
    assert sanitize("???") == "untitled"


def test_sanitize_truncates_long_titles():
    assert len(sanitize("x" * 500)) <= 150


def test_pdf_stem_prefixes_date():
    assert pdf_stem("A: B", date(2026, 12, 10)) == "2026-12-10 A B"


def test_write_new_adds_suffix_on_collision(tmp_path):
    first = write_new(tmp_path, "stem", ".pdf", b"1")
    second = write_new(tmp_path, "stem", ".pdf", b"2")
    third = write_new(tmp_path, "stem", ".pdf", b"3")
    assert [p.name for p in (first, second, third)] == ["stem.pdf", "stem 2.pdf", "stem 3.pdf"]
    assert first.read_bytes() == b"1"
