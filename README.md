# web2pdf

web2pdf saves a web article as a PDF with every figure, equation, and code block intact. By default, the PDF contains only the article, in a clean layout that reads well on a tablet, with selectable text and clickable links.

## Install

web2pdf needs [uv](https://docs.astral.sh/uv/) and Python 3.15.

```bash
uv tool install .
"$(uv tool dir)/web2pdf/bin/playwright" install chromium
```

Playwright ships its own Chromium, which does not update itself. Every page you convert runs in it, so update it from time to time, as you would a browser:

```bash
uv tool install --force --upgrade .
"$(uv tool dir)/web2pdf/bin/playwright" install chromium
```

## Quick start

Tell web2pdf where to save PDFs, then give it a URL:

```bash
export WEB2PDF_OUT=~/Documents/Articles
web2pdf https://example.com/some-article
```

web2pdf prints the path of each PDF it saves. Quote URLs that contain `?` or `&`, or the shell will interpret those characters.

## Usage

```bash
web2pdf URL [URL ...]                      # one or more articles
pbpaste | web2pdf -                        # URLs from the clipboard, one per line
web2pdf --from-file reading-list.txt       # URLs from a file, # for comments
web2pdf URL --mode page --layout single    # the site's own page, on one tall page
```

Run `web2pdf --help` for every option.

Each PDF is named `<title> YYYY-MM-DD.pdf`, with the date it was made. web2pdf never overwrites a file. It adds a number to the name instead, as in `Title 2026-12-10 2.pdf`. A URL that points to a PDF is saved as is. When one URL fails, web2pdf reports the error and moves on to the next. At the end of a batch, it lists the URLs that failed. The exit code is 1 if any URL failed.

### Output folder

web2pdf has no default output folder. It uses the first one set of:

1. `--out DIR`
2. the `WEB2PDF_OUT` environment variable
3. `out` in `~/.config/web2pdf/config.toml`, for example `out = "~/Documents/Articles"`

Any folder works, including one that a sync client such as Google Drive or Dropbox keeps in sync. web2pdf creates the last folder of the path if it is missing, but not its parents. If the path points to a drive that is not mounted, the run stops with an error.

### Pages that need a sign-in

`web2pdf --login SIGN_IN_URL` opens a visible browser at that page. Sign in and close the window. web2pdf keeps the session in `~/.config/web2pdf/browser-profile`, and later runs reuse it. URLs given with `--login` are converted after the window closes.

Some sites sign you in with a link sent by email. That link opens in your usual browser, which does not share web2pdf's session. Use the site's password sign-in, or paste the link into web2pdf's window.

### When reader mode drops content

Reader mode extracts the article, then compares it with the page: the number of figures in each, and the length of the visible text. If the article has fewer figures or less than 85% of the text, web2pdf prints a warning with both counts. Rerun that URL with `--mode page`, which prints the site's own page. web2pdf never switches modes by itself.

## Customizing the layout

The template and the CSS are in `src/web2pdf/assets/`. Running `uv run web2pdf` from the project folder picks up edits right away. Run `uv tool install --force .` to update the installed command.

| File | Contents |
| --- | --- |
| `template.html` | The reader page and its header |
| `reader.css` | Reader layout and type |
| `print.css` | Print rules for both modes |

`--html` saves the page as it was printed. Open it in a browser to debug the template and the CSS.

## Limitations

- In page mode with the paged layout, a figure can still break across pages on some sites. The site's own CSS decides where the breaks fall.
- In the paged layout, a code block or figure taller than a page breaks across pages.
- Equations drawn by MathJax 2 without its screen-reader MathML, or left as raw TeX for a script to render, are lost in reader mode. Use `--mode page`.
- An image that never responds delays its URL by up to about 80 seconds before web2pdf prints without it.
- Chromium's sandbox must be available. It is on macOS. In Docker, as root, or on Linux systems that restrict user namespaces, Chromium does not start.
- On a site that enforces Trusted Types, reader mode extracts the article from a copy of the page's HTML. A copy loses structures that only the page's scripts can build, so the article can keep extra items, such as teaser cards for other posts.

## How it works

The browser's own Print to PDF fails on most modern sites. They download an image only when the reader scrolls near it, so a printed page shows the first figure and empty boxes for the rest. web2pdf drives Chromium through [Playwright](https://playwright.dev/python/) and makes every image load before it prints.

| Step | Code |
| --- | --- |
| Open the page, flatten its layout, and force every image to load | `loader.py`, `assets/web2pdf.js` |
| In reader mode, extract the article with Readability.js and embed its images | `reader.py`, `assets/web2pdf.js` |
| Print in the single or paged layout | `pdf.py` |
| Run the steps for one URL | `convert.py` |

Each module's docstrings and comments explain its details.

### Security

Every page runs in Chromium with its sandbox on, as in a browser.

- In reader mode, a web page cannot make web2pdf copy your local files or pages from your local network into a PDF. The reader page and the `--html` file contain no scripts.
- In page mode, the PDF is the site's own page, with whatever it loads, as your browser would show it. The `--html` file is the site's page too, scripts included.
- Every page you convert runs in the same browser profile, which keeps the sessions from `--login`. A page can send requests to those sites with your cookies, as it could in your usual browser.
- The local-network check resolves an image's host. The download resolves it again. A host that answers with a public address first and a private one second gets past the check.

The code marks each countermeasure with a "Vulnerability:" and "Countermeasure:" comment.

## Development

```bash
uv sync
uv run pre-commit install
uv run playwright install chromium
uv run pytest
```

The pre-commit hooks run ruff and basic file checks on every commit.

[docs/test-results.md](docs/test-results.md) has the acceptance checks on real articles.

`src/web2pdf/assets/readability.js` is [@mozilla/readability](https://github.com/mozilla/readability) 0.6.0, under the Apache 2.0 license in `readability-LICENSE.md`.

## AI disclosure

web2pdf was written with [Claude Code](https://claude.com/claude-code), Anthropic's coding agent. I wrote the specification, made the design decisions, decided which review findings to act on, and approved each commit. Claude Code wrote the code, the tests, and the documentation, and reviewed them with separate agents. The `Co-Authored-By` trailer of each commit names the model it used.

I am responsible for the code and its behavior.
