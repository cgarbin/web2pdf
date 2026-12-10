import pytest

from web2pdf.reader import ContentStats, content_check

PAGE = ContentStats(images=10, text=10_000)


@pytest.mark.parametrize(
    ("article", "warns"),
    [
        (ContentStats(images=10, text=8_500), False),
        (ContentStats(images=10, text=8_499), True),
        (ContentStats(images=9, text=10_000), True),
    ],
)
def test_content_check(article, warns):
    assert (content_check(PAGE, article) is not None) == warns


def test_warning_names_both_counts():
    warning = content_check(PAGE, ContentStats(images=9, text=10_000))
    assert "9 of 10 images" in warning and "--mode page" in warning
