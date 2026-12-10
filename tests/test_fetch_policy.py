import pytest

from web2pdf.reader import may_fetch

WEB_PAGE = "https://example.com/post"
LOCAL_PAGE = "http://127.0.0.1/post"
FILE_PAGE = "file:///Users/me/post.html"


# Image hosts are IP literals and localhost, which resolve without DNS.
@pytest.mark.parametrize(
    ("image", "page", "page_is_local", "allowed"),
    [
        ("https://8.8.4.4/a.png", WEB_PAGE, False, True),
        ("file:///Users/me/a.png", WEB_PAGE, False, False),
        ("file:///Users/me/a.png", FILE_PAGE, True, True),
        ("http://127.0.0.1/a.png", WEB_PAGE, False, False),
        ("http://localhost/a.png", WEB_PAGE, False, False),
        ("http://192.168.1.1/a.png", WEB_PAGE, False, False),
        ("http://100.100.1.1/a.png", WEB_PAGE, False, False),
        ("http://127.0.0.1/a.png", LOCAL_PAGE, True, True),
        ("ftp://8.8.4.4/a.png", WEB_PAGE, False, False),
    ],
)
def test_may_fetch(image, page, page_is_local, allowed):
    assert may_fetch(image, page, page_is_local) == allowed
