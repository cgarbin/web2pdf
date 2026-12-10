// Page helpers that web2pdf injects into every page it loads or renders.
window.__web2pdf = (() => {
  "use strict";

  // Avatars and icons render below this size. Figures render above it.
  const MIN_IMAGE_WIDTH = 100;
  const MIN_IMAGE_HEIGHT = 40;
  const SCROLL_PAUSE_MS = 100;
  // Infinite-scroll pages never reach the bottom.
  const MAX_SCROLL_STEPS = 500;
  const IMAGE_FILE = /\.(avif|gif|jpe?g|png|svg|webp)$/i;

  const hasSource = (img) => img.getAttribute("src") || img.getAttribute("srcset");
  const textLength = (el) => (el.innerText ?? "").replace(/\s+/g, " ").trim().length;

  // Lazy loaders put an empty source, a data: URI, or a 1-pixel image in src
  // until the real image in data-src loads.
  function isPlaceholder(img) {
    const src = img.getAttribute("src");
    return !src || src.startsWith("data:") || src === "about:blank" || (img.complete && img.naturalWidth <= 1);
  }

  // Copy data-src and data-srcset into the real attributes, for sites that
  // lazy load with their own scripts, and make every image load eagerly.
  function prepareImages() {
    for (const img of document.images) {
      if (isPlaceholder(img)) {
        if (img.dataset.src) img.setAttribute("src", img.dataset.src);
        if (img.dataset.srcset) img.setAttribute("srcset", img.dataset.srcset);
      }
      img.loading = "eager";
    }
    for (const source of document.querySelectorAll("source[data-srcset]")) {
      if (!source.getAttribute("srcset")) source.setAttribute("srcset", source.dataset.srcset);
    }
  }

  // Scroll in half-screen steps so IntersectionObserver-based loaders fire.
  async function scrollThrough() {
    const step = Math.max(1, Math.floor(window.innerHeight / 2));
    for (let i = 0, y = 0; i < MAX_SCROLL_STEPS; i++, y += step) {
      if (y > document.documentElement.scrollHeight) break;
      window.scrollTo(0, y);
      await new Promise((resolve) => setTimeout(resolve, SCROLL_PAUSE_MS));
    }
    window.scrollTo(0, 0);
  }

  // Returns the sources of images still loading and of images that failed.
  function imageStatus() {
    const images = [...document.images].filter(hasSource);
    const source = (img) => img.currentSrc || img.src;
    return {
      pending: images.filter((img) => !img.complete).map(source),
      broken: images.filter((img) => img.complete && img.naturalWidth === 0).map(source),
    };
  }

  // An image that links to another web page is a teaser card for that page.
  // A figure links to its own image file or to the article, if it links at
  // all. The article's URL comes from document.baseURI because the reader
  // page is at about:blank, with the article's URL as its <base>.
  function isTeaser(img) {
    const link = img.closest("a[href]");
    const article = new URL(document.baseURI).pathname;
    return link !== null && !IMAGE_FILE.test(link.pathname) && link.pathname !== article;
  }

  // Counts loaded images of figure size that are not teasers. Images that
  // never loaded are left out so that a broken image in the page does not
  // make the article look incomplete.
  function contentImageCount(root) {
    return [...root.querySelectorAll("img")].filter((img) => {
      const box = img.getBoundingClientRect();
      const loaded = img.complete && img.naturalWidth > 0;
      return loaded && box.width >= MIN_IMAGE_WIDTH && box.height >= MIN_IMAGE_HEIGHT && !isTeaser(img);
    }).length;
  }

  // Returns the page's main content area. A page can have small <article>
  // teasers and a <main> that also wraps comments and footers. The content
  // area is the smallest <article> or <main> with 90% of the largest's text.
  function mainArea() {
    const found = [...document.querySelectorAll("article, main, [role=main]")]
      .map((el) => [el, textLength(el)])
      .toSorted((a, b) => b[1] - a[1]);
    if (!found.length) return document.body;
    const [largest, most] = found[0];
    const inside = found.filter(([el, text]) => largest.contains(el) && text >= 0.9 * most);
    return inside.at(-1)[0];
  }

  function stats(selector) {
    const root = selector ? document.querySelector(selector) : mainArea();
    return { images: contentImageCount(root), text: textLength(root) };
  }

  // Adds CSS to the page. A constructed style sheet applies even on sites
  // whose Content Security Policy blocks <style> elements.
  function addStyleSheet(css) {
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(css);
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
  }

  // Makes the page one document that scrolls and prints top to bottom.
  // Fixed elements repeat on every printed page or cover content. They go,
  // except one that has most of the text, which is the page itself in an
  // app-style layout. Sticky elements, such as table headers, print once in
  // place. Inner scroll areas would print only their visible part.
  function flattenLayout() {
    const counts = { removed: 0, unpinned: 0, unscrolled: 0 };
    const pageText = textLength(document.body);
    addStyleSheet("html, body { height: auto !important; overflow: visible !important; }");
    for (const el of document.querySelectorAll("body *")) {
      const { position } = getComputedStyle(el);
      if (position === "fixed" && textLength(el) < pageText / 2) {
        el.remove();
        counts.removed++;
      } else if (position === "fixed" || position === "sticky") {
        el.style.setProperty("position", "static", "important");
        counts.unpinned++;
      }
    }
    for (const el of document.querySelectorAll("body *")) {
      const { overflowY } = getComputedStyle(el);
      if ((overflowY === "auto" || overflowY === "scroll") && el.scrollHeight > el.clientHeight + 1) {
        el.style.setProperty("overflow", "visible", "important");
        el.style.setProperty("height", "auto", "important");
        el.style.setProperty("max-height", "none", "important");
        counts.unscrolled++;
      }
    }
    return counts;
  }

  // Readability drops a figure whose caption is mostly link text. While it
  // runs, caption links are marked spans. restoreCaptionLinks turns them back
  // into links.
  function hideCaptionLinks(root) {
    for (const link of root.querySelectorAll("figcaption a[href]")) {
      const span = root.createElement("span");
      span.dataset.web2pdfHref = link.href;
      span.append(...link.childNodes);
      link.replaceWith(span);
    }
  }

  function restoreCaptionLinks(root) {
    for (const span of root.querySelectorAll("span[data-web2pdf-href]")) {
      const link = document.createElement("a");
      link.href = span.dataset.web2pdfHref;
      link.append(...span.childNodes);
      span.replaceWith(link);
    }
  }

  // MathJax and KaTeX draw equations with CSS that the article loses. Each
  // equation becomes the MathML copy the renderer keeps for screen readers,
  // which Chromium draws without any CSS.
  const MATH_WRAPPERS = "mjx-container, .katex-display, .katex, .MathJax_Display, .MathJax";

  function useMathML(root) {
    for (const wrapper of root.querySelectorAll(MATH_WRAPPERS)) {
      // querySelectorAll lists outer wrappers first. A wrapper inside a
      // replaced one is detached and skipped.
      const math = wrapper.isConnected && wrapper.querySelector("math");
      if (!math) continue;
      const block =
        wrapper.getAttribute("display") === "true" ||
        wrapper.matches(".katex-display, .MathJax_Display") ||
        wrapper.querySelector('mjx-assistive-mml[display="block"]');
      if (block) math.setAttribute("display", "block");
      wrapper.replaceWith(math);
    }
  }

  let article = null;
  let articleUrl = null;

  // True if the page enforces Trusted Types, which blocks assigning HTML
  // strings, as Readability does internally.
  function requiresTrustedTypes() {
    try {
      document.createElement("div").innerHTML = "";
      return false;
    } catch {
      return true;
    }
  }

  // Parses html, the serialized page at url, into a document of its own.
  function parsePage(html, url) {
    const copy = new DOMParser().parseFromString(html, "text/html");
    // A parsed document has no URL of its own. Its <base>, resolved against
    // the page URL, makes links and images resolve as they did in the page.
    const base = copy.querySelector("base[href]") ?? copy.head.appendChild(copy.createElement("base"));
    base.href = new URL(base.getAttribute("href") ?? "", url).href;
    return copy;
  }

  // Runs Readability on a copy of the page at url, keeps the article for
  // finishArticle, and returns its metadata and the image sources. The copy
  // is a clone of this document, or, when html is given, that serialized
  // page parsed again.
  function extract(url, html = null) {
    const copy = html === null ? document.cloneNode(true) : parsePage(html, url);
    articleUrl = url;
    hideCaptionLinks(copy);
    useMathML(copy);
    const result = new Readability(copy).parse();
    if (!result) return null;
    article = document.createElement("template");
    article.innerHTML = result.content;
    restoreCaptionLinks(article.content);
    const images = [...article.content.querySelectorAll("img")].map((img) => {
      const picture = img.closest("picture");
      // A <source> with a media query is a crop for another screen size.
      const sources = picture ? [...picture.querySelectorAll("source:not([media])")] : [];
      const srcsets = [img, ...sources].map((el) => el.getAttribute("srcset")).filter(Boolean);
      return { src: img.getAttribute("src") || "", srcsets };
    });
    return {
      title: result.title,
      byline: result.byline,
      published: result.publishedTime,
      images,
    };
  }

  // Vulnerability: Readability removes <script> elements and plain
  // javascript: links, but keeps event handler attributes, embedded frames,
  // disguised script URLs such as "jav&#x09;ascript:", and SVG animations
  // that can set a link at run time. They would run when web2pdf renders the
  // article, and whenever a saved --html file is opened from disk, where the
  // site's Content Security Policy no longer applies.
  // Countermeasure: remove them, and keep only http, https, and mailto URLs,
  // plus data: in an image's src. A frame becomes a link to its source so
  // that an embedded video still shows where it was.
  const URL_ATTRIBUTES = new Set(["href", "src", "xlink:href", "action", "formaction", "data"]);
  const SAFE_SCHEMES = new Set(["http:", "https:", "mailto:"]);

  // The URL parser drops the tabs, newlines, and control characters that
  // browsers ignore in a scheme, so a disguised script URL shows its real scheme.
  function isSafeUrl(el, name, value) {
    try {
      const { protocol } = new URL(value, articleUrl);
      return SAFE_SCHEMES.has(protocol) || (protocol === "data:" && el.tagName === "IMG" && name === "src");
    } catch {
      return false;
    }
  }

  function removeActiveContent(root) {
    for (const animation of root.querySelectorAll("animate, set")) animation.remove();
    for (const frame of root.querySelectorAll("iframe, frame, object, embed")) {
      const source = frame.getAttribute("src") || frame.getAttribute("data") || "";
      const link = document.createElement("a");
      link.textContent = `Embedded content: ${source}`;
      if (/^https?:/i.test(source)) link.href = source;
      const paragraph = document.createElement("p");
      paragraph.append(link);
      frame.replaceWith(paragraph);
    }
    for (const el of root.querySelectorAll("*")) {
      for (const { name, value } of [...el.attributes]) {
        if (name.startsWith("on") || (URL_ATTRIBUTES.has(name) && !isSafeUrl(el, name, value))) {
          el.removeAttribute(name);
        }
      }
    }
  }

  // Replaces each image source with srcs[i], or drops the image when srcs[i]
  // is null, and returns the article HTML.
  // srcset and sizes are removed because Chromium would load a srcset
  // candidate over the network in place of the embedded data URI. width and
  // height are removed so that an image never renders above its natural size.
  function finishArticle(srcs) {
    const images = [...article.content.querySelectorAll("img")];
    for (const [i, img] of images.entries()) {
      if (srcs[i] === null) {
        (img.closest("picture") ?? img).remove();
        continue;
      }
      img.setAttribute("src", srcs[i]);
      for (const name of ["srcset", "sizes", "loading", "width", "height", "data-src", "data-srcset"]) {
        img.removeAttribute(name);
      }
      img.closest("picture")?.replaceWith(img);
    }
    removeActiveContent(article.content);
    return article.innerHTML;
  }

  return {
    prepareImages,
    scrollThrough,
    imageStatus,
    stats,
    flattenLayout,
    addStyleSheet,
    requiresTrustedTypes,
    extract,
    finishArticle,
  };
})();
