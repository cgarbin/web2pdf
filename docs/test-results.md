# Test results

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
