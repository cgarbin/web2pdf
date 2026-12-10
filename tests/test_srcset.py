from webpdf.reader import best_image_url, parse_srcset

BASE = "https://example.com/post/"

# Substack image URLs contain commas.
SUBSTACK = (
    "https://substackcdn.com/image/fetch/w_424,c_limit,f_auto/https%3A%2F%2Fa.png 424w, "
    "https://substackcdn.com/image/fetch/w_1456,c_limit,f_auto/https%3A%2F%2Fa.png 1456w, "
    "https://substackcdn.com/image/fetch/w_848,c_limit,f_auto/https%3A%2F%2Fa.png 848w"
)


def test_parse_srcset_keeps_commas_inside_urls():
    urls = [url for url, _ in parse_srcset(SUBSTACK)]
    assert urls[1] == "https://substackcdn.com/image/fetch/w_1456,c_limit,f_auto/https%3A%2F%2Fa.png"
    assert len(urls) == 3


def test_parse_srcset_without_descriptor():
    assert parse_srcset("a.png, b.png 2x") == [("a.png", ""), ("b.png", "2x")]


def test_best_image_url_picks_largest_width():
    assert "w_1456" in best_image_url([SUBSTACK], "small.png", BASE)


def test_best_image_url_picks_largest_density():
    assert best_image_url(["a.png 1x, b.png 3x, c.png 2x"], "", BASE) == BASE + "b.png"


def test_best_image_url_searches_all_srcsets():
    srcsets = ["a.webp 400w, b.webp 800w", "c.jpg 1200w"]
    assert best_image_url(srcsets, "", BASE) == BASE + "c.jpg"


def test_best_image_url_falls_back_to_src():
    assert best_image_url([], "/img/a.png", BASE) == "https://example.com/img/a.png"


def test_best_image_url_without_any_source():
    assert best_image_url([], "", BASE) is None
