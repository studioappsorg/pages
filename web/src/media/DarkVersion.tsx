/**
 * An image's version for dark mode. It belongs to the image, not to the place it's used: set it
 * once, in Media or beside any image field, and every page that shows the image follows.
 */

import { useEffect, useState } from 'preact/hooks';
import { api } from '../api';
import { describe } from '../ui';
import { MediaPicker } from './Picker';

export interface DarkImages {
  /** Each image's dark version, by path or address. */
  images: Record<string, string>;
  set: (image: string, dark: string) => Promise<void>;
  /** Goes up with each change, to draw a preview again. */
  version: number;
}

/** The site's dark versions; undefined until they're read, and for people who can't change them. */
export function useDarkImages(siteId: string | null | undefined, allowed = true): DarkImages | undefined {
  const [state, setState] = useState<{ images: Record<string, string>; version: number } | null>(null);
  useEffect(() => {
    setState(null);
    if (!siteId || !allowed) return;
    let gone = false;
    api.darkImages(siteId).then((images) => { if (!gone) setState({ images, version: 0 }); }, () => undefined);
    return () => { gone = true; };
  }, [siteId, allowed]);
  if (!siteId || !state) return undefined;
  return {
    ...state,
    set: async (image, dark) => {
      const images = await api.setDarkImage(siteId, image, dark);
      setState((s) => ({ images, version: (s?.version ?? 0) + 1 }));
    },
  };
}

export function DarkVersion({ siteId, image, dark, base, label }: {
  siteId: string; image: string; dark: DarkImages; base: string; label: string;
}) {
  const [picking, setPicking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const value = dark.images[image] ?? '';
  const save = (next: string) => {
    setError(null);
    dark.set(image, next).catch((e: unknown) => setError(describe(e)));
  };
  return (
    <div class="dark-version">
      {value ? (
        <>
          <button type="button" class="dark-version__thumb" onClick={() => setPicking(true)} aria-label={`${label}: change the dark version`}>
            <img src={/^https?:/.test(value) ? value : `${base}/${value}`} alt="" />
          </button>
          <span class="dark-version__text">Dark version</span>
          <button type="button" class="btn btn--small" onClick={() => setPicking(true)}>Change…</button>
          <button type="button" class="btn btn--small" aria-label={`${label}: remove the dark version`} onClick={() => save('')}>Remove</button>
        </>
      ) : (
        <button type="button" class="btn btn--small" onClick={() => setPicking(true)}>Add dark version…</button>
      )}
      <small class="hint">{error ? <span role="alert" class="dark-version__error">{error}</span>
        : value ? 'Shown in dark mode, everywhere this image is used.' : 'Without one, this image shows in dark mode too.'}</small>
      {picking && (
        <MediaPicker siteId={siteId} current={value || image} title="Choose the dark version" onClose={() => setPicking(false)}
                     onPick={(item) => save(item.path)} />
      )}
    </div>
  );
}
