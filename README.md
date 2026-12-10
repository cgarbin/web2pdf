# webpdf

webpdf saves a technical web article as a PDF with every figure, equation, and code block intact. The PDF goes to a folder that Google Drive for desktop syncs, ready to read and annotate in PDF Expert on the Mac and iPad.

## Why not the browser's own PDF export?

Safari and Chrome print only the first figure of a long Substack post. Every later figure prints as an empty box. Substack, like most modern sites, downloads an image only when the reader scrolls near it. Printing lays out the whole page at once, before those images exist.

webpdf loads the page in Chromium and scrolls through it until every image has loaded. It then extracts the article with [Readability.js](https://github.com/mozilla/readability), the library that Firefox's Reader view uses, and prints it in its own template. Every site gets the same layout, sized for the iPad, without subscribe boxes, share buttons, or comments.

## Install

webpdf needs [uv](https://docs.astral.sh/uv/) and Python 3.15.

```bash
uv tool install .
uvx --from . playwright install chromium
```

## Choose the output folder

webpdf has no default output folder. It takes the first one set of:

1. `--out DIR`
2. the `WEBPDF_OUT` environment variable
3. `out` in `~/.config/webpdf/config.toml`

For Google Drive for desktop, the config file looks like this:

```toml
out = "~/Library/CloudStorage/GoogleDrive-<account>/My Drive/Articles"
```

webpdf creates the last folder of the path if it is missing, but not its parents. If Google Drive is not mounted, the run fails with an error and no local folder appears where Drive should be.

## Usage

```bash
webpdf https://magazine.sebastianraschka.com/p/the-big-llm-architecture-comparison
webpdf URL1 URL2 --from-file reading-list.txt
webpdf URL --mode page --layout paged
```

Each PDF is named `YYYY-MM-DD <title>.pdf`, with the date the PDF was made. webpdf never overwrites a file. It adds ` 2`, ` 3`, and so on to the name. When one URL fails, webpdf reports the error and moves on to the next. The exit code is 1 if any URL failed.

| Option | Effect |
| --- | --- |
| `--mode reader` (default) | Only the article, in webpdf's template |
| `--mode page` | The site's own page, without its fixed and sticky elements |
| `--layout single` (default) | One tall page, up to 200 inches (see [Page height](#page-height)) |
| `--layout paged` | US Letter pages. Code blocks, figures, tables, and quotes stay whole when they fit on a page |
| `--from-file FILE` | More URLs, one per line. Lines that start with `#` are skipped |
| `--login` | Open a visible browser to sign in first |
| `--html` | Also save the rendered HTML next to the PDF |
| `-v` | Report image counts and the share of page text kept for each URL |

### Paid posts

`webpdf --login` opens Substack's sign-in page in a visible Chromium window. Sign in and close the window. The session is saved in `~/.config/webpdf/browser-profile`, and later runs reuse it. `webpdf --login URL` opens that URL instead and converts it after you close the window.

### When reader mode drops content

After extracting the article, webpdf compares it with the page. It counts the figures in both and measures the visible text in the page's main content area. If the article has fewer figures or less than 85% of the text, webpdf prints a warning with both counts. Rerun that URL with `--mode page`, which prints the site's own page. webpdf never switches modes by itself.

## Tuning the layout

The template and the CSS are in `src/webpdf/assets/`. Running `uv run webpdf` from the project folder picks up edits right away. Rerun `uv tool install --force .` to update the installed command.

| File | Contents |
| --- | --- |
| `template.html` | The reader page: a header with the title, author, publication date, source link, and date saved, then the article |
| `reader.css` | Reader layout and type: 800 px content width, 11 pt body, code at 90% of the body size |
| `print.css` | Rules for both modes: keep blocks whole, wrap long code lines, scale images down to the content width |
| `webpdf.js` | Helpers injected into the page: image loading, content counts, Readability workarounds |

`--html` saves the reader page as it was printed, which makes the template and the CSS easy to debug in a browser.

## How it works

For each URL, webpdf:

1. Opens the page in headless Chromium and waits up to 15 seconds for the network to go idle.
2. Forces every image to load. It copies `data-src` and `data-srcset` into `src` and `srcset` where `src` is empty or a placeholder, sets `loading="eager"` on every image, and scrolls through the page in half-screen steps. It then waits up to 30 seconds for the images and reports any that never loaded.
3. In reader mode, runs Readability.js on a copy of the page. For each image, it picks the largest candidate from `srcset` and `<picture>`, downloads it through the browser (so a paid post's cookies apply), and embeds it as a data URI. It then renders the article in the template in a new page, with nothing left to download. In page mode, it removes fixed and sticky elements instead.
4. Switches to print media, injects `print.css`, and prints with Chromium. Text stays selectable and links stay clickable.

Readability needed two workarounds on the test articles:

- **Figures with linked captions.** Readability drops a figure whose caption is mostly link text, such as "Source: Qwen3-Next blog post". It dropped 5 of the 67 figures in the Raschka article. webpdf hides caption links from Readability and restores them in the extracted article.
- **Math.** MathJax and KaTeX draw equations with CSS that the extracted article does not have. Every equation vanished. webpdf replaces each equation with the MathML copy that both renderers keep for screen readers. Chromium draws MathML natively.

## Test results

The checks ran on 2026-12-10, on the Raschka article in all four combinations and on two articles from other sites in reader mode.

| Article | Mode | Layout | Figures in page | Images in PDF | Text kept | Pages |
| --- | --- | --- | --- | --- | --- | --- |
| [Raschka](https://magazine.sebastianraschka.com/p/the-big-llm-architecture-comparison) (Substack) | reader | single | 67 | 67 | 97% | 4 of 200 in |
| | reader | paged | 67 | 67 | 97% | 70 |
| | page | single | 67 | 85 | | 5 of 200 in |
| | page | paged | 67 | 85 | | 100 |
| [Weng](https://lilianweng.github.io/posts/2023-01-27-the-transformer-family-v2/) (Hugo, MathJax) | reader | single | 25 | 25 | 100% | 2 of 200 in |
| | reader | paged | 25 | 25 | 100% | 36 |
| [Alammar](https://jalammar.github.io/illustrated-transformer/) (Jekyll) | reader | single | 36 | 37 | 100% | 2 of 200 in |
| | reader | paged | 36 | 37 | 100% | 32 |

Figures in the page counts images in the main content area that render at least 100 by 40 px and do not link to another web page. Images in the PDF counts every embedded image, as PyMuPDF's `page.get_images()` reports them.

- Page mode keeps the whole page. Its 85 images are the 67 figures plus author avatars, teaser cards for other posts, and the site logo. It also keeps the subscribe box and the comments.
- Alammar's extra image is a book cover that links to the book's website. The figure counts treat it as a teaser card and leave it out. The PDF keeps it.
- Reader mode passed the content check on all three articles. The reader PDFs contain no Substack subscribe boxes, share buttons, or comments.
- No image appears on two pages in any PDF. In the paged reader PDF of the Raschka article, each of the 3 code blocks and 4 quotes starts and ends on the same page.
- The closing sentence of each article is found by text search on the last page of its PDF.

### Page height

The Raschka article is 627 inches tall in the single layout, and 874 inches in page mode. Acrobat's maximum page size is 200 inches (14,400 points). Chromium itself writes pages of any height: a 700-inch test page came out as one page. When the content is taller than 200 inches, webpdf prints pages of 200 inches instead and logs that it did. The print CSS still keeps blocks whole across those breaks.

How PDF Expert displays a page taller than 200 inches is still open.

### Content check threshold

The extracted article kept 97% to 100% of the page text on the three test articles. The threshold is 85%, which still flags a lost section on a long article. A threshold this close to the observed values may need lowering for sites whose main content area includes more than the article.

## Limitations

- Equations rendered by MathJax 2 without its screen-reader MathML, or left as raw TeX for a script to render, are lost in reader mode. Use `--mode page`.
- In the paged layout, a code block or figure taller than a page still breaks across pages.
- Syntax highlighting and WeasyPrint as a second renderer for the paged layout are not implemented.

## Development

```bash
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

PyMuPDF, used only in the tests, is capped below 2.2. Version 2.2 depends on onnxruntime, which has no Python 3.15 wheels yet.

The integration test serves `tests/fixtures/substack/` on a local port and blocks every other request so that the test never depends on the live site. The fixture is the server-rendered Raschka article, trimmed to three figures, a code block, and a teaser card, with the comments removed. Each figure has a 424 px and an 848 px file. The test checks that the PDF embeds the larger one.

`src/webpdf/assets/readability.js` is [@mozilla/readability](https://github.com/mozilla/readability) 0.6.0, under the Apache 2.0 license in `readability-LICENSE.md`.
