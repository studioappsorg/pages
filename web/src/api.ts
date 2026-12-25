/**
 * The Pages API, typed. Errors come back as problem JSON and are thrown as ApiError.
 * Requests that change something carry the session's CSRF token; a 401 anywhere tells the
 * session to show the sign-in screen again.
 */

import { BASE } from './studio';

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

let csrf = '';
export function setCsrf(token: string): void {
  csrf = token;
}

/** Fired when the server says the session has ended. */
export const signedOut = new EventTarget();

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (method !== 'GET') headers['X-CSRF-Token'] = csrf;
  const response = await fetch(`${BASE}/api/v1${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: 'same-origin',
  });
  if (!response.ok) {
    let message = `${response.status} ${response.statusText}`;
    try {
      const problem = (await response.json()) as { title?: string; detail?: string | { msg: string }[] };
      if (typeof problem.detail === 'string') message = problem.detail;
      else if (Array.isArray(problem.detail)) message = problem.detail.map((d) => d.msg).join('; ');
      else if (problem.title) message = problem.title;
    } catch {
      // not JSON: keep the status line
    }
    if (response.status === 401 && !path.startsWith('/auth/')) signedOut.dispatchEvent(new Event('signed-out'));
    throw new ApiError(response.status, message);
  }
  if (response.status === 204) return undefined as T;
  const type = response.headers.get('content-type') ?? '';
  return (type.includes('json') ? await response.json() : await response.text()) as T;
}

/** One call to the API, for screens that keep their own types. */
export const call = <T>(path: string, method = 'GET', body?: unknown) =>
  request<T>(method, path, method === 'GET' ? undefined : (body ?? {}));

export async function upload<T>(path: string, file: File): Promise<T> {
  const form = new FormData();
  form.append('file', file);
  const response = await fetch(`${BASE}/api/v1${path}`, {
    method: 'POST', body: form, headers: { 'X-CSRF-Token': csrf, Accept: 'application/json' }, credentials: 'same-origin',
  });
  const answer = (await response.json().catch(() => ({}))) as { detail?: string };
  if (!response.ok) throw new ApiError(response.status, answer.detail ?? `${response.status} ${response.statusText}`);
  return answer as T;
}

const get = <T>(path: string) => request<T>('GET', path);
const send = <T>(method: string, path: string, body?: unknown) => request<T>(method, path, body ?? {});
const enc = encodeURIComponent;

// --------------------------------------------------------------------------- types

export interface User {
  id: string;
  email: string;
  name: string;
  role: 'owner' | 'user';
}

export interface SessionInfo {
  user: User;
  csrf: string;
}

/** Your role on a site (0.20): owners have every site; others are given sites with a role. */
export type SiteRole = 'owner' | 'manager' | 'editor' | 'author';

export interface SiteSummary {
  id: string;
  name: string;
  created_at: string;
  updated_at: string;
  role: SiteRole;
}

export interface SiteDetail extends SiteSummary {
  theme: { colors?: Record<string, Record<string, string>> } & Record<string, unknown>;
  globals: Record<string, unknown>;
  preview_base: string;
  role: SiteRole;
}

export interface PageSummary {
  id: string;
  slug: string;
  title: string;
  status: 'draft' | 'published';
  is_item_template: boolean;
  section_count: number;
  updated_at: string;
  /** Designed in the visual editor rather than built from sections. */
  visual: boolean;
  /** Looks different from what's live (or isn't live yet). */
  changed?: boolean;
  /** Its changes are held back from publishing. */
  hold?: boolean;
  /** The collection (a blog, say) that needs this page, by name. */
  used_by?: string;
}

export type Values = Record<string, unknown>;

export interface Section {
  id: string;
  page_id: string;
  component: string;
  variant: string | null;
  values: Values;
}

export interface PageDetail {
  id: string;
  slug: string;
  title: string;
  status: 'draft' | 'published';
  seo: { description?: string; noindex?: boolean };
  /** A blog page shows a collection's posts ({} for an ordinary page). */
  blog: BlogSettings;
  hold: boolean;
  live: boolean;
  updated_at: string;
  sections: Section[];
  visual: boolean;
  is_item_template: boolean;
}

export interface BlogSettings { collection?: string; category?: string; tag?: string; archives?: boolean }

export interface VisualBlock { id: string; label: string; category: string; live: boolean; content: string }

export type FieldType =
  | 'text' | 'richtext' | 'markdown' | 'image' | 'gallery' | 'link' | 'select' | 'toggle'
  | 'number' | 'date' | 'color' | 'list' | 'collection' | 'studioRef' | 'file' | 'video' | 'tags' | 'icon' | 'api' | 'products';

export interface Field {
  key: string;
  type: FieldType;
  label?: string;
  default?: unknown;
  options?: string[];
  fields?: Field[];
  max?: number;
  multiline?: boolean;
  help?: string;
  /** studioRef: which Studio app it points into. */
  app?: StudioApp;
}

export type StudioApp = 'forms' | 'campaign' | 'shop';

/** A connected Shop, as this site has it. */
export interface ShopState {
  /** The menu shows the cart. */
  cart: boolean;
  products: number;
  at: string | null;
  /** The site's address, and whether Shop has been told about it there. */
  address: string;
  joined: boolean;
  /** The Shop page's id. */
  page: string;
  problem?: string;
}

export interface ShopProduct { id: string; name: string; price: string; category: string; picture: string }

export interface Integration {
  name: string;
  url: string;
  hasKey: boolean;
  connected: boolean;
  check: { ok: boolean; message: string; checkedAt: string } | null;
  /** Shop only, just after it's connected or checked. */
  shop?: ShopState;
}

export interface DomainInfo {
  domain: string;
  other: string;
  redirectOther: boolean;
  state: 'none' | 'local' | 'pending' | 'live' | 'failed';
  message: string;
  serverIps: string[];
}

export interface DnsCheck {
  ok: boolean;
  names: { name: string; addresses: string[]; ok: boolean; cloudflare: boolean; advice: string }[];
  serverIps: string[];
}

export interface StudioForm { id: string; slug: string; title: string }
export interface StudioList { id: string; name: string; doubleOptIn: boolean; signupOpen: boolean }

export interface Component {
  id: string;
  version: string;
  name: string;
  category: string;
  icon: string;
  fields: Field[];
  /** Layouts other than the default (what a section can store as its variant). */
  variants: string[];
  /** Every layout, the default first. */
  variations: Variation[];
  source: string;
  placement: 'header' | 'main' | 'footer';
  /** Studio apps this component embeds (site palette only). */
  needs?: string[];
  /** False until those apps are connected: the palette leaves it out. */
  available?: boolean;
}

export interface Variation {
  id: string;
  name: string;
  default: boolean;
  /** Fields of its own, after the type's. */
  fields: Field[];
  /** The type's fields it uses (null: all). */
  shows: string[] | null;
  ownLayout: boolean;
  /** It runs a script of its own. */
  script: boolean;
  /** Known libraries it uses. */
  requires: string[];
  /** Where it came from when not with its type ("pack:<id>"). */
  source: string;
}

export interface ApiConnection {
  name: string;
  baseUrl: string;
  auth: 'none' | 'header' | 'bearer' | 'query';
  authName: string;
  hasKey: boolean;
  paths: string[];
  methods: ('GET' | 'POST')[];
  cacheSeconds: number;
  perMinute: number;
}

export interface ApiOptions { fetchOrigins: string[]; refresh: 'off' | 'hourly' | 'daily' }

export interface PackSummary {
  id: string; name: string; version: string; author: string; license: string; description: string;
  /** Its scripts were approved (and kept). */
  scripts: boolean;
  installed: string;
  types: { id: string; name: string; variations: string[] }[];
  additions: { type: string; variations: string[] }[];
  /** Sections using it, by site name. */
  used?: Record<string, number>;
}

export interface PackReview {
  token: string;
  pack: PackSummary;
  scripts: { layout: string; name: string; requires: string[]; script: string }[];
  report: ImportReport;
  installed: PackSummary | null;
}

export interface Asset {
  path: string;
  name: string;
  mime: string;
  image: boolean;
  size: number;
}

export interface Theme {
  colors: { light: Record<string, string>; dark: Record<string, string> };
  /** "auto": the dark colours are made from the light ones. "custom": some are adjusted by hand. */
  darkMode?: 'auto' | 'custom';
  fonts: { heading: string; body: string };
  radius: string;
  buttons?: 'rounded' | 'pill' | 'square';
  maxWidth: string;
  spacing: 'compact' | 'comfortable' | 'airy';
  fontFiles?: FontFile[];
  logo?: { main?: string; dark?: string; mark?: string };
  modeSwitch?: boolean;
  /** Sections gently appear as they scroll into view. */
  reveal?: boolean;
  /** How every section draws headings, labels, cards, pictures, icons and feature sections. */
  style?: BrandStyle;
}

export interface BrandStyle {
  headings: 'semibold' | 'regular' | 'bold' | 'heavy';
  tracking: 'normal' | 'tight' | 'tighter';
  labels: 'accent' | 'muted' | 'second' | 'off';
  cards: 'outlined' | 'filled' | 'plain';
  images: 'brand' | 'square' | 'soft' | 'rounded';
  icons: 'circle' | 'tinted' | 'neutral' | 'plain';
  feature: 'light' | 'dark';
  /** How sections enter as they scroll into view. */
  motion: 'none' | 'fade' | 'rise' | 'slide';
}

/** One of the brand's font files: from the template, a Google font chosen here, or the brand's own upload. */
export interface FontFile {
  family: string;
  file: string;
  weight: string;
  style: string;
  /** Google fonts: which alphabet the file has ("latin", "latin-ext") and its characters. */
  subset?: string;
  range?: string;
  source?: 'google' | 'upload';
}

/** A Google font in the catalogue (the font picker). */
export interface CatalogueFont {
  id: string;
  family: string;
  kind: 'serif' | 'sans' | 'display' | 'hand' | 'mono';
  weights: number[];
  italic: boolean;
  /** A variable font's weight range ("100 900"), or "". */
  variable: string;
  licence: string;
}

/** The icon picker's sets: Lucide's shapes, the brand icons' [viewBox, shapes], search words, brand names. */
export interface IconSets {
  icons: Record<string, string>;
  brands: Record<string, [string, string]>;
  tags: Record<string, string>;
  labels: Record<string, string>;
}

export interface BrandPreset {
  id: string;
  name: string;
  colors: Record<string, string>;
  fonts: { heading: string; body: string };
  radius: string;
  buttons: 'rounded' | 'pill' | 'square';
  /** A line saying what it looks like (the Studio brands). */
  about?: string;
  style: BrandStyle;
}

export interface ContrastProblem {
  check: string;
  ratio: number;
  needs: number;
  color: string;
  suggestion: string;
}

export interface BrandAnswer {
  theme: Theme;
  fonts: string[];
  presets: BrandPreset[];
  /** Every colour in each mode, chosen and worked out. */
  colors: { light: Record<string, string>; dark: Record<string, string> };
  contrast: { light: ContrastProblem[]; dark: ContrastProblem[] };
  /** Said when saving: a chosen font that couldn't be downloaded, say. */
  warnings?: string[];
}

export interface TemplateSummary {
  id: string;
  version: string;
  name: string;
  author: string;
  description: string;
  tags: string[];
  source: 'starter' | 'upload';
  installed_at: string;
  active_on: string[];
}

export interface TemplateDetails {
  id: string;
  name: string;
  version: string;
  author: { name: string; url: string };
  license: string;
  description: string;
  tags: string[];
  derivedFrom: { id: string; version: string } | null;
  readme_html: string;
  pages: { id: string; title: string; slug: string; sections: number }[];
  components: { id: string; name: string; own: boolean }[];
  fonts: string[];
  active_on: string[];
}

export interface ImportReport {
  errors: string[];
  warnings: string[];
  removed: string[];
}

export interface ActivationPlan {
  template: string;
  keep: { component: string; name: string; sections: number; pages: string[] }[];
  choices: {
    component: string; name: string; sections: number; pages: string[]; installed: boolean;
    options: { id: string; name: string }[];
  }[];
}

export interface NavItem {
  label: string;
  page?: string;
  link?: string;
  style?: 'button';
  /** Links under this one: it opens as a drop-down (one level). */
  items?: NavItem[];
}

export interface Globals extends Record<string, unknown> {
  siteName: string;
  description: string;
  nav: NavItem[];
}

export interface CustomField {
  key: string;
  type: 'text' | 'markdown' | 'image' | 'link' | 'number' | 'toggle';
  label: string;
  multiline?: boolean;
}

export interface MediaItem {
  id: string;
  path: string;
  mime: string;
  width: number;
  height: number;
  alt: string;
  name: string;
  size: number;
  variants: { width: number; path: string }[];
  created_at: string;
  pages: number | null;
  kind: 'image' | 'video' | 'file';
  /** The folder it's in; null at the top. */
  folder: string | null;
}

export interface MediaFolder {
  id: string;
  name: string;
  /** The folder it's inside; null at the top. */
  parent: string | null;
}

export interface CollectionInfo {
  id: string;
  name: string;
  path: string;
  sort: '-date' | 'date' | 'title' | '-title';
  feed: boolean;
  fields: Field[];
  itemPage: string;
  indexPage: string;
  preset: string;
  items?: number;
  published?: number;
}

export interface Item {
  id: string;
  collection_id: string;
  slug: string;
  values: Values;
  status: 'draft' | 'published';
  published_at: string | null;
  downloads: number;
  created_at: string;
  updated_at: string;
  /** Its changes are held back from publishing. */
  hold: boolean;
  /** It has been published (a version of it is live). */
  live: boolean;
  /** Who wrote it (0.20; null for posts from before). Authors change their own only. */
  createdBy: string | null;
}

export interface Preset {
  id: string;
  name: string;
  component: string;
  values: Values;
  variant: string | null;
}

export interface Analytics {
  provider: 'none' | 'goatcounter' | 'plausible' | 'umami';
  endpoint?: string;
  domain?: string;
  script?: string;
  website?: string;
}

export interface Publishing {
  url: string;
  shareImage: string;
  analytics: Analytics;
  /** Detailed visits (0.26): asks visitors about a cookie; records only for those who accept. */
  visitors: { detailed: boolean; privacy: string };
}

export interface Message {
  id: string; section: string; page: string; at: string; read: boolean;
  /** "", "sent", or why it couldn't be emailed. */
  emailed: string;
  fields: { name?: string; email: string; phone?: string; subject?: string; message: string };
}
export interface MailSettings {
  host: string; port: number; security: 'starttls' | 'ssl' | 'none'; username: string; hasPassword: boolean;
  from: string; to: string; configured: boolean; password?: string;
  /** Behind StudioHub: the hub sends the email, so only `to` is needed. */
  throughHub?: boolean;
  /** The install has a mail server (Owner → Email), so a site needs only `to`. */
  shared?: boolean;
}

export interface Redirect { from: string; to: string; kind: 'auto' | 'manual'; at: string; shadowed: boolean }

/** Someone who can sign in (0.20). Owners see everything here; a site's managers see names and emails. */
export interface Person {
  id: string; email: string; name: string; role: 'owner' | 'user';
  active?: boolean; fromHub?: boolean; invited?: boolean; twoStep?: boolean; sites?: { site: string; name: string; role: SiteRole }[];
}
export interface Member { id: string; name: string; email: string; role: SiteRole }

export type HookEvent = 'published' | 'message' | 'saved';
export interface Hook {
  id: string; name: string; event: HookEvent; url: string; active: boolean; hasSecret: boolean;
  last: { status: number; at: string; error: string | null } | null;
  preset: string | null; presetName?: string | null;
  /** Shown once, when the hook is made without one of its own. */
  secret?: string;
}
export interface HookPreset { id: string; name: string; event: HookEvent; url: string; description: string; help: string; pack: string }
export interface HookIn { id?: string; name: string; event: HookEvent; url: string; secret?: string; active: boolean; preset?: string | null }

export interface Change { kind: 'page' | 'item'; id: string; title: string; where: string; new: boolean; hold: boolean; removed: boolean }
export interface Version { id: string; reason: 'published' | 'edited' | 'restored' | 'before-restore'; at: string; by: string; live: boolean; current: boolean }
export type HistoryKind = 'pages' | 'items';

export interface PublishResult {
  /** Changed pages and items that stayed as they're live. */
  heldBack?: number;
  id: string;
  started_at: string;
  finished_at: string;
  by: string;
  pages: number;
  items: number;
  written: number;
  unchanged: number;
  removed: number;
  warnings: string[];
}

export interface Health {
  status: string;
  version: string;
}

// --------------------------------------------------------------------------- section builder

export interface BuilderOpened {
  type: { id: string | null; name: string; own: boolean; fields: Field[]; category: string; cssClass: string };
  /** id: the layout being changed (one of yours), or null for a new one; from: the layout it started from. */
  layout: { id: string | null; from: string | null; name: string; own: boolean; fields: Field[] };
  rootClass: string;
  html: string;
  css: string;
  keptCss: string;
  /** Sample content, as the canvas shows it. */
  values: Values;
}

export interface BuilderNewType { name: string; category?: string; fields: Field[] }

export interface BuilderDraft {
  type?: string | null;
  newType?: BuilderNewType | null;
  layoutId?: string | null;
  name: string;
  html: string;
  css: string;
  keptCss: string;
  fields: Field[];
}

export interface BuilderPreview { light: string; dark: string; problems: string[]; template: string }

/** A request that answers problem JSON with a list of problems (the builder's saves). */
async function withProblems<T>(path: string, body: unknown): Promise<{ ok: T } | { problems: string[] }> {
  const response = await fetch(`${BASE}/api/v1${path}`, {
    method: 'POST', body: JSON.stringify(body), credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-CSRF-Token': csrf },
  });
  const data = (await response.json().catch(() => ({}))) as { problems?: string[]; detail?: string } & T;
  if (response.ok) return { ok: data };
  return { problems: data.problems ?? [typeof data.detail === 'string' ? data.detail : `${response.status} ${response.statusText}`] };
}

// --------------------------------------------------------------------------- calls

export const api = {
  health: () => get<Health>('/health'),

  authStatus: () => get<{ needs_setup: boolean }>('/auth/status'),
  me: () => get<SessionInfo>('/auth/me'),
  setup: (email: string, name: string, password: string) =>
    send<SessionInfo>('POST', '/auth/setup', { email, name, password }),
  logout: () => send<void>('POST', '/auth/logout'),

  sites: () => get<SiteSummary[]>('/sites'),
  site: (site: string) => get<SiteDetail>(`/sites/${enc(site)}`),
  assets: (site: string) => get<Asset[]>(`/sites/${enc(site)}/assets`),
  components: () => get<Component[]>('/components'),
  siteComponents: (site: string) => get<Component[]>(`/sites/${enc(site)}/components`),

  templates: () => get<TemplateSummary[]>('/templates'),
  template: (id: string) => get<TemplateDetails>(`/templates/${enc(id)}`),
  templateScreenshot: (id: string, version: string) => `${BASE}/api/v1/templates/${enc(id)}/screenshot?v=${enc(version)}`,
  templatePreviewUrl: (site: string, id: string, page?: string) =>
    `${BASE}/api/v1/sites/${enc(site)}/preview/template/${enc(id)}${page ? `?page=${enc(page)}` : ''}`,
  uploadTemplate: async (file: File): Promise<{ template?: { id: string; name: string; version: string }; report: ImportReport; error?: string }> => {
    const form = new FormData();
    form.append('file', file);
    const response = await fetch(`${BASE}/api/v1/templates/upload`, {
      method: 'POST', body: form, headers: { 'X-CSRF-Token': csrf, Accept: 'application/json' }, credentials: 'same-origin',
    });
    const body = (await response.json().catch(() => ({}))) as { template?: { id: string; name: string; version: string };
      report?: ImportReport; detail?: string };
    const report = body.report ?? { errors: [], warnings: [], removed: [] };
    if (!response.ok) return { report, error: body.detail ?? `${response.status} ${response.statusText}` };
    return { template: body.template, report };
  },
  connections: (site: string) => get<{ connections: ApiConnection[] } & ApiOptions>(`/sites/${enc(site)}/connections`),
  addConnection: (site: string, value: Partial<ApiConnection> & { key?: string }) =>
    send<ApiConnection>('POST', `/sites/${enc(site)}/connections`, { value }),
  saveConnection: (site: string, name: string, value: Partial<ApiConnection> & { key?: string; clearKey?: boolean }) =>
    send<ApiConnection>('PUT', `/sites/${enc(site)}/connections/${enc(name)}`, { value }),
  deleteConnection: (site: string, name: string) => send<void>('DELETE', `/sites/${enc(site)}/connections/${enc(name)}`),
  tryConnection: (site: string, name: string, path: string, query: string) =>
    send<{ ok: boolean; status: number; error?: string; type?: string; body?: string; truncated?: boolean }>(
      'POST', `/sites/${enc(site)}/connections/${enc(name)}/try`, { path, query }),
  saveApiOptions: (site: string, value: ApiOptions) => send<ApiOptions>('PUT', `/sites/${enc(site)}/connections-options`, { value }),
  packs: () => get<PackSummary[]>('/packs'),
  uploadPack: async (file: File): Promise<{ review?: PackReview; report: ImportReport; error?: string }> => {
    const form = new FormData();
    form.append('file', file);
    const response = await fetch(`${BASE}/api/v1/packs/upload`, {
      method: 'POST', body: form, headers: { 'X-CSRF-Token': csrf, Accept: 'application/json' }, credentials: 'same-origin',
    });
    const body = (await response.json().catch(() => ({}))) as Partial<PackReview> & { detail?: string };
    const report = body.report ?? { errors: [], warnings: [], removed: [] };
    if (!response.ok) return { report, error: body.detail ?? `${response.status} ${response.statusText}` };
    return { review: body as PackReview, report };
  },
  installPack: (token: string, approveScripts: boolean) =>
    send<PackSummary>('POST', `/packs/pending/${enc(token)}/install`, { approve_scripts: approveScripts }),
  discardPack: (token: string) => send<void>('DELETE', `/packs/pending/${enc(token)}`),
  removePack: (id: string) => send<void>('DELETE', `/packs/${enc(id)}`),
  sitePacks: (site: string) => get<{ id: string; name: string; on: boolean }[]>(`/sites/${enc(site)}/packs`),
  setSitePack: (site: string, id: string, on: boolean) => send<{ id: string; on: boolean }>('PUT', `/sites/${enc(site)}/packs/${enc(id)}`, { on }),
  exportUrl: (site: string, type: string, variation?: string) =>
    `${BASE}/api/v1/sites/${enc(site)}/library/export?type=${enc(type)}${variation ? `&variation=${enc(variation)}` : ''}`,
  deleteTemplate: (id: string) => send<void>('DELETE', `/templates/${enc(id)}`),
  activationPlan: (site: string, template: string) =>
    send<ActivationPlan>('POST', `/sites/${enc(site)}/activate/plan`, { template }),
  activate: (site: string, template: string, mapping: Record<string, string>) =>
    send<{ template: string }>('POST', `/sites/${enc(site)}/activate`, { template, mapping }),
  createSite: (template: string, name?: string) => send<SiteSummary>('POST', '/sites', { template, name }),
  importPages: (site: string, template: string, pages: string[]) =>
    send<{ pages: string[] }>('POST', `/sites/${enc(site)}/pages/import`, { template, pages }),
  exportSite: async (site: string, options: { name: string; id: string; version: string; description: string;
                                               license: string; pages: string[] | null; with_content: boolean }) => {
    const response = await fetch(`${BASE}/api/v1/sites/${enc(site)}/export`, {
      method: 'POST', body: JSON.stringify(options), credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf },
    });
    if (!response.ok) {
      const problem = (await response.json().catch(() => ({}))) as { detail?: string };
      throw new ApiError(response.status, problem.detail ?? response.statusText);
    }
    const name = /filename="([^"]+)"/.exec(response.headers.get('content-disposition') ?? '')?.[1] ?? 'template.zip';
    return { blob: await response.blob(), name };
  },

  pages: (site: string) => get<PageSummary[]>(`/sites/${enc(site)}/pages`),
  page: (site: string, page: string) => get<PageDetail>(`/sites/${enc(site)}/pages/${enc(page)}`),
  createPage: (site: string, title: string) => send<PageDetail>('POST', `/sites/${enc(site)}/pages`, { title }),
  updatePage: (site: string, page: string, changes: Partial<Pick<PageDetail, 'title' | 'slug' | 'status' | 'seo' | 'blog'>>) =>
    send<PageDetail>('PATCH', `/sites/${enc(site)}/pages/${enc(page)}`, changes),
  deletePage: (site: string, page: string) => send<void>('DELETE', `/sites/${enc(site)}/pages/${enc(page)}`),
  deletePages: (site: string, ids: string[]) => send<void>('POST', `/sites/${enc(site)}/pages/delete`, { ids }),
  duplicatePage: (site: string, page: string) =>
    send<PageDetail>('POST', `/sites/${enc(site)}/pages/${enc(page)}/duplicate`),
  orderPages: (site: string, ids: string[]) => send<void>('PUT', `/sites/${enc(site)}/pages/order`, { ids }),

  addSection: (site: string, page: string, component: string, position?: number, values?: Values, variant?: string | null) =>
    send<Section>('POST', `/sites/${enc(site)}/pages/${enc(page)}/sections`, {
      component, position, values: values ?? {}, variant: variant ?? null,
    }),
  updateSection: (site: string, id: string, changes: { values?: Values; variant?: string; clear_variant?: boolean }) =>
    send<Section>('PATCH', `/sites/${enc(site)}/sections/${enc(id)}`, changes),
  deleteSection: (site: string, id: string) => send<void>('DELETE', `/sites/${enc(site)}/sections/${enc(id)}`),
  copySection: (site: string, id: string, pageId?: string) =>
    send<Section>('POST', `/sites/${enc(site)}/sections/${enc(id)}/copy`, { page_id: pageId ?? null }),
  orderSections: (site: string, page: string, ids: string[]) =>
    send<void>('PUT', `/sites/${enc(site)}/pages/${enc(page)}/sections/order`, { ids }),

  previewHtml: (site: string, page: string, sections: Pick<Section, 'id' | 'component' | 'variant' | 'values'>[] | null,
                theme?: Theme) =>
    send<string>('POST', `/sites/${enc(site)}/preview`, { page, sections, theme }),

  theme: (site: string) => get<BrandAnswer>(`/sites/${enc(site)}/theme`),
  saveTheme: (site: string, theme: Theme) => send<BrandAnswer>('PUT', `/sites/${enc(site)}/theme`, { value: theme }),
  icons: () => get<IconSets>('/icons'),
  fontCatalogue: () => get<{ fonts: CatalogueFont[] }>('/fonts'),
  fontSampleUrl: (id: string) => `${BASE}/api/v1/fonts/${enc(id)}/sample.woff2`,
  addGoogleFont: (site: string, family: string) => send<{ files: FontFile[] }>('POST', `/sites/${enc(site)}/fonts`, { family }),
  uploadFont: async (site: string, file: File): Promise<FontFile> => {
    const form = new FormData();
    form.append('file', file);
    const response = await fetch(`${BASE}/api/v1/sites/${enc(site)}/fonts/upload`, {
      method: 'POST', body: form, headers: { 'X-CSRF-Token': csrf, Accept: 'application/json' }, credentials: 'same-origin',
    });
    if (!response.ok) {
      let message = `${response.status} ${response.statusText}`;
      try {
        const problem = (await response.json()) as { detail?: string };
        if (typeof problem.detail === 'string') message = problem.detail;
      } catch {
        // keep the status line
      }
      throw new ApiError(response.status, message);
    }
    return ((await response.json()) as { file: FontFile }).file;
  },
  builderOpen: (site: string, body: { type?: string | null; layout?: string | null; newType?: BuilderNewType | null }) =>
    withProblems<BuilderOpened>(`/sites/${enc(site)}/builder/open`, body),
  builderPreview: (site: string, draft: BuilderDraft) => send<BuilderPreview>('POST', `/sites/${enc(site)}/builder/preview`, draft),
  builderSave: (site: string, draft: BuilderDraft) =>
    withProblems<{ type: string; layout: string }>(`/sites/${enc(site)}/builder/save`, draft),
  builderFields: (site: string, type: string, fields: Field[]) =>
    send<{ saved: boolean }>('PUT', `/sites/${enc(site)}/builder/fields`, { type, fields }),
  builderRemove: (site: string, type: string, layout: string) =>
    send<void>('DELETE', `/sites/${enc(site)}/builder/layout?type=${enc(type)}&layout=${enc(layout)}`),
  builderElement: (site: string, body: { name: string; value?: string | null; literal?: string | null; values: Values }) =>
    send<{ html: string }>('POST', `/sites/${enc(site)}/builder/element`, body),
  layouts: (site: string, body: { component: string; page: string; values?: Values | null }) =>
    send<{ component: string; variations: (Variation & { html: string })[] }>('POST', `/sites/${enc(site)}/layouts`, body),
  checkTheme: (site: string, theme: Theme) => send<BrandAnswer>('POST', `/sites/${enc(site)}/theme/check`, { value: theme }),
  globals: (site: string) => get<{ globals: Globals; schema: CustomField[] }>(`/sites/${enc(site)}/globals`),
  saveGlobals: (site: string, globals: Globals) =>
    send<{ globals: Globals; schema: CustomField[] }>('PUT', `/sites/${enc(site)}/globals`, { value: globals }),
  saveSchema: (site: string, schema: CustomField[]) =>
    send<{ globals: Globals; schema: CustomField[] }>('PUT', `/sites/${enc(site)}/globals/schema`, { value: schema }),

  media: (site: string) => get<MediaItem[]>(`/sites/${enc(site)}/media`),
  upload: async (site: string, file: File, alt = '', folder: string | null = null): Promise<MediaItem> => {
    const form = new FormData();
    form.append('file', file);
    form.append('alt', alt);
    if (folder) form.append('folder', folder);
    const response = await fetch(`${BASE}/api/v1/sites/${enc(site)}/media`, {
      method: 'POST', body: form, headers: { 'X-CSRF-Token': csrf, Accept: 'application/json' }, credentials: 'same-origin',
    });
    if (!response.ok) {
      let message = `${response.status} ${response.statusText}`;
      try {
        const problem = (await response.json()) as { detail?: string };
        if (typeof problem.detail === 'string') message = problem.detail;
      } catch {
        // keep the status line
      }
      throw new ApiError(response.status, message);
    }
    return (await response.json()) as MediaItem;
  },
  updateMedia: (site: string, id: string, changes: { alt?: string; name?: string; folder?: string }) =>
    send<MediaItem>('PATCH', `/sites/${enc(site)}/media/${enc(id)}`, changes),
  darkImages: (site: string) => get<Record<string, string>>(`/sites/${enc(site)}/dark-images`),
  setDarkImage: (site: string, image: string, dark: string) =>
    send<Record<string, string>>('PUT', `/sites/${enc(site)}/dark-images`, { image, dark }),
  mediaFolders: (site: string) => get<MediaFolder[]>(`/sites/${enc(site)}/media-folders`),
  createMediaFolder: (site: string, name: string, parent: string | null) =>
    send<MediaFolder>('POST', `/sites/${enc(site)}/media-folders`, { name, parent }),
  updateMediaFolder: (site: string, id: string, changes: { name?: string; parent?: string }) =>
    send<MediaFolder>('PATCH', `/sites/${enc(site)}/media-folders/${enc(id)}`, changes),
  deleteMediaFolder: (site: string, id: string) => send<void>('DELETE', `/sites/${enc(site)}/media-folders/${enc(id)}`),
  mediaUsage: (site: string, id: string) =>
    get<{ id: string; title: string; slug: string }[]>(`/sites/${enc(site)}/media/${enc(id)}/usage`),
  deleteMedia: (site: string, id: string) => send<void>('DELETE', `/sites/${enc(site)}/media/${enc(id)}`),

  presets: (site: string) => get<Preset[]>(`/sites/${enc(site)}/presets`),
  savePreset: (site: string, preset: Omit<Preset, 'id'>) => send<Preset>('POST', `/sites/${enc(site)}/presets`, preset),
  deletePreset: (site: string, id: string) => send<void>('DELETE', `/sites/${enc(site)}/presets/${enc(id)}`),
  collections: (site: string) => get<CollectionInfo[]>(`/sites/${enc(site)}/collections`),
  createCollection: (site: string, preset: string, name?: string, path?: string) =>
    send<CollectionInfo>('POST', `/sites/${enc(site)}/collections`, { preset, name, path }),
  updateCollection: (site: string, id: string, changes: Partial<Pick<CollectionInfo, 'name' | 'path' | 'sort' | 'feed' | 'fields'>>) =>
    send<CollectionInfo>('PATCH', `/sites/${enc(site)}/collections/${enc(id)}`, changes),
  deleteCollection: (site: string, id: string) => send<void>('DELETE', `/sites/${enc(site)}/collections/${enc(id)}`),
  items: (site: string, collection: string) => get<Item[]>(`/sites/${enc(site)}/collections/${enc(collection)}/items`),
  createItem: (site: string, collection: string, values: Values) =>
    send<Item>('POST', `/sites/${enc(site)}/collections/${enc(collection)}/items`, { values }),
  updateItem: (site: string, id: string, changes: { values?: Values; slug?: string; status?: string; published_at?: string; clear_date?: boolean }) =>
    send<Item>('PATCH', `/sites/${enc(site)}/items/${enc(id)}`, changes),
  deleteItem: (site: string, id: string) => send<void>('DELETE', `/sites/${enc(site)}/items/${enc(id)}`),
  previewItem: (site: string, body: { collection: string; values: Values; slug: string; published_at: string | null; item_id: string }) =>
    send<string>('POST', `/sites/${enc(site)}/preview/item`, body),

  publishing: (site: string) => get<Publishing>(`/sites/${enc(site)}/publishing`),
  savePublishing: (site: string, value: Publishing) => send<Publishing>('PUT', `/sites/${enc(site)}/publishing`, { value }),
  publish: (site: string, choice?: { pages: string[]; items: string[] }) =>
    send<PublishResult>('POST', `/sites/${enc(site)}/publish`, choice),
  changes: (site: string) => get<Change[]>(`/sites/${enc(site)}/changes`),
  messages: (site: string) => get<{ messages: Message[]; unread: number; mail: boolean }>(`/sites/${enc(site)}/messages`),
  visits: (site: string) => get<VisitSummary>(`/sites/${enc(site)}/visits`),
  recentVisits: (site: string, before?: number) =>
    get<{ visits: DetailedVisit[]; more: boolean }>(`/sites/${enc(site)}/visits/recent${before ? `?before=${before}` : ''}`),
  forgetVisitor: (site: string, visitor: string) => send<void>('DELETE', `/sites/${enc(site)}/visitors/${enc(visitor)}`),
  /** Whether to show the advanced tools here (0.40, advanced.ts), and choosing to. */
  tools: (site: string) => get<{ advanced: boolean }>(`/sites/${enc(site)}/tools`),
  setTools: (advanced: boolean) => send<{ advanced: boolean }>('PUT', '/me/tools', { advanced }),
  unreadMessages: (site: string) => get<{ unread: number }>(`/sites/${enc(site)}/messages/unread`),
  markMessage: (site: string, id: string, read: boolean) =>
    send<{ read: boolean; unread: number }>('PATCH', `/sites/${enc(site)}/messages/${enc(id)}`, { read }),
  deleteMessage: (site: string, id: string) => send<void>('DELETE', `/sites/${enc(site)}/messages/${enc(id)}`),
  mail: (site: string) => get<MailSettings>(`/sites/${enc(site)}/mail`),
  saveMail: (site: string, value: Partial<MailSettings>) => send<MailSettings>('PUT', `/sites/${enc(site)}/mail`, { value }),
  testMail: (site: string) => send<{ sent: boolean; to?: string; error?: string }>('POST', `/sites/${enc(site)}/mail/test`),
  redirects: (site: string) => get<Redirect[]>(`/sites/${enc(site)}/redirects`),
  addRedirect: (site: string, from: string, to: string) =>
    send<{ from: string; to: string; shadowed: boolean }>('POST', `/sites/${enc(site)}/redirects`, { from, to }),
  removeRedirect: (site: string, from: string) => send<void>('DELETE', `/sites/${enc(site)}/redirects?from=${enc(from)}`),

  people: () => get<Person[]>('/people'),
  changePerson: (id: string, body: { name?: string; role?: 'owner' | 'user'; password?: string }) =>
    send<Person>('PATCH', `/people/${enc(id)}`, body),
  removePerson: (id: string) => send<void>('DELETE', `/people/${enc(id)}`),
  members: (site: string) => get<{ members: Member[]; you: SiteRole }>(`/sites/${enc(site)}/members`),
  giveSite: (site: string, user: string, role: Exclude<SiteRole, 'owner'>) =>
    send<{ members: Member[] }>('PUT', `/sites/${enc(site)}/members/${enc(user)}`, { role }),
  takeSiteAway: (site: string, user: string) => send<{ members: Member[] }>('DELETE', `/sites/${enc(site)}/members/${enc(user)}`),

  hooks: (site: string) => get<{ hooks: Hook[]; presets: HookPreset[]; events: HookEvent[] }>(`/sites/${enc(site)}/hooks`),
  saveHooks: (site: string, hooks: HookIn[]) => send<{ hooks: Hook[] }>('PUT', `/sites/${enc(site)}/hooks`, { hooks }),
  tryHook: (site: string, id: string) => send<{ ok: boolean; status: number; message: string }>('POST', `/sites/${enc(site)}/hooks/try`, { id }),
  hold: (site: string, kind: HistoryKind, id: string, hold: boolean) =>
    send<{ hold: boolean }>('PUT', `/sites/${enc(site)}/${kind}/${enc(id)}/hold`, { hold }),
  versions: (site: string, kind: HistoryKind, id: string) => get<Version[]>(`/sites/${enc(site)}/${kind}/${enc(id)}/versions`),
  restoreVersion: (site: string, kind: HistoryKind, id: string, version: string) =>
    send<{ restored: string }>('POST', `/sites/${enc(site)}/${kind}/${enc(id)}/versions/${enc(version)}/restore`),
  versionUrl: (site: string, kind: HistoryKind, id: string, version: string) =>
    `${BASE}/api/v1/sites/${enc(site)}/${kind}/${enc(id)}/versions/${enc(version)}/preview`,
  domain: (site: string) => get<DomainInfo>(`/sites/${enc(site)}/domain`),
  saveDomain: (site: string, domain: string, redirectOther: boolean) =>
    send<DomainInfo>('PUT', `/sites/${enc(site)}/domain`, { domain, redirectOther }),
  removeDomain: (site: string) => send<DomainInfo>('DELETE', `/sites/${enc(site)}/domain`),
  checkDomain: (site: string) => send<DnsCheck>('POST', `/sites/${enc(site)}/domain/check`),
  design: (site: string, page: string) =>
    get<{ visual: boolean; project: Record<string, unknown> | null; html: string }>(`/sites/${enc(site)}/pages/${enc(page)}/design`),
  saveDesign: (site: string, page: string, design: { project: Record<string, unknown>; html: string; css: string }) =>
    send<{ saved: boolean }>('PUT', `/sites/${enc(site)}/pages/${enc(page)}/design`, design),
  removeDesign: (site: string, page: string) => send<void>('DELETE', `/sites/${enc(site)}/pages/${enc(page)}/design`),
  blocks: (site: string) => get<VisualBlock[]>(`/sites/${enc(site)}/blocks`),
  drawLive: (site: string, body: { component: string; values: Values; variant: string | null; page: string }) =>
    send<{ html: string }>('POST', `/sites/${enc(site)}/live`, body),
  integrations: (site: string) => get<Record<StudioApp, Integration>>(`/sites/${enc(site)}/integrations`),
  saveIntegration: (site: string, app: StudioApp, value: { url: string; key?: string | null }) =>
    send<Integration>('PUT', `/sites/${enc(site)}/integrations/${app}`, value),
  checkIntegration: (site: string, app: StudioApp) => send<Integration>('POST', `/sites/${enc(site)}/integrations/${app}/check`),
  shop: (site: string) => get<ShopState & { list: ShopProduct[]; categories: string[] }>(`/sites/${enc(site)}/shop`),
  saveShop: (site: string, cart: boolean) => send<ShopState>('PUT', `/sites/${enc(site)}/shop`, { cart }),
  studioForms: (site: string) => get<StudioForm[]>(`/sites/${enc(site)}/integrations/forms/forms`),
  studioLists: (site: string) => get<StudioList[]>(`/sites/${enc(site)}/integrations/campaign/lists`),
  publishHistory: (site: string) => get<PublishResult[]>(`/sites/${enc(site)}/publish/history`),
  publishedUrl: (site: string) => `${BASE}/published/${enc(site)}/`,

  mediaUrl: (site: string, path: string) => `${BASE}/site/${enc(site)}/${path}`,
  siteUrl: (site: string, slug: string) => `${BASE}/site/${enc(site)}${slug === '/' ? '/' : slug}`,
};

export interface VisitSummary {
  days: { day: string; views: number; visitors: number }[];
  week: { views: number; visitors: number };
  month: { views: number; visitors: number };
  top: { path: string; views: number }[];
  detailed: DetailedSummary;
}

export interface Ranked { name: string; visits: number }

export interface DetailedSummary {
  on: boolean;
  visits: number;
  visitors: number;
  averageSeconds: number;
  pagesPerVisit: number;
  countries: Ranked[];
  cities: Ranked[];
  referrers: Ranked[];
  devices: Ranked[];
  browsers: Ranked[];
}

export interface DetailedVisit {
  id: number;
  visitor: string;
  startedAt: string;
  seconds: number;
  pages: number;
  /** Kept 30 days, then null. */
  ip: string | null;
  countryCode: string; country: string; region: string; city: string;
  browser: string; os: string; device: string;
  referrer: string;
  landing: string;
  returning: boolean;
  journey: { path: string; title: string; at: string; seconds: number }[];
}
