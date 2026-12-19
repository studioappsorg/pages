/**
 * Library: every section type the site can use, with its layouts drawn in the site's brand, and the
 * section packs installed (upload, review and approve scripts, turn on or off for this site, remove,
 * export a type or a layout as a pack).
 */

import type { ComponentChildren } from 'preact';
import { Modal } from '@studioapps/ui';
import { useEffect, useRef, useState } from 'preact/hooks';
import { api, type Component, type PackReview, type PackSummary, type PageSummary, type Variation } from '../api';
import { Thumb } from '../editor/Layouts';
import { navigate } from '../router';
import { GridPages } from '../parts';
import { useSession } from '../session';
import { can, useCurrentSite } from '../site';
import { describe, Notice } from '../ui';

const ORDER = ['Headers', 'Content', 'Layout', 'Actions', 'Collections', 'Your sections', 'Footers'];
/** The pack the section builder saves to. */
const OWN = 'pack:local.your-sections';

function sourceName(source: string, packs: PackSummary[]): string {
  if (!source || source === 'core') return 'Built in';
  if (source === 'template') return 'From a template';
  const id = source.replace(/^pack:/, '');
  return packs.find((p) => p.id === id)?.name ?? id;
}

export function LibraryScreen() {
  const { siteId, error, role } = useCurrentSite();
  const { user } = useSession();
  const owner = user.role === 'owner'; // installing and removing packs: the install's owners
  const manage = can(role).manage; // turning packs on and off, and the section builder: the site's managers
  // Packs used to be a tab here; they're one press away now, so the sections come first (0.29).
  const [packsOpen, setPacksOpen] = useState(false);
  const [components, setComponents] = useState<Component[] | null>(null);
  const [packs, setPacks] = useState<PackSummary[]>([]);
  const [pages, setPages] = useState<PageSummary[]>([]);
  const [reloads, setReloads] = useState(0);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    if (!siteId) return;
    api.siteComponents(siteId).then(setComponents, (e) => setLoadError(describe(e)));
    api.packs().then(setPacks, () => setPacks([]));
    api.pages(siteId).then(setPages, () => setPages([]));
  }, [siteId, reloads]);

  return (
    <div class="screen">
      <header class="page-header">
        <div>
          <h1>Library</h1>
          <p class="muted">The sections this site can use, and their layouts, in your brand.</p>
        </div>
        <div class="page-header__actions">
          {manage && <button type="button" class="btn" onClick={() => navigate('/builder?new=1')}>New section type</button>}
          <button type="button" class="btn" onClick={() => setPacksOpen(true)}>Packs{packs.length ? ` (${packs.length})` : ''}</button>
        </div>
      </header>
      {(error || loadError) && <Notice tone="error">{error ?? loadError}</Notice>}
      {siteId && components && (
        <SectionsTab siteId={siteId} pageId={(pages.find((p) => p.slug === '/') ?? pages[0])?.id ?? null}
                     components={components} packs={packs} manage={manage} />
      )}
      {siteId && packsOpen && (
        <Modal title="Section packs" onClose={() => setPacksOpen(false)}
               intro="More section types and layouts, from a file. Turn each on or off for this site.">
          <div class="ui-modal__body">
            <PacksTab siteId={siteId} packs={packs} owner={owner} manage={manage} onChanged={() => setReloads((n) => n + 1)} />
          </div>
        </Modal>
      )}
    </div>
  );
}

// --------------------------------------------------------------------------- sections

function SectionsTab({ siteId, pageId, components, packs, manage }: {
  siteId: string; pageId: string | null; components: Component[]; packs: PackSummary[]; manage: boolean;
}) {
  const usable = components.filter((c) => c.available !== false && c.id !== 'core/article');
  const [chosen, setChosen] = useState<string>(usable.find((c) => c.id === 'core/hero')?.id ?? usable[0]?.id ?? '');
  const groups = new Map<string, Component[]>();
  for (const c of usable) groups.set(c.category, [...(groups.get(c.category) ?? []), c]);
  const rank = (n: string) => (ORDER.includes(n) ? ORDER.indexOf(n) : ORDER.length);
  const names = [...groups.keys()].sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));
  const component = usable.find((c) => c.id === chosen);
  // One window (0.29): which section, as a choice at the top, and its layouts filling the rest.
  const picker = (
    <label class="field library__pick">
      <span>Section</span>
      <select value={chosen} onChange={(e) => setChosen(e.currentTarget.value)}>
        {names.map((n) => (
          <optgroup key={n} label={n}>
            {groups.get(n)!.map((c) => (
              <option key={c.id} value={c.id}>{c.name} · {c.variations.length} {c.variations.length === 1 ? 'layout' : 'layouts'}</option>
            ))}
          </optgroup>
        ))}
      </select>
    </label>
  );
  return (
    <div class="library library--one">
      {component && pageId && <TypeDetail key={component.id} siteId={siteId} pageId={pageId} component={component} packs={packs} manage={manage} picker={picker} />}
    </div>
  );
}

function TypeDetail({ siteId, pageId, component, packs, manage, picker }: {
  siteId: string; pageId: string; component: Component; packs: PackSummary[]; manage: boolean; picker: ComponentChildren;
}) {
  const [drawn, setDrawn] = useState<(Variation & { html: string })[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.layouts(siteId, { component: component.id, page: pageId, values: null })
      .then((r) => setDrawn(r.variations), (e) => setError(describe(e)));
  }, [siteId, component.id]);
  const typeSource = component.source === 'pack' ? component.variations[0]?.source ?? 'pack' : component.source;
  return (
    <section class="library__detail" aria-labelledby="type-name">
      <div class="library__head">
        <div class="library__which">
          {picker}
          <p class="muted small" id="type-name"><code>{component.id}</code> · {sourceName(typeSource, packs)} · version {component.version}</p>
        </div>
        <div class="actions">
          {manage && component.source !== 'template' && (
            <button type="button" class="btn" onClick={() => navigate(`/builder?type=${encodeURIComponent(component.id)}`)}>New layout</button>
          )}
          <a class="btn" href={api.exportUrl(siteId, component.id)} download
             title="A copy of this type and its layouts to change and upload again as a pack; it appears beside the original. The format is in docs/section-packs.md.">Export as a pack</a>
        </div>
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      {!drawn ? <p class="muted">Drawing the layouts…</p> : (
        <GridPages items={drawn} class="library__layouts">
          {(shown) => shown.map((v) => (
            <li key={v.id} class="layout-card">
              <Thumb html={v.html} title={v.name} fixed />
              <div class="layout-card__body">
                <h3>{v.name}{v.default && <span class="badge">First choice</span>}</h3>
                <p class="muted small">
                  {sourceName(v.source || typeSource, packs)}
                  {v.requires.length > 0 && ` · uses ${v.requires.join(', ')}`}
                  {v.script && ' · runs a script'}
                  {v.fields.length > 0 && ` · ${v.fields.length} setting${v.fields.length > 1 ? 's' : ''} of its own`}
                </p>
                <div class="layout-card__actions">
                  {manage && component.source !== 'template' && (
                    <button type="button" class="link-btn small"
                            onClick={() => navigate(`/builder?type=${encodeURIComponent(component.id)}&layout=${encodeURIComponent(v.id)}`)}>
                      {(v.source || typeSource) === OWN ? 'Edit' : 'Duplicate and edit'}
                    </button>
                  )}
                  <a class="link-btn small" href={api.exportUrl(siteId, component.id, v.id)} download>Export this layout</a>
                </div>
              </div>
            </li>
          ))}
        </GridPages>
      )}
    </section>
  );
}

// --------------------------------------------------------------------------- packs

function PacksTab({ siteId, packs, owner, manage, onChanged }: {
  siteId: string; packs: PackSummary[]; owner: boolean; manage: boolean; onChanged: () => void;
}) {
  const [onHere, setOnHere] = useState<Record<string, boolean>>({});
  const [review, setReview] = useState<PackReview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  useEffect(() => {
    api.sitePacks(siteId).then((list) => setOnHere(Object.fromEntries(list.map((p) => [p.id, p.on]))), () => undefined);
  }, [siteId, packs]);

  const upload = async (f: File) => {
    setBusy(true); setError(null); setMessage(null);
    const result = await api.uploadPack(f);
    setBusy(false);
    if (result.error || !result.review) {
      setError([result.error, ...result.report.errors].filter(Boolean).join(' · '));
      return;
    }
    setReview(result.review);
  };
  const toggle = async (id: string, on: boolean) => {
    try { await api.setSitePack(siteId, id, on); setOnHere({ ...onHere, [id]: on }); onChanged(); } catch (e) { setError(describe(e)); }
  };
  const remove = async (p: PackSummary) => {
    const used = Object.entries(p.used ?? {}).map(([site, n]) => `${n} in ${site}`).join(', ');
    const warning = used ? `\n\nSections using it: ${used}. Its layouts go back to each type's first layout; its own section types stop showing (their content is kept).` : '';
    if (!confirm(`Remove ${p.name} from this install?${warning}`)) return;
    try { await api.removePack(p.id); setMessage(`${p.name} was removed.`); onChanged(); } catch (e) { setError(describe(e)); }
  };

  return (
    <div class="packs">
      {error && <Notice tone="error">{error}</Notice>}
      {message && <Notice tone="success">{message}</Notice>}
      {owner && (
        <div class="packs__upload card">
          <div>
            <h2>Add a pack</h2>
            <p class="muted small">A zip of section types and layouts. You'll see what it adds, and approve any scripts,
              before it's installed. Packs are installed for every site and can be turned off for one.</p>
          </div>
          <input ref={file} type="file" accept=".zip,application/zip" hidden
                 onChange={(e) => { const f = e.currentTarget.files?.[0]; if (f) void upload(f); e.currentTarget.value = ''; }} />
          <button type="button" class="btn btn--primary" disabled={busy} onClick={() => file.current?.click()}>
            {busy ? 'Checking…' : 'Upload a pack…'}
          </button>
        </div>
      )}
      {packs.length === 0 ? <p class="muted">No packs installed yet.</p> : (
        <ul class="pack-list" role="list">
          {packs.map((p) => (
            <li key={p.id} class="card pack">
              <div class="pack__main">
                <h3>{p.name} <span class="muted small">{p.version}</span></h3>
                <p class="muted small">{[p.author && `by ${p.author}`, p.license, p.scripts ? 'scripts approved' : 'no scripts'].filter(Boolean).join(' · ')}</p>
                {p.description && <p class="small">{p.description}</p>}
                <p class="small">
                  {[...p.types.map((t) => `${t.name} (new, ${t.variations.length} layouts)`),
                    ...p.additions.map((a) => `${a.variations.length} more for ${a.type}`)].join(' · ')}
                </p>
              </div>
              <div class="pack__side">
                <label class="check">
                  <input type="checkbox" checked={onHere[p.id] ?? true} disabled={!manage} onChange={(e) => void toggle(p.id, e.currentTarget.checked)} />
                  <span>On for this site</span>
                </label>
                {owner && <button type="button" class="btn btn--small" onClick={() => void remove(p)}>Remove</button>}
              </div>
            </li>
          ))}
        </ul>
      )}
      {review && (
        <ReviewDialog review={review} onClose={() => { void api.discardPack(review.token).catch(() => undefined); setReview(null); }}
                      onInstalled={(p) => { setReview(null); setMessage(`${p.name} ${p.version} is installed.`); onChanged(); }} />
      )}
    </div>
  );
}

/** -1, 0 or 1: how version `a` compares with `b` ("1.0.10" is newer than "1.0.9"). */
function compareVersions(a: string, b: string): number {
  const pa = a.split('.').map((n) => parseInt(n, 10) || 0);
  const pb = b.split('.').map((n) => parseInt(n, 10) || 0);
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
    const d = (pa[i] ?? 0) - (pb[i] ?? 0);
    if (d !== 0) return d < 0 ? -1 : 1;
  }
  return 0;
}

function ReviewDialog({ review, onClose, onInstalled }: {
  review: PackReview; onClose: () => void; onInstalled: (p: PackSummary) => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [approve, setApprove] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const done = useRef(false);
  useEffect(() => { ref.current?.showModal(); }, []);
  const { pack, report, scripts, installed } = review;
  // Same version again: a reinstall. Older than what's installed: going back. Otherwise new or an update.
  const kind = !installed ? 'install' : (() => {
    const c = compareVersions(pack.version, installed.version);
    return c === 0 ? 'reinstall' : c < 0 ? 'older' : 'update';
  })();
  const title = { install: `Install ${pack.name}`, update: `Update ${pack.name}`,
                  reinstall: `Reinstall ${pack.name}`, older: `Go back to an older ${pack.name}` }[kind];
  const action = { install: 'Install', update: 'Update', reinstall: 'Reinstall', older: 'Install older version' }[kind];
  const install = async () => {
    setBusy(true);
    try {
      const p = await api.installPack(review.token, approve);
      done.current = true;
      ref.current?.close();
      onInstalled(p);
    } catch (e) { setError(describe(e)); setBusy(false); }
  };
  return (
    <dialog ref={ref} class="modal modal--wide" aria-label={title}
            onClose={() => { if (!done.current) onClose(); }}>
      <div class="modal__head">
        <h2>{title}</h2>
        <button type="button" class="icon-btn" aria-label="Close" onClick={() => ref.current?.close()}>✕</button>
      </div>
      <div class="modal__body review">
        {error && <Notice tone="error">{error}</Notice>}
        <p class="muted small">
          {pack.version}{pack.author && ` · by ${pack.author}`}{pack.license && ` · ${pack.license}`}
          {kind === 'update' && installed && ` · replaces ${installed.version}`}
          {kind === 'older' && installed && ` · replaces the newer ${installed.version}`}
        </p>
        {kind === 'reinstall' && <Notice tone="info">This version is already installed. Reinstalling replaces it with this copy; sections already using it keep their content.</Notice>}
        {kind === 'older' && <Notice tone="info">{installed?.version} is installed, which is newer. Installing {pack.version} goes back to the older version.</Notice>}
        {pack.description && <p>{pack.description}</p>}
        <h3>It adds</h3>
        <ul>
          {pack.types.map((t) => (
            <li key={t.id}><strong>{t.name}</strong> (a new section type), with {t.variations.length === 1 ? 'one layout' : `${t.variations.length} layouts`}:
              <ul class="review__layouts">{t.variations.map((v) => <li key={v}>{v}</li>)}</ul></li>
          ))}
          {pack.additions.map((a) => (
            <li key={a.type}>Layouts for <code>{a.type}</code>:
              <ul class="review__layouts">{a.variations.map((v) => <li key={v}>{v}</li>)}</ul></li>
          ))}
        </ul>
        {(report.removed.length > 0 || report.warnings.length > 0) && (
          <>
            <h3>Left out</h3>
            <ul class="small">
              {[...report.warnings, ...report.removed].map((r, i) => <li key={i}>{r}</li>)}
            </ul>
          </>
        )}
        {scripts.length > 0 && (
          <div class="review__scripts">
            <h3>Scripts</h3>
            <p class="small">These layouts run JavaScript. Approve them only if you trust whoever made the pack: they run on
              your published site and in the editor's preview, where you're signed in. Without approval they're left out and
              the layouts still show their content.</p>
            {scripts.map((s) => (
              <details key={s.layout}>
                <summary><strong>{s.name}</strong> <span class="muted small">({s.layout}{s.requires.length ? `, uses ${s.requires.join(', ')}` : ''})</span></summary>
                {s.script ? <pre class="review__code">{s.script}</pre> : <p class="muted small">Interactive HTML only (Alpine.js).</p>}
              </details>
            ))}
            <label class="check">
              <input type="checkbox" checked={approve} onChange={(e) => setApprove(e.currentTarget.checked)} />
              <span>I trust this pack: allow its scripts</span>
            </label>
          </div>
        )}
      </div>
      <div class="modal__foot">
        <button type="button" class="btn" onClick={() => ref.current?.close()}>Cancel</button>
        <button type="button" class="btn btn--primary" disabled={busy} onClick={() => void install()}>
          {busy ? 'Installing…' : action}{scripts.length > 0 && !approve ? ' without scripts' : ''}
        </button>
      </div>
    </dialog>
  );
}
