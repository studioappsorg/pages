/** The page's own settings, in the Page settings pop-up (0.30): the basics, then the rest beside them. */

import { useEffect, useState } from 'preact/hooks';
import type { BlogSettings, PageDetail } from '../api';
import { Notice } from '../ui';
import { History, HoldBack } from './History';

export function PageSettings({ page, isOnlyPage, onSave, onDuplicate, onDelete, onDesign, error, collections, siteId, onRestored, onHold }: {
  page: PageDetail;
  siteId: string;
  /** A version was put back: the page needs loading again. */
  onRestored: () => void;
  onHold: (hold: boolean) => void;
  /** The site's collections, for making this a blog page. */
  collections: { id: string; name: string }[];
  isOnlyPage: boolean;
  /** Open the page in the visual editor (not for item pages). */
  onDesign?: () => void;
  onSave: (changes: Partial<Pick<PageDetail, 'title' | 'slug' | 'status' | 'seo' | 'blog'>>) => void;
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
      {error && <Notice tone="error">{error}</Notice>}
      <div class="page-settings__col">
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
      {!page.is_item_template && page.status === 'published' && (
        <HoldBack siteId={siteId} kind="pages" id={page.id} live={page.live} hold={page.hold} onChange={onHold} />
      )}
      </div>
      <div class="page-settings__col">
      {!page.is_item_template && collections.length > 0 && (
        <BlogFields blog={page.blog ?? {}} collections={collections} onSave={(blog) => onSave({ blog })} />
      )}
      {onDesign && (
        <div class="design-visually">
          <button type="button" class="btn btn--primary" onClick={onDesign}>Design this page visually</button>
          <small class="hint">Edit it directly on the page: move things, change text in place, and style it with the theme's colours and spacing. You can come back to sections later.</small>
        </div>
      )}
      <History siteId={siteId} kind="pages" id={page.id} reloadKey={page.updated_at} onRestored={onRestored} />
      <div class="actions">
        <button type="button" class="btn" onClick={onDuplicate}>Duplicate page</button>
        <button type="button" class="btn btn--danger" disabled={isHome || isOnlyPage} onClick={onDelete}
                title={isHome ? "The home page can't be deleted" : undefined}>Delete page</button>
      </div>
      </div>
    </div>
  );
}

/** A blog page: which posts its Posts sections show, and whether it makes category and tag pages. */
function BlogFields({ blog, collections, onSave }: {
  blog: BlogSettings; collections: { id: string; name: string }[]; onSave: (b: BlogSettings) => void;
}) {
  const [category, setCategory] = useState(blog.category ?? '');
  const [tag, setTag] = useState(blog.tag ?? '');
  useEffect(() => { setCategory(blog.category ?? ''); setTag(blog.tag ?? ''); }, [blog.category, blog.tag]);
  const on = Boolean(blog.collection);
  const save = (changes: BlogSettings) => onSave({ ...blog, ...changes });
  return (
    <fieldset class="list-input blog-fields">
      <legend>Blog</legend>
      <label class="field">
        <span>This page shows posts from</span>
        <select value={blog.collection ?? ''} onChange={(e) => {
          const collection = e.currentTarget.value;
          onSave(collection ? { collection, category, tag, archives: blog.archives ?? true } : {});
        }}>
          <option value="">Nothing (an ordinary page)</option>
          {collections.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <small class="hint">Posts sections on this page show these posts, unless they choose their own.</small>
      </label>
      {on && (
        <>
          <label class="field">
            <span>Only this category (optional)</span>
            <input value={category} onInput={(e) => setCategory(e.currentTarget.value)}
                   onBlur={() => category !== (blog.category ?? '') && save({ category })} />
          </label>
          <label class="field">
            <span>Only this tag (optional)</span>
            <input value={tag} onInput={(e) => setTag(e.currentTarget.value)}
                   onBlur={() => tag !== (blog.tag ?? '') && save({ tag })} />
          </label>
          <label class="check">
            <input type="checkbox" checked={Boolean(blog.archives)} disabled={Boolean(blog.category || blog.tag)}
                   onChange={(e) => save({ archives: e.currentTarget.checked })} />
            <span>A page for each category and tag
              <small class="muted">{blog.category || blog.tag
                ? 'Only for a page that shows every post.'
                : 'Like /blog/category/news/. Posts link their category and tags to them.'}</small></span>
          </label>
        </>
      )}
    </fieldset>
  );
}
