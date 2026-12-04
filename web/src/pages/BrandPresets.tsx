/**
 * The ready-made brands as cards, each drawn in its own colours, fonts, corners and style, so the
 * choice is made by looking. Clicking one restyles the preview at once; nothing is saved until Save.
 */
import { useEffect, useState } from 'preact/hooks';
import { api, type BrandPreset, type CatalogueFont } from '../api';
import { fontCatalogue, useFace, useVisible } from './FontPicker';

const BUTTON_RADIUS = { rounded: 'calc(var(--r) * 0.75)', pill: '999px', square: '0px' } as const;
const WEIGHT = { regular: 400, semibold: 600, bold: 700, heavy: 800 } as const;
const TRACK = { normal: '-0.015em', tight: '-0.03em', tighter: '-0.045em' } as const;

function PresetCard({ preset, fonts, current, suggested, onPick }: {
  preset: BrandPreset; fonts: CatalogueFont[]; current: boolean; suggested: boolean; onPick: () => void;
}) {
  const [ref, visible] = useVisible<HTMLButtonElement>();
  const sample = (family: string) => {
    const f = fonts.find((x) => x.family === family);
    return f ? api.fontSampleUrl(f.id) : null;
  };
  const headFace = useFace(sample(preset.fonts.heading), visible);
  const bodyFace = useFace(sample(preset.fonts.body), visible);
  const c = preset.colors;
  const s = preset.style;
  const dark = s.feature === 'dark';
  const top = dark ? { background: `radial-gradient(120% 110% at 85% 0%, ${c['accent-2'] ?? c.accent}55, #0F1116 62%)`, color: '#F2F3F5' }
    : { background: c.bg, color: c.text };
  const label = s.labels === 'off' ? null : s.labels === 'muted' ? (c.muted ?? c.text) : s.labels === 'second' ? (c['accent-2'] ?? c.accent) : c.accent;
  const card = s.cards === 'filled' ? { background: c.surface ?? c.bg, border: '1px solid transparent' }
    : s.cards === 'plain' ? { background: 'transparent', border: '1px solid transparent' }
      : { background: c.surface ?? c.bg, border: `1px solid ${c.border ?? c.text + '22'}` };
  return (
    <button ref={ref} type="button" class="preset" aria-pressed={current} onClick={onPick}
            style={{ '--r': preset.radius, background: c.bg, color: c.text, fontFamily: bodyFace } as Record<string, string>}>
      <span class="preset__top" style={top}>
        {label && <span class="preset__label" style={{ color: dark ? '#9DB2FF' : label }}>Label</span>}
        <span class="preset__heading" style={{ fontFamily: headFace, fontWeight: WEIGHT[s.headings], letterSpacing: TRACK[s.tracking] }}>Clear and calm</span>
        <span class="preset__buttons">
          <span style={{ background: dark ? '#F2F3F5' : c.accent, borderRadius: BUTTON_RADIUS[preset.buttons] }} />
          <span style={{ border: `1px solid ${dark ? '#F2F3F555' : (c.border ?? c.text + '33')}`, borderRadius: BUTTON_RADIUS[preset.buttons] }} />
        </span>
      </span>
      <span class="preset__card" style={{ ...card, borderRadius: preset.radius }}>
        <span class="preset__chip" style={{
          borderRadius: s.icons === 'circle' ? '50%' : '28%',
          background: s.icons === 'plain' ? 'transparent' : s.icons === 'neutral' ? c.bg : `${s.icons === 'tinted' ? (label ?? c.accent) : c.accent}22`,
          boxShadow: s.icons === 'neutral' ? `inset 0 0 0 1px ${c.border ?? c.text + '22'}` : 'none',
        }} />
        <span class="preset__lines"><span style={{ background: c.text }} /><span style={{ background: c.muted ?? c.text, opacity: 0.5 }} /></span>
      </span>
      <span class="preset__name">
        <strong>{preset.name}</strong>{suggested && <em>Suggested</em>}
      </span>
      {preset.about && <span class="preset__about">{preset.about}</span>}
    </button>
  );
}

export function BrandPresets({ presets, currentId, onPick }: {
  presets: BrandPreset[]; currentId: string | null; onPick: (p: BrandPreset) => void;
}) {
  const [fonts, setFonts] = useState<CatalogueFont[]>([]);
  useEffect(() => { fontCatalogue().then(setFonts, () => undefined); }, []);
  return (
    <div class="field">
      <span id="brand-presets">Start from a ready-made brand</span>
      <div class="presets" role="group" aria-labelledby="brand-presets">
        {presets.map((p, i) => (
          <PresetCard key={p.id} preset={p} fonts={fonts} current={p.id === currentId} suggested={i === 0}
                      onPick={() => onPick(p)} />
        ))}
      </div>
      <small class="hint">One click sets the colours, fonts, shape and style, and the preview shows your site in it. Your logo stays, and nothing is kept until you save.</small>
    </div>
  );
}
