/** Small building blocks shared by every screen (the same ones Campaign uses). */

import type { ComponentChildren } from 'preact';
import { useCallback, useEffect, useRef, useState } from 'preact/hooks';
import { ApiError } from './api';

export function describe(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return 'Something went wrong.';
}

export function Notice({ tone = 'info', children }: { tone?: 'info' | 'error' | 'success'; children: ComponentChildren }) {
  return (
    <div class={`notice notice--${tone}`} role={tone === 'error' ? 'alert' : 'status'}>
      {children}
    </div>
  );
}

interface FieldProps {
  label: string;
  value: string;
  onValue: (value: string) => void;
  hint?: string;
  id?: string;
  type?: 'text' | 'email' | 'password' | 'url' | 'number';
  required?: boolean;
  autoComplete?: string;
  placeholder?: string;
}

export function Field({ label, hint, value, onValue, id, type = 'text', ...input }: FieldProps) {
  const fieldId = id ?? `field-${label.toLowerCase().replace(/\W+/g, '-')}`;
  return (
    <label class="field" for={fieldId}>
      <span>{label}</span>
      <input id={fieldId} type={type as 'text'} value={value} onInput={(e) => onValue(e.currentTarget.value)} {...input} />
      {hint && <small class="muted">{hint}</small>}
    </label>
  );
}

interface ButtonProps {
  children: ComponentChildren;
  variant?: 'primary' | 'plain' | 'danger';
  busy?: boolean;
  type?: 'button' | 'submit';
  disabled?: boolean;
  onClick?: () => void;
}

export function Button({ variant = 'plain', busy, children, disabled, type = 'button', onClick }: ButtonProps) {
  return (
    <button type={type} class={`btn btn--${variant}`} disabled={disabled || busy} aria-busy={busy} onClick={onClick}>
      {busy ? 'Working…' : children}
    </button>
  );
}

/** Form submission with a busy flag and an error message. */
export function useSubmit(action: () => Promise<void>): { busy: boolean; error: string | null; onSubmit: (e: Event) => void } {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const onSubmit = (event: Event) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    action()
      .catch((e: unknown) => setError(describe(e)))
      .finally(() => setBusy(false));
  };
  return { busy, error, onSubmit };
}

/** "Hero" from "core/hero"; "Image description" from "imageAlt". */
export function humanise(key: string): string {
  const words = key.replace(/([a-z])([A-Z])/g, '$1 $2').replace(/[_-]+/g, ' ').toLowerCase();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export type Loaded<T> = { state: 'loading' } | { state: 'error'; error: string } | { state: 'ready'; data: T };

/** Run `load` on mount (and when `reload` is called). A reload keeps showing what's there until
 * the fresh data arrives, so nothing jumps; new `deps` start from "loading". */
export function useLoad<T>(load: () => Promise<T>, deps: unknown[] = []): [Loaded<T>, () => void] {
  const [result, setResult] = useState<Loaded<T>>({ state: 'loading' });
  const [version, setVersion] = useState(0);
  const loadedFor = useRef<unknown[] | null>(null);
  useEffect(() => {
    let current = true;
    const previous = loadedFor.current;
    const same = previous !== null && previous.length === deps.length && deps.every((d, i) => Object.is(d, previous[i]));
    loadedFor.current = deps;
    if (!same) setResult({ state: 'loading' });
    load()
      .then((data) => current && setResult({ state: 'ready', data }))
      .catch((error: unknown) => current && setResult({ state: 'error', error: describe(error) }));
    return () => {
      current = false;
    };
  }, [...deps, version]);
  const reload = useCallback(() => setVersion((v) => v + 1), []);
  return [result, reload];
}

/** A busy flag and an error for one action at a time. */
export function useAction(): [boolean, string | null, (work: () => Promise<unknown>) => Promise<boolean>, (e: string | null) => void] {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = async (work: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await work();
      return true;
    } catch (e) {
      setError(describe(e));
      return false;
    } finally {
      setBusy(false);
    }
  };
  return [busy, error, run, setError];
}
