/** The PublishStudio API, typed. Errors come back as problem JSON and are thrown as ApiError. */

import { BASE } from './studio';

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string): Promise<T> {
  const response = await fetch(`${BASE}/api/v1${path}`, { headers: { Accept: 'application/json' } });
  if (!response.ok) {
    let message = `${response.status} ${response.statusText}`;
    try {
      const problem = (await response.json()) as { title?: string; detail?: string };
      message = problem.detail || problem.title || message;
    } catch {
      // not JSON: keep the status line
    }
    throw new ApiError(response.status, message);
  }
  return (await response.json()) as T;
}

export interface SiteSummary {
  id: string;
  name: string;
  created_at: string;
  updated_at: string;
}

export interface PageSummary {
  id: string;
  slug: string;
  title: string;
  status: 'draft' | 'published';
  is_item_template: boolean;
  section_count: number;
  updated_at: string;
}

export interface Health {
  status: string;
  version: string;
}

export const api = {
  health: () => request<Health>('/health'),
  sites: () => request<SiteSummary[]>('/sites'),
  pages: (site: string) => request<PageSummary[]>(`/sites/${encodeURIComponent(site)}/pages`),
  previewUrl: (site: string, page: string) =>
    `${BASE}/api/v1/sites/${encodeURIComponent(site)}/preview/${encodeURIComponent(page)}`,
  siteUrl: (site: string, slug: string) => `${BASE}/site/${encodeURIComponent(site)}${slug === '/' ? '/' : slug}`,
};
