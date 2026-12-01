/** The side panel when no section is selected: the page's own settings. */

import { useEffect, useState } from 'preact/hooks';
import type { PageDetail } from '../api';
import { Notice } from '../ui';

export function PageSettings({ page, isOnlyPage, onSave, onDuplicate, onDelete, onDesign, error }: {
  page: PageDetail;
  isOnlyPage: boolean;
  /** Open the page in the visual editor (not for item pages). */
  onDesign?: () => void;
  onSave: (changes: Partial<Pick<PageDetail, 'title' | 'slug' | 'status' | 'seo'>>) => void;
  onDuplicate: () => void;
  onDelete: () => void;
  error: string | null;
}) {
  const [title, setTitle] = useState(page.title);
  const [slug, setSlug] = useState(page.slug);
  const [description, setDescription] = useState(page.seo.description ?? '');
  useEffect(() => {
    setTitle(page.title);
    setSlug(page.slug);
    setDescription(page.seo.description ?? '');
  }, [page.id, page.title, page.slug, page.seo.description]);

  const isHome = page.slug === '/';
  return (
    <div class="fields">
      <p class="muted small">Select a section in the list or the preview to edit it. These are the page's own settings.</p>
      {error && <Notice tone="error">{error}</Notice>}
      <label class="field">
        <span>Page title</span>
        <input value={title} onInput={(e) => setTitle(e.currentTarget.value)}
               onBlur={() => title.trim() && title !== page.title && onSave({ title })} />
      </label>
      <label class="field">
        <span>Address</span>
        <input value={slug} onInput={(e) => setSlug(e.currentTarget.value)} spellcheck={false}
               onBlur={() => slug !== page.slug && onSave({ slug })} />
        <small class="hint">{isHome ? 'This is the home page.' : 'Lowercase letters, digits and hyphens, like /about-us.'}</small>
      </label>
      <label class="field">
        <span>Description for search engines</span>
        <textarea rows={3} maxLength={300} value={description} onInput={(e) => setDescription(e.currentTarget.value)}
                  onBlur={() => description !== (page.seo.description ?? '') && onSave({ seo: { ...page.seo, description } })} />
      </label>
      <label class="check">
        <input type="checkbox" checked={page.status === 'published'}
               onChange={(e) => onSave({ status: e.currentTarget.checked ? 'published' : 'draft' })} />
        <span>Include when the site is published<small class="muted">Unticked pages stay drafts.</small></span>
      </label>
      {onDesign && (
        <div class="design-visually">
          <button type="button" class="btn btn--primary" onClick={onDesign}>Design this page visually</button>
          <small class="hint">Edit it directly on the page: move things, change text in place, and style it with the theme's colours and spacing. You can come back to sections later.</small>
        </div>
      )}
      <div class="actions">
        <button type="button" class="btn" onClick={onDuplicate}>Duplicate page</button>
        <button type="button" class="btn btn--danger" disabled={isHome || isOnlyPage} onClick={onDelete}
                title={isHome ? "The home page can't be deleted" : undefined}>Delete page</button>
      </div>
    </div>
  );
}
