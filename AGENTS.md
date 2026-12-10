# Agent Guidelines

Project conventions only. Do not add function names, signatures, or module descriptions. That information lives in the code. A second copy goes stale.

## Security

web2pdf opens untrusted web pages. Code that enforces a security property has a comment with a `Vulnerability:` and a `Countermeasure:` line. Keep it accurate, and add one for every new check.

Keep Chromium's sandbox on and each site's Content Security Policy in force: inject scripts with `run_script` and CSS with `addStyleSheet`.

## Content

- Do not edit the vendored `src/web2pdf/assets/readability.js`.
- Test fixtures contain placeholder text and generated images only. Never commit content from a real article.
- The README documents what a user needs. Implementation details belong in docstrings and comments.
- The README's AI disclosure describes the `Co-Authored-By` commit trailer. Update it if the trailer changes.
