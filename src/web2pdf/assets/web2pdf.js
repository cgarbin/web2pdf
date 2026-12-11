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

  // Charts and diagrams often take their paint from the site's stylesheet,
  // which the article loses. Without it, SVG fills every shape black, lines
  // included, and draws no strokes. inlineSvgStyles copies the site's styling
  // of each SVG into style attributes, which Readability keeps on SVG.
  //
  // The properties copied are those SVG 2 lets an attribute or a stylesheet
  // set: the presentation attributes and the geometry properties.
  // https://www.w3.org/TR/SVG2/styling.html#PresentationAttributes
  // https://www.w3.org/TR/SVG2/geometry.html
  // They are split by whether the spec says they inherit, because
  // svgValueDiffers checks the two kinds differently. Left out are cursor and
  // pointer-events, which do nothing in print, glyph-orientation-horizontal
  // and -vertical, which Chromium does not support, and the font shorthand,
  // whose longhands are listed.
  const SVG_INHERITED = [
    // Paint
    "color", "fill", "fill-opacity", "fill-rule", "paint-order",
    "stroke", "stroke-width", "stroke-opacity", "stroke-dasharray", "stroke-dashoffset",
    "stroke-linecap", "stroke-linejoin", "stroke-miterlimit",
    "marker-start", "marker-mid", "marker-end", "clip-rule", "visibility",
    "color-interpolation", "color-interpolation-filters",
    "image-rendering", "shape-rendering", "text-rendering",
    // Text
    "font-family", "font-size", "font-size-adjust", "font-stretch", "font-style", "font-variant",
    "font-weight", "letter-spacing", "word-spacing", "white-space",
    "text-anchor", "dominant-baseline", "direction", "writing-mode",
  ];
  const SVG_NOT_INHERITED = [
    // Paint and compositing. A site can hide one variant of a figure for
    // light or dark mode, and display keeps it hidden.
    "display", "opacity", "overflow", "clip-path", "mask", "mask-type", "filter",
    "flood-color", "flood-opacity", "lighting-color", "stop-color", "stop-opacity",
    "vector-effect", "transform", "transform-origin",
    // Not a presentation attribute, but a computed transform-origin is a
    // point in this box, so the origin is wrong without it.
    "transform-box",
    // Text. text-decoration-line stands for text-decoration, whose computed
    // value also holds the text color.
    "alignment-baseline", "baseline-shift", "text-decoration-line", "text-overflow", "unicode-bidi",
    // Geometry
    "x", "y", "width", "height", "cx", "cy", "r", "rx", "ry", "d",
  ];
  // Not copied to the outermost <svg>:
  // - width and height, so the figure keeps the size the reader layout gives
  //   it. The site's computed size is in pixels for the site's column width.
  // - visibility and opacity, which hide a figure the page hides for now,
  //   such as one in an inactive tab or one that fades in when scrolled to.
  //   Readability drops a node whose style attribute hides it.
  const SVG_OUTER_SKIPPED = new Set(["width", "height", "visibility", "opacity"]);
  // Computed values always quote URLs, with backslash escapes.
  const CSS_URL = /url\("((?:[^"\\]|\\.)*)"\)/g;

  // Returns the id that ref, a url() from a computed value, points to in this
  // page, or null if it points to another document.
  function localId(ref) {
    try {
      const raw = ref.replace(/\\(.)/g, "$1");
      const url = new URL(raw, document.baseURI);
      // A fragment-only URL always refers to this document, whatever <base> says.
      const local = raw.startsWith("#") || url.href.split("#")[0] === document.URL.split("#")[0];
      return local && url.hash ? decodeURIComponent(url.hash.slice(1)) : null;
    } catch {
      return null;
    }
  }

  // Returns value with each url() kept only if it points to one of ids, the
  // ids inside the same outermost <svg>, rewritten as a fragment.
  // Vulnerability: the copied styles can hold a url() to any server, such as
  // a remote paint or marker. The reader page, and a saved --html file opened
  // from disk, would request it, which tells that server the article was read.
  // Countermeasure: remove every url() that does not point to an element in
  // the same SVG. This also removes references to a gradient or marker kept
  // in a separate SVG elsewhere in the page, which the article usually does
  // not keep: the shape would paint nothing. A paint then falls back to its
  // color, and a property left empty is not copied.
  function localReferences(value, ids) {
    return value
      .replace(CSS_URL, (_, ref) => {
        const id = localId(ref);
        return id !== null && ids.has(id) ? `url("#${CSS.escape(id)}")` : "";
      })
      .trim();
  }

  // Returns a clone of svg in a shadow root, which the site's stylesheets do
  // not reach, and the clone's host element. The clone's computed values are
  // what the SVG's attributes and the browser's defaults give, which is what
  // the reader page computes for the article's copy.
  function unstyledClone(svg) {
    const host = document.createElement("div");
    // Hidden, but laid out, because some computed values depend on layout.
    host.style.setProperty("position", "absolute");
    host.style.setProperty("visibility", "hidden");
    const clone = svg.cloneNode(true);
    // An SVG's own style sheets would style the clone too, as diagram tools
    // such as Mermaid style theirs. Readability removes them from the article,
    // so their styling is copied like the site's. They are turned off rather
    // than removed, so the clone lists its elements as the original does.
    for (const sheet of clone.querySelectorAll("style, link")) sheet.setAttribute("media", "not all");
    host.attachShadow({ mode: "open" }).append(clone);
    document.body.append(host);
    return [host, clone];
  }

  // Returns true if the reader page would compute something other than value,
  // the site's computed value of the property name for el, and so the value
  // must be written. bare is el's unstyled clone, which computes what the
  // reader page computes on its own.
  // Writing only these values keeps the HTML small. A value is not repeated
  // on every shape that inherits it, and not copied where an attribute
  // already gives it, as x and d do on every shape.
  function svgValueDiffers(name, value, el, bare, inherits) {
    const own = getComputedStyle(bare).getPropertyValue(name);
    if (!inherits) return value !== own;
    // The outermost <svg> inherits from the reader page's text, not the site's.
    if (bare.parentNode instanceof ShadowRoot) return true;
    // Where the clone inherits the value, the reader page inherits it from
    // el's parent. The parent's value is right there, because this function
    // has it written wherever it would not be. Where the clone sets the
    // value, from an attribute or the browser's defaults, the reader page
    // sets it the same way.
    const inherited = getComputedStyle(bare.parentElement).getPropertyValue(name);
    return own === inherited ? value !== getComputedStyle(el.parentElement).getPropertyValue(name) : value !== own;
  }

  function inlineSvgStyles() {
    const outermost = [...document.querySelectorAll("svg")].filter((svg) => !svg.parentElement?.closest("svg"));
    const clones = [];
    // All values are read before any is written, and the clones are all in
    // place before the first read. Each change to the page would otherwise
    // make the next read recompute the page's styles.
    const updates = [];
    try {
      for (const svg of outermost) clones.push(unstyledClone(svg));
      readSvgStyles(outermost, clones, updates);
    } finally {
      // The page's scripts can make a read throw. The clones go either way.
      for (const [host] of clones) host.remove();
    }
    for (const [el, name, value, ids] of updates) {
      const local = localReferences(value, ids);
      if (local) el.style.setProperty(name, local);
    }
    return updates.length;
  }

  // Adds to updates each [element, property, value, ids] that
  // inlineSvgStyles writes for the outermost SVGs, given their clones.
  function readSvgStyles(outermost, clones, updates) {
    for (const [i, svg] of outermost.entries()) {
      const ids = new Set([...svg.querySelectorAll("[id]")].map((el) => el.id));
      // A clone lists its elements in the same order as the original.
      const bare = [clones[i][1], ...clones[i][1].querySelectorAll("*")];
      for (const [j, el] of [svg, ...svg.querySelectorAll("*")].entries()) {
        const style = getComputedStyle(el);
        for (const [names, inherits] of [[SVG_INHERITED, true], [SVG_NOT_INHERITED, false]]) {
          for (const name of names) {
            if (j === 0 && SVG_OUTER_SKIPPED.has(name)) continue;
            const value = style.getPropertyValue(name);
            if (svgValueDiffers(name, value, el, bare[j], inherits)) updates.push([el, name, value, ids]);
          }
        }
      }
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
    inlineSvgStyles,
    requiresTrustedTypes,
    extract,
    finishArticle,
  };
})();
