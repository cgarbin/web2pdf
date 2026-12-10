# webpdf

webpdf saves a web article as a PDF with every figure, equation, and code block intact. By default, the PDF contains only the article, in a clean layout that reads well on a tablet, with selectable text and clickable links.

## Install

webpdf needs [uv](https://docs.astral.sh/uv/) and Python 3.15.

```bash
uv tool install .
uvx --from . playwright install chromium
```

Playwright ships its own Chromium, which does not update itself, and every page you convert runs in it. Update it from time to time, as you would a browser:

```bash
uv lock --upgrade-package playwright
uv tool install --force .
uvx --from . playwright install chromium
```

## Quick start

Tell webpdf where to save PDFs, then give it a URL:

```bash
export WEBPDF_OUT=~/Documents/Articles
webpdf https://example.com/some-article
```

webpdf prints the path of each PDF it saves. Quote URLs that contain `?` or `&`, or the shell will interpret those characters.

## Usage

```bash
webpdf URL [URL ...]                      # one or more articles
pbpaste | webpdf -                        # URLs from the clipboard, one per line
webpdf --from-file reading-list.txt       # URLs from a file, # for comments
webpdf URL --mode page --layout paged     # the site's own page, on Letter pages
```

| Option | Effect |
| --- | --- |
| `--mode reader` (default) | Only the article, in webpdf's layout |
| `--mode page` | The site's own page, for when reader mode drops content |
| `--layout single` (default) | One tall page with no page breaks, split at 200 inches |
| `--layout paged` | US Letter pages. Code blocks, figures, tables, and quotes stay whole when they fit on a page |
| `--out DIR` | Output folder (see below) |
| `--from-file FILE` | More URLs, one per line. Lines that start with `#` are skipped. `-` reads stdin |
| `--login SIGN_IN_URL` | Sign in through a visible browser first (see below) |
| `--html` | Also save the printed HTML next to the PDF |
| `-v` | Show image counts, the share of text kept, and layout details |

Each PDF is named `<title> YYYY-MM-DD.pdf`, with the date it was made. webpdf never overwrites a file. It adds a number to the name instead, as in `Title 2026-12-10 2.pdf`. When one URL fails, webpdf reports the error and moves on to the next. At the end of a batch, it lists the URLs that failed. The exit code is 1 if any URL failed.

### Output folder

webpdf has no default output folder. It uses the first one set of:

1. `--out DIR`
2. the `WEBPDF_OUT` environment variable
3. `out` in `~/.config/webpdf/config.toml`, for example `out = "~/Documents/Articles"`

Any folder works, including one that a sync client such as Google Drive or Dropbox keeps in sync. webpdf creates the last folder of the path if it is missing, but not its parents. If the path points to a drive that is not mounted, the run stops with an error.

### Pages that need a sign-in

`webpdf --login SIGN_IN_URL` opens a visible browser at that page. Sign in and close the window. webpdf keeps the session in `~/.config/webpdf/browser-profile`, and later runs reuse it. URLs given with `--login` are converted after the window closes.

Some sites sign you in with a link sent by email. That link opens in your usual browser, which does not share webpdf's session. Use the site's password sign-in, or paste the link into webpdf's window.

### When reader mode drops content

Reader mode extracts the article from the page. After it does, webpdf compares the article with the page: the number of figures in each, and the length of the visible text. If the article has fewer figures or less than 85% of the text, webpdf prints a warning with both counts. Rerun that URL with `--mode page`, which prints the site's own page. webpdf never switches modes by itself.

## Customizing the layout

The template and the CSS are in `src/webpdf/assets/`. Running `uv run webpdf` from the project folder picks up edits right away. Run `uv tool install --force .` to update the installed command.

| File | Contents |
| --- | --- |
| `template.html` | The reader page: a header with the title, author, publication date, source link, and date saved, then the article |
| `reader.css` | Reader layout and type: 800 px content width, 11 pt body, code at 90% of the body size |
| `print.css` | Rules for both modes: keep blocks whole, wrap long code lines, scale images down to the content width |

`--html` saves the page as it was printed. Open it in a browser to debug the template and the CSS.

## Limitations

- In page mode with the paged layout, a figure can still break across pages on some sites. The site's own CSS decides where the breaks fall.
- In the paged layout, a code block or figure taller than a page breaks across pages.
- Equations drawn by MathJax 2 without its screen-reader MathML, or left as raw TeX for a script to render, are lost in reader mode. Use `--mode page`.
- An image that never responds delays its URL by up to about 80 seconds before webpdf prints without it.
- Chromium's sandbox must be available. It is on macOS. In Docker, as root, or on Linux systems that restrict user namespaces, Chromium does not start.
- On a site that enforces Trusted Types, reader mode extracts the article from a copy of the page's HTML. A copy loses structures that only the page's scripts can build, so the article can keep extra items, such as teaser cards for other posts.

## How it works

The browser's own Print to PDF fails on most modern sites. They download an image only when the reader scrolls near it, so a printed page shows the first figure and empty boxes for the rest. webpdf drives Chromium through [Playwright](https://playwright.dev/python/) and makes every image load before it prints.

For each URL, webpdf:

1. Opens the page and waits up to 15 seconds for the network to go idle. If the URL is a PDF, webpdf saves it as is.
2. Makes the page one document that scrolls and prints top to bottom. It removes fixed elements such as headers and cookie banners, prints sticky elements once in place, and expands inner scroll areas.
3. Forces every image to load. It copies `data-src` and `data-srcset` into `src` and `srcset` where `src` is a placeholder, sets `loading="eager"` on every image, and scrolls through the page in half-screen steps. It then waits up to 30 seconds and reports any image that never loaded.
4. In reader mode, runs [Readability.js](https://github.com/mozilla/readability), the library that Firefox's Reader view uses, on a copy of the page. For each image, it picks the largest candidate from `srcset` and `<picture>`, downloads it through the browser so that the session's cookies apply, and embeds it in the page. It then renders the article in the template in a new page.
5. Switches to print media, injects `print.css`, and prints.

Readability needed two workarounds on the test articles:

- **Figures with linked captions.** Readability drops a figure whose caption is mostly link text, such as "Source: project blog post". It dropped 5 of 67 figures in one test article. webpdf hides caption links from Readability and restores them in the extracted article.
- **Math.** MathJax and KaTeX draw equations with CSS that the extracted article does not have. Every equation vanished. webpdf replaces each equation with the MathML copy that both renderers keep for screen readers. Chromium draws MathML natively.

The single layout sizes one page to the content. Long articles exceed the maximum page size of some PDF readers (Acrobat's is 200 inches, or 14,400 points). When that happens, webpdf prints pages of 200 inches, and the print CSS keeps blocks whole across those breaks. Chromium itself writes pages of any height.

### Security

webpdf runs every page in Chromium with its sandbox on, as a browser would. It injects its own scripts and styles through the DevTools protocol and constructed style sheets, which leaves each site's Content Security Policy in force. The Python side only reads values from the page: titles become file names that cannot leave the output folder, and the title, byline, and URL are escaped in the reader template.

In reader mode:

- **Local files and hosts.** webpdf reads local images only for a page loaded from `file:`, and images from addresses outside the public internet (loopback, private, link-local, carrier-grade NAT) only for a page served from such an address. It checks every redirect of an image download. A web page cannot copy your files or your router's pages into a PDF.
- **Active content.** The reader page and the `--html` file contain no scripts, event handlers, SVG animations, or links other than `http`, `https`, and `mailto`. A frame becomes a link to its source.

In page mode, the PDF is the site's own page, with whatever it loads, as your browser would show it. The `--html` file is the site's page too, scripts included.

In both modes:

- **Sessions.** Every page you convert runs in the same browser profile, which keeps the sessions from `--login`. A page can send requests to those sites with your cookies, as it could in your usual browser.
- **DNS rebinding.** webpdf resolves an image's host to check its address. The download resolves it again. A host that answers with a public address first and a private one second gets past the check.

### Test results

The checks ran on 2026-12-10, on three long technical articles from different platforms. In reader mode, the paged layout gives the same counts as the single layout.

| Article | Mode | Figures in page | Images in PDF | Text kept | Single layout pages |
| --- | --- | --- | --- | --- | --- |
| Substack post | reader | 67 | 67 | 97% | 4 of 200 in |
| Substack post | page | 67 | 84 | | 5 of 200 in |
| Hugo blog post with MathJax | reader | 25 | 25 | 100% | 2 of 200 in |
| Jekyll blog post | reader | 36 | 37 | 100% | 2 of 200 in |

Figures in the page counts the loaded images in the main content area that render at least 100 by 40 px and do not link to another web page. Images in the PDF counts every embedded image, as PyMuPDF's `page.get_images()` reports them.

- Page mode keeps the whole page. Its images are the 67 figures plus avatars, teaser cards for other posts, and the site logo. It also keeps the subscribe box and the comments.
- The Jekyll post's extra image is a book cover that links to the book's website. The figure counts treat it as a teaser card and leave it out. The PDF keeps it.
- Reader mode passed the content check on all three articles. The reader PDFs contain no subscribe boxes, share buttons, or comments.
- No image appears on two pages of a reader PDF. In the paged reader PDF of the Substack post, each of the 3 code blocks and 4 quotes starts and ends on the same page.
- The closing sentence of each article is found by text search on the last page of its PDF.

The content check threshold is 85%. The extracted articles kept 97% to 100% of the page text, so 85% still flags a lost section. Sites whose main content area includes more than the article may need a lower threshold.

## Development

```bash
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

The integration test serves `tests/fixtures/substack/` on a local port and blocks every other request so that the test never depends on the live site. The fixture is a server-rendered Substack post, trimmed to three figures, a code block, and a teaser card, with the comments removed. Each figure has a 424 px and an 848 px file. The test checks that the PDF embeds the larger one.

`src/webpdf/assets/readability.js` is [@mozilla/readability](https://github.com/mozilla/readability) 0.6.0, under the Apache 2.0 license in `readability-LICENSE.md`.
