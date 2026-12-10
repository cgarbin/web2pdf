// Page helpers that webpdf injects into every page it loads or renders.
window.__webpdf = (() => {
  // Avatars and icons render below this size. Figures render above it.
  const MIN_IMAGE_WIDTH = 100;
  const MIN_IMAGE_HEIGHT = 40;
  const SCROLL_PAUSE_MS = 100;
  // Infinite-scroll pages never reach the bottom.
  const MAX_SCROLL_STEPS = 500;
  const IMAGE_FILE = /\.(avif|gif|jpe?g|png|svg|webp)$/i;

  const hasSource = (img) => img.getAttribute("src") || img.getAttribute("srcset");
  const isPlaceholder = (src) => !src || src.startsWith("data:") || src === "about:blank";
  const textLength = (el) => (el.innerText || "").replace(/\s+/g, " ").trim().length;

  // Copy data-src and data-srcset into the real attributes, for sites that
  // lazy load with their own scripts, and make every image load eagerly.
  function prepareImages() {
    for (const img of document.images) {
      if (isPlaceholder(img.getAttribute("src"))) {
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

  function pendingImages() {
    return [...document.images].filter((img) => hasSource(img) && !img.complete).map((img) => img.currentSrc || img.src);
  }

  function brokenImages() {
    return [...document.images]
      .filter((img) => hasSource(img) && img.complete && img.naturalWidth === 0)
      .map((img) => img.currentSrc || img.src);
  }

  // An image that links to another web page is a teaser card for that page.
  // A figure links to its own image file, if it links at all.
  function isTeaser(img) {
    const link = img.closest("a[href]");
    return Boolean(link) && !IMAGE_FILE.test(link.pathname) && link.pathname !== location.pathname;
  }

  function contentImageCount(root) {
    return [...root.querySelectorAll("img")].filter((img) => {
      const box = img.getBoundingClientRect();
      return box.width >= MIN_IMAGE_WIDTH && box.height >= MIN_IMAGE_HEIGHT && !isTeaser(img);
    }).length;
  }

  // Returns the page's main content area.
  function mainArea() {
    return document.querySelector("article") || document.querySelector("main, [role=main]") || document.body;
  }

  function stats(selector) {
    const root = selector ? document.querySelector(selector) : mainArea();
    return { images: contentImageCount(root), text: textLength(root) };
  }

  // Fixed and sticky elements repeat on every printed page or cover content.
  function removeFixed() {
    let removed = 0;
    for (const el of document.querySelectorAll("body *")) {
      const position = getComputedStyle(el).position;
      if (position === "fixed" || position === "sticky") {
        el.remove();
        removed++;
      }
    }
    return removed;
  }

  // Readability drops a figure whose caption is mostly link text. It sees
  // caption links as marked spans, and restoreCaptionLinks turns them back.
  function hideCaptionLinks(root) {
    for (const link of root.querySelectorAll("figcaption a[href]")) {
      const span = root.createElement("span");
      span.dataset.webpdfHref = link.href;
      span.append(...link.childNodes);
      link.replaceWith(span);
    }
  }

  function restoreCaptionLinks(root) {
    for (const span of root.querySelectorAll("span[data-webpdf-href]")) {
      const link = document.createElement("a");
      link.href = span.dataset.webpdfHref;
      link.append(...span.childNodes);
      span.replaceWith(link);
    }
  }

  // MathJax and KaTeX draw equations with CSS that the article loses. Each
  // equation becomes the MathML copy the renderer keeps for screen readers,
  // which Chromium draws without any CSS. querySelectorAll lists outer
  // wrappers first. A wrapper inside a replaced one is detached and skipped.
  const MATH_WRAPPERS = "mjx-container, .katex-display, .katex, .MathJax_Display, .MathJax";

  function useMathML(root) {
    for (const wrapper of root.querySelectorAll(MATH_WRAPPERS)) {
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

  // Runs Readability on a copy of the page, keeps the article for
  // finishArticle, and returns its metadata and the image sources to embed.
  function extract() {
    const copy = document.cloneNode(true);
    hideCaptionLinks(copy);
    useMathML(copy);
    const result = new Readability(copy).parse();
    if (!result) return null;
    article = document.createElement("template");
    article.innerHTML = result.content;
    restoreCaptionLinks(article.content);
    const images = [...article.content.querySelectorAll("img")].map((img) => {
      const picture = img.closest("picture");
      const sources = picture ? [...picture.querySelectorAll("source")] : [];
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

  // Replaces each image source with srcs[i] and returns the article HTML.
  // Without srcset and sizes, the renderer has a single source to load.
  // Without width and height, an image never renders above its natural size.
  function finishArticle(srcs) {
    const images = [...article.content.querySelectorAll("img")];
    images.forEach((img, i) => {
      if (srcs[i]) img.setAttribute("src", srcs[i]);
      for (const name of ["srcset", "sizes", "loading", "width", "height", "data-src", "data-srcset"]) {
        img.removeAttribute(name);
      }
      const picture = img.closest("picture");
      if (picture) picture.replaceWith(img);
    });
    return article.innerHTML;
  }

  return {
    prepareImages,
    scrollThrough,
    pendingImages,
    brokenImages,
    stats,
    removeFixed,
    extract,
    finishArticle,
  };
})();
