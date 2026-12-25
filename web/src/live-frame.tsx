/**
 * A preview that keeps up without reloading. The server always renders the whole page; this works
 * out what is different from the last time and changes only that in the page on screen, so typing
 * in a field changes the words and nothing else moves. The two renders are compared with each
 * other, never with the page on screen, because the page's own scripts alter that one.
 *
 * What can't be changed in place (other scripts, another set of fonts, a list that pages) is
 * loaded in a second frame behind the first, which takes over once it is ready and at the same
 * place, so there's no blank moment either.
 */

import type { Ref } from 'preact';
import { useEffect, useImperativeHandle, useRef } from 'preact/hooks';

const LOAD_LIMIT = 2500; // a slow picture or video doesn't hold up a new frame for longer than this
const REVEAL = /<script src="[^"]*_ps\/reveal\.js"><\/script>/;
const FONT_FACE = /@font-face\s*\{[^}]*\}/g;
/** Set up once by the page's scripts when it loads, so a change to one needs a new frame. */
const SET_UP_ONCE = '[data-ps-paging], [data-ps-search], script';

/** Thrown when a change can't be made in the page on screen. */
class NeedsNewFrame extends Error {}

const parse = (html: string) => new DOMParser().parseFromString(html, 'text/html');

/** The fonts get a style element of their own: otherwise any change of style loads them again. */
function prepare(html: string): string {
  return html.replace(/<style>([\s\S]*?)<\/style>/, (_, css: string) => {
    const fonts = (css.match(FONT_FACE) ?? []).join('\n');
    return `<style data-ps-live="fonts">${fonts}</style><style data-ps-live="page">${css.replace(FONT_FACE, '')}</style>`;
  });
}

const markup = (node: Node) => (node.nodeType === Node.ELEMENT_NODE ? (node as Element).outerHTML : node.nodeValue ?? '');
const same = (a: Node, b: Node) => a.nodeName === b.nodeName && markup(a) === markup(b);

class Patch {
  /** Sections with a script of their own were replaced: they need starting. */
  start = false;

  constructor(private readonly doc: Document) {}

  make(node: Node): Node {
    const made = this.doc.importNode(node, true);
    if (made.nodeType !== Node.ELEMENT_NODE) return made;
    const el = made as Element;
    if (el.matches(SET_UP_ONCE) || el.querySelector(SET_UP_ONCE)) throw new NeedsNewFrame();
    if (el.matches('[data-ps-script]') || el.querySelector('[data-ps-script]')) this.start = true;
    for (const img of [el, ...el.querySelectorAll('img')]) {
      if (img.nodeName !== 'IMG') continue;
      img.setAttribute('decoding', 'sync'); // drawn together with the text around it
      img.setAttribute('loading', 'eager');
    }
    el.querySelectorAll<HTMLElement>('[data-ps-copy]').forEach((b) => { b.hidden = false; });
    return made;
  }

  attributes(live: Element, was: Element, now: Element) {
    for (const { name } of [...was.attributes]) if (!now.hasAttribute(name)) live.removeAttribute(name);
    for (const { name, value } of [...now.attributes]) {
      if (was.getAttribute(name) === value) continue;
      if (name === 'class') { // the page on screen has classes of its own (the selected section)
        live.classList.remove(...was.classList);
        live.classList.add(...now.classList);
      } else live.setAttribute(name, value);
    }
  }

  /** Change `live`, drawn from `was`, into `now`. False when it has to be replaced instead. */
  node(live: Node, was: Node, now: Node): boolean {
    if (same(was, now)) return true;
    if (live.nodeName !== was.nodeName || was.nodeName !== now.nodeName) return false;
    if (was.nodeType !== Node.ELEMENT_NODE) {
      if (live.nodeValue !== was.nodeValue) return false;
      live.nodeValue = now.nodeValue;
      return true;
    }
    const [liveEl, wasEl, nowEl] = [live as Element, was as Element, now as Element];
    if (wasEl.matches('[data-ps-search]')) { // its words can change; the rest was set up on loading
      if (!this.children(liveEl, wasEl, nowEl)) throw new NeedsNewFrame();
      this.attributes(liveEl, wasEl, nowEl);
      return true;
    }
    if (wasEl.matches(SET_UP_ONCE)) throw new NeedsNewFrame();
    if (wasEl.nodeName === 'NOSCRIPT' || wasEl.nodeName === 'TEMPLATE') return false;
    if (wasEl.hasAttribute('data-ps-script')) return this.words(liveEl, wasEl, nowEl);
    if (!this.children(liveEl, wasEl, nowEl)) return false;
    this.attributes(liveEl, wasEl, nowEl);
    return true;
  }

  children(live: Element, was: Element, now: Element): boolean {
    const [l, w, n] = [[...live.childNodes], [...was.childNodes], [...now.childNodes]];
    if (w.length === n.length && w.every((node, i) => same(node, n[i]!))) return true;
    if (l.length !== w.length) return false; // a script has been here
    if (w.length === n.length) {
      w.forEach((node, i) => {
        if (!this.node(l[i]!, node, n[i]!)) (l[i] as ChildNode).replaceWith(this.make(n[i]!));
      });
      return true;
    }
    // Something was added or taken away: keep what is the same on either side of it.
    let head = 0;
    while (head < w.length && head < n.length && same(w[head]!, n[head]!)) head++;
    let tail = 0;
    while (tail < w.length - head && tail < n.length - head && same(w[w.length - 1 - tail]!, n[n.length - 1 - tail]!)) tail++;
    const made = n.slice(head, n.length - tail).map((node) => this.make(node));
    const before = l[l.length - tail] ?? null;
    l.slice(head, l.length - tail).forEach((node) => node.remove());
    made.forEach((node) => live.insertBefore(node, before));
    return true;
  }

  /**
   * A section its own script has altered (slides, tabs). When only words changed, and they can be
   * found on screen without doubt, they are changed there and it stays as it is, on the same slide.
   */
  words(live: Element, was: Element, now: Element): boolean {
    const texts = (root: Element) => {
      const found: Text[] = [];
      const walk = root.ownerDocument.createTreeWalker(root, NodeFilter.SHOW_TEXT);
      while (walk.nextNode()) found.push(walk.currentNode as Text);
      return found;
    };
    const [w, n, l] = [texts(was), texts(now), texts(live)];
    const blank = (root: Element) => {
      const copy = root.cloneNode(true) as Element;
      texts(copy).forEach((t) => { t.data = '-'; });
      return copy.outerHTML;
    };
    if (w.length !== n.length || blank(was) !== blank(now)) return false;
    const changes: [Text[], string][] = [];
    for (let i = 0; i < w.length; i++) {
      const from = w[i]!.data;
      if (from === n[i]!.data) continue;
      const shown = l.filter((t) => t.data === from);
      if (!from.trim() || !shown.length || w.filter((t) => t.data === from).length > 1) return false;
      changes.push([shown, n[i]!.data]);
    }
    changes.forEach(([shown, text]) => shown.forEach((t) => { t.data = text; }));
    return true;
  }

  /** The sections of the page, or of its main part: matched by id, so one can move, come or go. */
  sections(live: Element, was: Element, now: Element) {
    const loose = (el: Element) => [...el.childNodes].filter((n) => n.nodeType === Node.TEXT_NODE).map((n) => n.nodeValue!.trim()).join('');
    if (loose(was) !== loose(now)) throw new NeedsNewFrame();
    const [l, w, n] = [keyed(live), keyed(was), keyed(now)];
    for (const [key, el] of l) if (w.has(key) && !n.has(key)) { el.remove(); l.delete(key); }
    let last: Element | null = null;
    for (const [key, el] of n) {
      const old = w.get(key);
      let shown = old && l.get(key);
      if (old && shown && el.nodeName === 'MAIN' && old.nodeName === 'MAIN') {
        this.sections(shown, old, el);
        this.attributes(shown, old, el);
      } else if (!old || !shown || !this.node(shown, old, el)) {
        const made = this.make(el) as Element;
        if (shown) shown.replaceWith(made);
        shown = made;
      }
      const follows: Element | null = last ? last.nextElementSibling : live.firstElementChild;
      if (follows !== shown) {
        if (last) last.after(shown);
        else live.prepend(shown);
      }
      last = shown;
    }
  }
}

function keyed(parent: Element): Map<string, Element> {
  const out = new Map<string, Element>();
  const seen: Record<string, number> = {};
  for (const el of parent.children) {
    if (el.nodeName === 'SCRIPT') continue;
    const id = el.getAttribute('data-ps-section');
    const name = id ? `section ${id}` : el.nodeName;
    seen[name] = (seen[name] ?? 0) + 1;
    out.set(`${name} ${seen[name]}`, el);
  }
  return out;
}

/** What has to be the same for a page to be changed in place: its scripts, and what its head loads. */
function shell(doc: Document): string {
  const root = doc.documentElement;
  return [
    ...[...root.attributes].map((a) => `${a.name}=${a.value}`),
    ...[...doc.head.children].filter((el) => !el.matches('style, title, meta, [rel="icon"]')).map((el) => el.outerHTML),
    ...[...doc.scripts].map((el) => el.outerHTML),
  ].join('\n');
}

type Slider = { activeIndex: number; slideTo: (index: number, speed: number) => void };

/** The page's sliders by section, so one that is set up again stays on the slide being worked on. */
function sliders(doc: Document): [string, Slider][] {
  return [...doc.querySelectorAll<HTMLElement & { swiper?: Slider }>('[data-ps-section] .swiper')].flatMap((el) => (
    el.swiper ? [[el.closest('[data-ps-section]')!.getAttribute('data-ps-section')!, el.swiper] as [string, Slider]] : []));
}

/** Change the page on screen from one render to the next. False when it needs a new frame. */
function patchPage(live: Document, was: Document, now: Document): boolean {
  if (shell(was) !== shell(now)) return false;
  const win = live.defaultView as (Window & { PS?: { start: () => void } }) | null;
  const y = win?.scrollY ?? 0;
  const patch = new Patch(live);
  const slides = new Map(sliders(live).map(([id, slider]) => [id, slider.activeIndex]));
  try {
    for (const part of ['fonts', 'page']) {
      const find = (doc: Document) => doc.head.querySelector(`style[data-ps-live="${part}"]`);
      const [l, w, n] = [find(live), find(was), find(now)];
      if (!l || !w || !n) return false;
      if (w.textContent !== n.textContent) l.textContent = n.textContent;
    }
    patch.sections(live.body, was.body, now.body);
  } catch (e) {
    if (e instanceof NeedsNewFrame) return false;
    throw e;
  }
  if (patch.start) {
    win?.PS?.start();
    sliders(live).forEach(([id, slider]) => slider.slideTo(slides.get(id) ?? 0, 0));
    // The page can be shorter for a moment while a script sets its section up.
    if (win && win.scrollY !== y) win.scrollTo({ top: y, behavior: 'instant' });
  }
  return true;
}

export interface Live {
  /** Show this render. `page` says which page it is of: another page starts at its top. */
  show: (html: string, page: string) => void;
  readonly doc: Document | null;
}

export function LiveFrame({ live, title, sandbox, width, drawAt, onReady, onChange }: {
  live: Ref<Live>;
  title: string;
  sandbox: string;
  width?: string;
  /** Draw the page at least this wide (px) and shrink it to fit, so a narrow editor still shows the
      layout a real screen of that size gets. */
  drawAt?: number;
  /** A frame has loaded. `opened`: the page was just opened, rather than updated. */
  onReady?: (doc: Document, opened: boolean) => void;
  /** The page on screen was changed in place. */
  onChange?: (doc: Document) => void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const handlers = useRef({ onReady, onChange });
  handlers.current = { onReady, onChange };
  const state = useRef<{
    frame: HTMLIFrameElement | null; page: string; shown: Document | null;
    loading: (() => void) | null; next: string | null;
  }>({ frame: null, page: '', shown: null, loading: null, next: null });

  const load = (html: string, opened: boolean) => {
    const s = state.current;
    s.loading?.();
    const old = s.frame;
    const render = parse(html);
    const frame = document.createElement('iframe');
    frame.title = title;
    frame.setAttribute('sandbox', sandbox);
    if (old) frame.className = 'is-waiting';
    // Sections only enter one after another when a page is opened, not each time it is edited.
    const enters = opened || s.shown?.documentElement.dataset.psMotion !== render.documentElement.dataset.psMotion;
    frame.srcdoc = enters ? html : html.replace(REVEAL, '');
    let done = false;
    const cancel = () => {
      done = true;
      clearTimeout(limit);
      s.loading = null;
      if (s.frame !== frame) frame.remove();
    };
    const ready = () => {
      const doc = frame.contentDocument;
      if (done || !doc?.body?.childElementCount) return;
      done = true;
      clearTimeout(limit);
      s.loading = null;
      const y = opened ? 0 : old?.contentWindow?.scrollY ?? 0;
      s.frame = frame;
      s.shown = render;
      handlers.current.onReady?.(doc, opened);
      if (!opened) frame.contentWindow?.scrollTo({ top: y, behavior: 'instant' });
      frame.className = '';
      // The old one stays underneath until the new one has been drawn.
      if (old) requestAnimationFrame(() => requestAnimationFrame(() => old.remove()));
      const next = s.next;
      s.next = null;
      if (next !== null) update(next);
    };
    const limit = setTimeout(ready, LOAD_LIMIT);
    s.loading = cancel;
    frame.addEventListener('load', ready);
    host.current?.append(frame);
  };

  const update = (html: string) => {
    const s = state.current;
    const doc = s.frame?.contentDocument;
    const now = parse(html);
    if (!doc || !s.shown || !patchPage(doc, s.shown, now)) return load(html, false);
    s.shown = now;
    handlers.current.onChange?.(doc);
  };

  useImperativeHandle(live, () => ({
    show: (raw, page) => {
      const s = state.current;
      const html = prepare(raw);
      if (page !== s.page) {
        s.page = page;
        s.next = null;
        load(html, true);
      } else if (s.loading) s.next = html;
      else update(html);
    },
    get doc() { return state.current.frame?.contentDocument ?? null; },
  }), []);

  useEffect(() => () => state.current.loading?.(), []);

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    const fit = () => {
      const scale = drawAt && el.clientWidth ? Math.min(1, el.clientWidth / drawAt) : 1;
      el.style.setProperty('--fit', String(scale));
    };
    fit();
    const watch = new ResizeObserver(fit);
    watch.observe(el);
    return () => watch.disconnect();
  }, [drawAt]);

  return <div ref={host} class="preview-frame live-frame" style={width ? { width } : undefined} />;
}
