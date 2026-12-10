from webpdf.reader import ContentStats, content_check

PAGE = ContentStats(images=10, text=10_000)


def test_passes_when_article_keeps_everything():
    assert content_check(PAGE, ContentStats(images=10, text=9_500)) is None


def test_warns_on_missing_images():
    warning = content_check(PAGE, ContentStats(images=9, text=10_000))
    assert warning is not None
    assert "9" in warning and "10" in warning and "--mode page" in warning


def test_warns_below_text_threshold():
    assert content_check(PAGE, ContentStats(images=10, text=8_499)) is not None


def test_passes_at_text_threshold():
    assert content_check(PAGE, ContentStats(images=10, text=8_500)) is None


def test_threshold_is_configurable():
    assert content_check(PAGE, ContentStats(images=10, text=8_000), min_text_ratio=0.9) is not None
