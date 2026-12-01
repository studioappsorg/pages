/**
 * Templates, laid out like WordPress's Themes screen: installed templates as cards with the
 * active one first, details, a live preview of your own content in another template, activating
 * (your pages, sections and images stay), uploading a zip, and exporting your site as a template.
 */

import type { ComponentChildren } from 'preact';
import { useEffect, useRef, useState } from 'preact/hooks';
import {
  api, type ActivationPlan, type ImportReport, type PageSummary, type TemplateDetails, type TemplateSummary,
} from '../api';
import { navigate } from '../router';
import { useSession } from '../session';
import { can, rememberSite, useCurrentSite } from '../site';
import { describe, Notice } from '../ui';

type Dialog =
  | { kind: 'details'; id: string }
  | { kind: 'preview'; id: string }
  | { kind: 'activate'; id: string; plan: ActivationPlan }
  | { kind: 'upload' }
  | { kind: 'export' }
  | null;

export function Templates() {
  const { siteId, sites, role } = useCurrentSite();
  const { user } = useSession();
  const owner = user.role === 'owner'; // uploading, deleting and starting sites: the install's owners
  const manage = can(role).manage; // activating a template on this site, exporting it: its managers
  const [list, setList] = useState<TemplateSummary[] | null>(null);
  const [dialog, setDialog] = useState<Dialog>(null);
  const [message, setMessage] = useState<{ tone: 'success' | 'error'; text: string } | null>(null);
  const [query, setQuery] = useState('');

  const reload = () => api.templates().then(setList, (e) => setMessage({ tone: 'error', text: describe(e) }));
  useEffect(() => void reload(), []);

  const site = sites?.find((s) => s.id === siteId);
  const isActive = (t: TemplateSummary) => Boolean(siteId && t.active_on.includes(siteId));
  const shown = (list ?? [])
    .filter((t) => !query || `${t.name} ${t.description} ${t.tags.join(' ')}`.toLowerCase().includes(query.toLowerCase()))
    .sort((a, b) => Number(isActive(b)) - Number(isActive(a)));

  const startActivate = async (id: string) => {
    if (!siteId) return;
    try {
      const plan = await api.activationPlan(siteId, id);
      setDialog({ kind: 'activate', id, plan });
    } catch (e) {
      setMessage({ tone: 'error', text: describe(e) });
    }
  };

  return (
    <main class="content content--wide">
      <div class="page-header">
        <div>
          <h1>Templates</h1>
          <p class="muted">{site ? `For ${site.name}. ` : ''}Activating a template changes the design; your pages, sections and images stay.</p>
        </div>
        <div class="page-header__actions">
          <input class="search" type="search" placeholder="Search templates" aria-label="Search templates"
                 value={query} onInput={(e) => setQuery(e.currentTarget.value)} />
          {manage && siteId && <button type="button" class="btn" onClick={() => setDialog({ kind: 'export' })}>Export as template</button>}
        </div>
      </div>
      {message && <Notice tone={message.tone}>{message.text}</Notice>}

      <ul class="template-grid">
        {shown.map((t) => (
          <li key={t.id} class={`template-card${isActive(t) ? ' is-active' : ''}`}>
            <button type="button" class="template-card__shot" onClick={() => setDialog({ kind: 'details', id: t.id })}
                    aria-label={`${t.name}: details`}>
              <img src={api.templateScreenshot(t.id, t.version)} alt="" loading="lazy" />
              <span class="template-card__more" aria-hidden="true">Template details</span>
            </button>
            <div class="template-card__foot">
              <div class="template-card__name">
                <strong>{t.name}</strong>
                {isActive(t) && <span class="badge badge--active">Active</span>}
              </div>
              <div class="template-card__actions">
                {isActive(t) ? (
                  <button type="button" class="btn btn--small" onClick={() => navigate('/settings')}>Customise</button>
                ) : (
                  <>
                    {manage && <button type="button" class="btn btn--small btn--primary" onClick={() => void startActivate(t.id)}>Activate</button>}
                    <button type="button" class="btn btn--small" onClick={() => setDialog({ kind: 'preview', id: t.id })}>Live preview</button>
                  </>
                )}
              </div>
            </div>
          </li>
        ))}
        {owner && (
          <li class="template-card template-card--add">
            <button type="button" onClick={() => setDialog({ kind: 'upload' })}>
              <span class="template-card__plus" aria-hidden="true">＋</span>
              Add template
            </button>
          </li>
        )}
      </ul>

      {dialog?.kind === 'details' && siteId && (
        <DetailsDialog id={dialog.id} siteId={siteId} owner={owner} manage={manage} onClose={() => setDialog(null)}
                       onPreview={() => setDialog({ kind: 'preview', id: dialog.id })}
                       onActivate={() => void startActivate(dialog.id)}
                       onDone={(text) => { setDialog(null); setMessage({ tone: 'success', text }); void reload(); }} />
      )}
      {dialog?.kind === 'preview' && siteId && (
        <PreviewDialog id={dialog.id} siteId={siteId} owner={manage} name={list?.find((t) => t.id === dialog.id)?.name ?? ''}
                       onClose={() => setDialog(null)} onActivate={() => void startActivate(dialog.id)} />
      )}
      {dialog?.kind === 'activate' && siteId && (
        <ActivateDialog siteId={siteId} plan={dialog.plan} name={list?.find((t) => t.id === dialog.id)?.name ?? ''}
                        onClose={() => setDialog(null)}
                        onDone={(name) => { setDialog(null); setMessage({ tone: 'success', text: `${name} is now active.` }); void reload(); }} />
      )}
      {dialog?.kind === 'upload' && (
        <UploadDialog onClose={() => { setDialog(null); void reload(); }} />
      )}
      {dialog?.kind === 'export' && siteId && (
        <ExportDialog siteId={siteId} siteName={site?.name ?? 'My site'} authorName={user.name} onClose={() => setDialog(null)} />
      )}
    </main>
  );
}

/** A modal <dialog> that opens itself and reports when it closes. */
function Modal({ title, wide, onClose, children, foot }: {
  title: string; wide?: 'wide' | 'full'; onClose: () => void; children: ComponentChildren; foot?: ComponentChildren;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog ref={ref} class={`modal${wide ? ` modal--${wide}` : ''}`} onClose={onClose} aria-label={title}>
      <div class="modal__head">
        <h2>{title}</h2>
        <button type="button" class="icon-btn" aria-label="Close" onClick={() => ref.current?.close()}>✕</button>
      </div>
      <div class="modal__body">{children}</div>
      {foot && <div class="modal__foot">{foot}</div>}
    </dialog>
  );
}

// --------------------------------------------------------------------------- details

function DetailsDialog({ id, siteId, owner, manage, onClose, onPreview, onActivate, onDone }: {
  id: string; siteId: string; owner: boolean; manage: boolean; onClose: () => void; onPreview: () => void; onActivate: () => void;
  onDone: (message: string) => void;
}) {
  const [t, setT] = useState<TemplateDetails | null>(null);
  const [pick, setPick] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api.template(id).then(setT, (e) => setError(describe(e)));
  }, [id]);
  const active = Boolean(t?.active_on.includes(siteId));

  const act = async (action: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(describe(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title={t?.name ?? 'Template'} wide="wide" onClose={onClose}
           foot={t && (
             <>
               {owner && !active && t.active_on.length === 0 && (
                 <button type="button" class="btn btn--danger" disabled={busy}
                         onClick={() => void act(async () => {
                           if (!confirm(`Delete ${t.name} from this install?`)) return;
                           await api.deleteTemplate(t.id);
                           onDone(`${t.name} was deleted.`);
                         })}>Delete</button>
               )}
               <span class="muted small">{active ? 'Active on this site' : ''}</span>
               {owner && (
                 <button type="button" class="btn" disabled={busy}
                         onClick={() => void act(async () => {
                           const name = prompt('Name for the new site:', t.name);
                           if (!name) return;
                           const site = await api.createSite(t.id, name);
                           rememberSite(site.id);
                           navigate(`/pages/${site.id}`);
                         })}>Start a new site with it</button>
               )}
               {!active && <button type="button" class="btn" onClick={onPreview}>Live preview</button>}
               {manage && !active && <button type="button" class="btn btn--primary" onClick={onActivate}>Activate</button>}
             </>
           )}>
      {error && <Notice tone="error">{error}</Notice>}
      {t && (
        <div class="template-details">
          <img class="template-details__shot" src={api.templateScreenshot(t.id, t.version)} alt={`${t.name} screenshot`} />
          <div class="template-details__info">
            <p class="template-details__meta">
              Version {t.version}{t.author.name ? ` · by ${t.author.name}` : ''}{t.license ? ` · ${t.license}` : ''}
            </p>
            {t.description && <p>{t.description}</p>}
            {t.tags.length > 0 && <p class="tags">{t.tags.map((tag) => <span key={tag} class="tag">{tag}</span>)}</p>}
            {t.derivedFrom && <p class="muted small">Built on {t.derivedFrom.id} {t.derivedFrom.version}</p>}
            {t.fonts.length > 0 && <p class="muted small">Fonts included: {t.fonts.join(', ')}</p>}
            {t.components.some((c) => c.own) && (
              <p class="muted small">Its own sections: {t.components.filter((c) => c.own).map((c) => c.name).join(', ')}</p>
            )}
            {t.readme_html && <div class="readme" dangerouslySetInnerHTML={{ __html: t.readme_html }} />}
            <h3 class="panel-title">Pages</h3>
            <ul class="template-pages">
              {t.pages.map((p) => (
                <li key={p.id}>
                  <label class="check">
                    <input type="checkbox" checked={pick.includes(p.id)}
                           onChange={(e) => setPick(e.currentTarget.checked ? [...pick, p.id] : pick.filter((x) => x !== p.id))} />
                    <span>{p.title} <span class="muted">{p.slug} · {p.sections} sections</span></span>
                  </label>
                </li>
              ))}
            </ul>
            <button type="button" class="btn btn--small" disabled={!pick.length || busy}
                    onClick={() => void act(async () => {
                      const r = await api.importPages(siteId, t.id, pick);
                      onDone(`Added ${r.pages.length} page${r.pages.length === 1 ? '' : 's'} as drafts. Find them under Pages.`);
                    })}>Add the ticked pages to this site</button>
          </div>
        </div>
      )}
    </Modal>
  );
}

// --------------------------------------------------------------------------- live preview

function PreviewDialog({ id, siteId, name, owner, onClose, onActivate }: {
  id: string; siteId: string; name: string; owner: boolean; onClose: () => void; onActivate: () => void;
}) {
  const [pages, setPages] = useState<PageSummary[]>([]);
  const [page, setPage] = useState<string | undefined>(undefined);
  const [mode, setMode] = useState<'light' | 'dark'>('light');
  const frame = useRef<HTMLIFrameElement>(null);
  useEffect(() => {
    api.pages(siteId).then(setPages, () => setPages([]));
  }, [siteId]);
  const apply = () => {
    const doc = frame.current?.contentDocument;
    if (doc?.documentElement) {
      doc.documentElement.dataset.theme = mode;
      doc.addEventListener('click', (e) => { if ((e.target as Element).closest('a')) e.preventDefault(); }, true);
    }
  };
  useEffect(apply, [mode]);
  return (
    <Modal title={`Live preview: ${name}`} wide="full" onClose={onClose}
           foot={(
             <>
               <label class="inline-field">
                 <span>Page</span>
                 <select value={page ?? ''} onChange={(e) => setPage(e.currentTarget.value || undefined)}>
                   {pages.map((p) => <option key={p.id} value={p.slug === '/' ? '' : p.id}>{p.title}</option>)}
                 </select>
               </label>
               <div class="segmented" role="group" aria-label="Mode">
                 <button type="button" aria-pressed={mode === 'light'} onClick={() => setMode('light')}>Light</button>
                 <button type="button" aria-pressed={mode === 'dark'} onClick={() => setMode('dark')}>Dark</button>
               </div>
               <span class="muted small">Your content, in this template's design. Nothing changes until you activate.</span>
               {owner && <button type="button" class="btn btn--primary" onClick={onActivate}>Activate</button>}
             </>
           )}>
      <iframe ref={frame} class="preview-frame preview-frame--dialog" title={`${name} preview`} sandbox="allow-same-origin"
              src={api.templatePreviewUrl(siteId, id, page)} onLoad={apply} />
    </Modal>
  );
}

// --------------------------------------------------------------------------- activate

function ActivateDialog({ siteId, plan, name, onClose, onDone }: {
  siteId: string; plan: ActivationPlan; name: string; onClose: () => void; onDone: (name: string) => void;
}) {
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.activate(siteId, plan.template, Object.fromEntries(Object.entries(mapping).filter(([, v]) => v)));
      onDone(name);
    } catch (e) {
      setError(describe(e));
      setBusy(false);
    }
  };
  return (
    <Modal title={`Activate ${name}`} onClose={onClose}
           foot={(
             <>
               <button type="button" class="btn" onClick={onClose}>Cancel</button>
               <button type="button" class="btn btn--primary" disabled={busy} onClick={() => void go()}>
                 {busy ? 'Activating…' : 'Activate'}
               </button>
             </>
           )}>
      {error && <Notice tone="error">{error}</Notice>}
      <p>The site's colours, fonts and layout change to {name}. All your pages, sections, images and settings stay.</p>
      {plan.choices.length > 0 ? (
        <div class="activate-choices">
          <p class="muted small">
            These sections use components {name} doesn't have. They'll keep working in the new colours and fonts,
            or you can switch them to one of {name}'s sections now.
          </p>
          {plan.choices.map((c) => (
            <label key={c.component} class="field">
              <span>{c.name} <span class="muted">({c.sections} on {c.pages.join(', ')})</span></span>
              <select value={mapping[c.component] ?? ''} onChange={(e) => setMapping({ ...mapping, [c.component]: e.currentTarget.value })}>
                <option value="">Keep as it is</option>
                {c.options.map((o) => <option key={o.id} value={o.id}>Switch to {o.name}</option>)}
              </select>
            </label>
          ))}
        </div>
      ) : (
        <p class="muted small">Every section on this site has a match in {name}.</p>
      )}
    </Modal>
  );
}

// --------------------------------------------------------------------------- upload

function UploadDialog({ onClose }: { onClose: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ name?: string; report: ImportReport; error?: string } | null>(null);
  const upload = async (file: File) => {
    setBusy(true);
    setResult(null);
    try {
      const r = await api.uploadTemplate(file);
      setResult({ name: r.template?.name, report: r.report, error: r.error });
    } catch (e) {
      setResult({ report: { errors: [], warnings: [], removed: [] }, error: describe(e) });
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal title="Add template" onClose={onClose}
           foot={<button type="button" class="btn" onClick={onClose}>{result?.name ? 'Done' : 'Close'}</button>}>
      <div class="tabs tabs--inline" role="tablist">
        <button type="button" role="tab" aria-selected="true">Upload</button>
        <button type="button" role="tab" aria-selected="false" disabled title="Coming in a later version">Library</button>
      </div>
      <p class="muted">Upload a template .zip. It's checked before anything is installed: scripts, event handlers and
        anything that could reach outside its own section are taken out, and you'll see a report.</p>
      <div class="upload-drop" onDragOver={(e) => e.preventDefault()}
           onDrop={(e) => { e.preventDefault(); const f = e.dataTransfer?.files[0]; if (f) void upload(f); }}>
        <button type="button" class="btn btn--primary" disabled={busy} onClick={() => input.current?.click()}>
          {busy ? 'Checking…' : 'Choose a .zip'}
        </button>
        <span class="muted small">or drop it here (up to 50 MB)</span>
        <input ref={input} type="file" accept=".zip,application/zip" hidden
               onChange={(e) => { const f = e.currentTarget.files?.[0]; if (f) void upload(f); e.currentTarget.value = ''; }} />
      </div>
      {result && (
        <div class="report">
          {result.error ? <Notice tone="error">Not installed: {result.error}</Notice> : <Notice tone="success">{result.name} is installed.</Notice>}
          <ReportList title="Problems" items={result.report.errors} />
          <ReportList title="Taken out" items={result.report.removed} />
          <ReportList title="Notes" items={result.report.warnings} />
        </div>
      )}
    </Modal>
  );
}

function ReportList({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null;
  return (
    <div>
      <h3 class="panel-title">{title}</h3>
      <ul class="report__list">{items.map((i) => <li key={i}>{i}</li>)}</ul>
    </div>
  );
}

// --------------------------------------------------------------------------- export

function ExportDialog({ siteId, siteName, authorName, onClose }: {
  siteId: string; siteName: string; authorName: string; onClose: () => void;
}) {
  const slug = siteName.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'my-site';
  const [name, setName] = useState(siteName);
  const [id, setId] = useState(`local.templates.${slug}`);
  const [version, setVersion] = useState('1.0.0');
  const [description, setDescription] = useState('');
  const [license, setLicense] = useState('MIT');
  const [withContent, setWithContent] = useState(true);
  const [pages, setPages] = useState<PageSummary[]>([]);
  const [chosen, setChosen] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api.pages(siteId).then(setPages, () => setPages([]));
  }, [siteId]);
  const picked = chosen ?? pages.map((p) => p.id);

  const go = async () => {
    setBusy(true);
    setError(null);
    try {
      const { blob, name: file } = await api.exportSite(siteId, {
        name, id, version, description, license, with_content: withContent,
        pages: picked.length === pages.length ? null : picked,
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = file;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      onClose();
    } catch (e) {
      setError(describe(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title="Export as template" onClose={onClose}
           foot={(
             <>
               <button type="button" class="btn" onClick={onClose}>Cancel</button>
               <button type="button" class="btn btn--primary" disabled={busy || !picked.length} onClick={() => void go()}>
                 {busy ? 'Making the zip…' : 'Download .zip'}
               </button>
             </>
           )}>
      {error && <Notice tone="error">{error}</Notice>}
      <div class="form">
        <div class="form-grid">
          <label class="field"><span>Template name</span><input value={name} onInput={(e) => setName(e.currentTarget.value)} /></label>
          <label class="field"><span>Version</span><input value={version} onInput={(e) => setVersion(e.currentTarget.value)} /></label>
        </div>
        <div class="field">
          <label for="export-id">Id</label>
          <input id="export-id" value={id} spellcheck={false} aria-describedby="export-id-hint" onInput={(e) => setId(e.currentTarget.value)} />
          <small class="hint" id="export-id-hint">Unique for this template, like com.yourname.templates.harbour. Keep it the same for new versions.</small>
        </div>
        <label class="field"><span>Description</span>
          <textarea rows={2} value={description} onInput={(e) => setDescription(e.currentTarget.value)} /></label>
        <div class="form-grid">
          <label class="field"><span>Licence</span><input value={license} onInput={(e) => setLicense(e.currentTarget.value)} /></label>
          <label class="field"><span>Author</span><input value={authorName} disabled /></label>
        </div>
        <fieldset class="list-input">
          <legend>Include</legend>
          <label class="check"><input type="radio" name="content" checked={withContent} onChange={() => setWithContent(true)} />
            <span>Pages with their content<small class="muted">A full copy: text, images and site values.</small></span></label>
          <label class="check"><input type="radio" name="content" checked={!withContent} onChange={() => setWithContent(false)} />
            <span>Structure only<small class="muted">The sections, with each component's starting text.</small></span></label>
        </fieldset>
        <fieldset class="list-input">
          <legend>Pages</legend>
          {pages.map((p) => (
            <label key={p.id} class="check">
              <input type="checkbox" checked={picked.includes(p.id)}
                     onChange={(e) => setChosen(e.currentTarget.checked ? [...picked, p.id] : picked.filter((x) => x !== p.id))} />
              <span>{p.title} <span class="muted">{p.slug}</span></span>
            </label>
          ))}
        </fieldset>
        <p class="hint">The zip gets a simple card picture; replace screenshot.webp with a real screenshot (1200 × 900) if you'll share it.</p>
      </div>
    </Modal>
  );
}
