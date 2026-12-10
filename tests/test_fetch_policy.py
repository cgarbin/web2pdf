import pytest

from webpdf.reader import may_fetch

# IP literals and localhost resolve without DNS.
WEB_PAGE = "https://8.8.8.8/post"
LOCAL_PAGE = "http://127.0.0.1/post"


@pytest.mark.parametrize(
    ("image", "page", "allowed"),
    [
        ("https://8.8.4.4/a.png", WEB_PAGE, True),
        ("file:///Users/me/a.png", WEB_PAGE, False),
        ("file:///Users/me/a.png", "file:///Users/me/post.html", True),
        ("http://127.0.0.1/a.png", WEB_PAGE, False),
        ("http://localhost/a.png", WEB_PAGE, False),
        ("http://192.168.1.1/a.png", WEB_PAGE, False),
        ("http://127.0.0.1/a.png", LOCAL_PAGE, True),
        ("ftp://8.8.4.4/a.png", WEB_PAGE, False),
    ],
)
def test_may_fetch(image, page, allowed):
    assert may_fetch(image, page) == allowed
