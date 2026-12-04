/**
 * The Brand screen's font picker: the brand's own fonts (from its template or uploaded), then every
 * Google font, searchable, each shown in its own face. Google fonts are shown from this install
 * (which downloads each sample once), so the browser never contacts a font service.
 */
import { useEffect, useRef, useState } from 'preact/hooks';
import { api, type CatalogueFont, type FontFile } from '../api';
import { BASE } from '../studio';

const KINDS: [CatalogueFont['kind'] | '', string][] = [
  ['', 'All'], ['serif', 'Serif'], ['sans', 'Sans serif'], ['display', 'Display'], ['hand', 'Handwriting'], ['mono', 'Monospace'],
];
const KIND_LABEL: Record<string, string> = Object.fromEntries(KINDS.slice(1));
const PAGE = 40;
const SAMPLE = 'Calm, clear websites for good small businesses';

let catalogue: Promise<CatalogueFont[]> | null = null;
export function fontCatalogue(): Promise<CatalogueFont[]> {
  catalogue ??= api.fontCatalogue().then((a) => a.fonts, (e: unknown) => { catalogue = null; throw e; });
  return catalogue;
}

const faces = new Map<string, Promise<void>>();
/** Loads a font file under its own private name, so a sample can be drawn in it. */
export function useFace(url: string | null, visible: boolean): string | undefined {
  const key = (url ?? '').replace(/[^A-Za-z0-9]+/g, '-').slice(-80);
  const [readyKey, setReadyKey] = useState('');
  useEffect(() => {
    if (!url || !visible || readyKey === key) return;
    let loading = faces.get(key);
    if (!loading) {
      const face = new FontFace(`ps-pick-${key}`, `url("${url}")`);
      loading = face.load().then((f) => { document.fonts.add(f); });
      faces.set(key, loading);
    }
    let live = true;
    loading.then(() => { if (live) setReadyKey(key); }, () => undefined);
    return () => { live = false; };
  }, [url, visible]);
  return url && readyKey === key ? `"ps-pick-${key}", system-ui, sans-serif` : undefined;
}

export function useVisible<T extends Element>(): [preact.RefObject<T | null>, boolean] {
  const ref = useRef<T>(null);
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || visible) return;
    const watch = new IntersectionObserver((seen) => { if (seen.some((s) => s.isIntersecting)) setVisible(true); }, { rootMargin: '120px' });
    watch.observe(el);
    return () => watch.disconnect();
  }, [visible]);
  return [ref, visible];
}

/** Where to draw a family from: the brand's own file for it, or the Google sample. */
function sourceOf(siteId: string, family: string, files: FontFile[], fonts: CatalogueFont[]): string | null {
  const own = files.find((f) => f.family === family && f.style === 'normal' && (f.subset ?? 'latin') === 'latin');
  if (own) return `${BASE}/site/${encodeURIComponent(siteId)}/${own.file}`;
  const google = fonts.find((f) => f.family === family);
  return google ? api.fontSampleUrl(google.id) : null;
}

function FontRow({ siteId, family, detail, files, fonts, current, onPick }: {
  siteId: string; family: string; detail: string; files: FontFile[]; fonts: CatalogueFont[]; current: boolean; onPick: () => void;
}) {
  const [ref, visible] = useVisible<HTMLButtonElement>();
  const url = family === 'System' ? null : sourceOf(siteId, family, files, fonts);
  const face = useFace(url, visible);
  return (
    <button ref={ref} type="button" class="font-picker__row" aria-pressed={current} onClick={onPick}>
      <span class="font-picker__name" style={{ fontFamily: family === 'System' ? 'system-ui, sans-serif' : face }}>{family}</span>
      <span class="font-picker__sample" style={{ fontFamily: family === 'System' ? 'system-ui, sans-serif' : face }} aria-hidden="true">{SAMPLE}</span>
      <span class="font-picker__detail">{detail}</span>
    </button>
  );
}

function describeGoogle(f: CatalogueFont): string {
  const weights = f.variable ? 'every weight' : f.weights.length === 1 ? 'one weight' : `${f.weights.length} weights`;
  return [KIND_LABEL[f.kind] ?? f.kind, weights, f.italic ? 'italics' : '', f.licence].filter(Boolean).join(' · ');
}

export function FontPicker({ siteId, label, value, files, busy, onPick }: {
  siteId: string; label: string; value: string; files: FontFile[]; busy: boolean; onPick: (family: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [fonts, setFonts] = useState<CatalogueFont[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [query, setQuery] = useState('');
  const [kind, setKind] = useState<CatalogueFont['kind'] | ''>('');
  const [shown, setShown] = useState(PAGE);
  useEffect(() => {
    fontCatalogue().then(setFonts, () => setFailed(true));
  }, []);
  const [nowRef, nowVisible] = useVisible<HTMLButtonElement>();
  const nowUrl = value === 'System' || !fonts ? null : sourceOf(siteId, value, files, fonts);
  const nowFace = useFace(nowUrl, nowVisible);

  const own = [...new Set(files.filter((f) => f.source !== 'google').map((f) => f.family))];
  const words = query.trim().toLowerCase();
  // The closest names first: "lora" finds Lora before Explora.
  const rank = (f: CatalogueFont) => { const n = f.family.toLowerCase(); return n === words ? 0 : n.startsWith(words) ? 1 : 2; };
  const found = (fonts ?? []).filter((f) => (!kind || f.kind === kind) && (!words || f.family.toLowerCase().includes(words)))
    .sort((a, b) => rank(a) - rank(b));
  const pick = (family: string) => { setOpen(false); onPick(family); };

  return (
    <div class="field font-picker">
      <span>{label}</span>
      <button ref={nowRef} type="button" class="font-picker__now" aria-expanded={open} disabled={busy} onClick={() => setOpen(!open)}>
        <span style={{ fontFamily: value === 'System' ? 'system-ui, sans-serif' : nowFace }}>{busy ? 'Downloading…' : value}</span>
        <span aria-hidden="true">▾</span>
      </button>
      {open && (
        <div class="font-picker__panel">
          {own.length > 0 && !words && (
            <div class="font-picker__group" role="group" aria-label="This brand's fonts">
              <h4>This brand's fonts</h4>
              {own.map((family) => (
                <FontRow key={family} siteId={siteId} family={family} files={files} fonts={fonts ?? []} current={family === value}
                         detail={files.some((f) => f.family === family && f.source === 'upload') ? 'Uploaded' : 'Comes with the template'}
                         onPick={() => pick(family)} />
              ))}
            </div>
          )}
          <div class="font-picker__bar">
            <input type="search" aria-label="Find a font" placeholder="Find a Google font" value={query}
                   onInput={(e) => { setQuery(e.currentTarget.value); setShown(PAGE); }} />
            <div class="font-picker__kinds" role="group" aria-label="Kind of font">
              {KINDS.map(([k, name]) => (
                <button key={k} type="button" class="chip" aria-pressed={kind === k} onClick={() => { setKind(k); setShown(PAGE); }}>{name}</button>
              ))}
            </div>
          </div>
          <div class="font-picker__list" role="group" aria-label="Google fonts">
            {!words && !kind && (
              <FontRow siteId={siteId} family="System" files={files} fonts={[]} current={value === 'System'}
                       detail="Each visitor's own system font: nothing to download" onPick={() => pick('System')} />
            )}
            {failed && <p class="hint">The list of Google fonts couldn't be loaded.</p>}
            {!fonts && !failed && <p class="hint">Loading the fonts…</p>}
            {found.slice(0, shown).map((f) => (
              <FontRow key={f.id} siteId={siteId} family={f.family} files={files} fonts={fonts ?? []} current={f.family === value}
                       detail={describeGoogle(f)} onPick={() => pick(f.family)} />
            ))}
            {fonts && found.length === 0 && <p class="hint">No Google font matches.</p>}
            {found.length > shown && (
              <button type="button" class="btn btn--small" onClick={() => setShown(shown + PAGE)}>
                Show more ({found.length - shown} left)
              </button>
            )}
          </div>
          <small class="hint">Google fonts are downloaded once and published with your site, so visitors never contact Google.</small>
        </div>
      )}
    </div>
  );
}
