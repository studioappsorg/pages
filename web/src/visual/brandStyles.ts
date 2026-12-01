/**
 * The style panel's choices: only the brand's own values (colours, type sizes, fonts, spacing), so
 * whatever is styled in the visual editor or the section builder stays in step with Settings →
 * Brand, light and dark.
 */

const COLORS = [
  { id: 'var(--ps-text)', label: 'Text' },
  { id: 'var(--ps-muted)', label: 'Muted' },
  { id: 'var(--ps-accent-text)', label: 'Accent' },
  { id: 'var(--ps-on-accent)', label: 'On accent' },
  { id: 'var(--ps-bg)', label: 'Background' },
];
const BACKGROUNDS = [
  { id: 'transparent', label: 'None' },
  { id: 'var(--ps-bg)', label: 'Background' },
  { id: 'var(--ps-surface)', label: 'Surface' },
  { id: 'var(--ps-accent)', label: 'Accent' },
  { id: 'var(--ps-accent-2)', label: 'Second accent' },
  { id: 'var(--ps-text)', label: 'Text colour' },
];
const SPACES = [
  { id: '0', label: 'None' },
  { id: 'var(--ps-space-xs)', label: 'XS' },
  { id: 'var(--ps-space-s)', label: 'S' },
  { id: 'var(--ps-space-m)', label: 'M' },
  { id: 'var(--ps-space-l)', label: 'L' },
  { id: 'var(--ps-space-xl)', label: 'XL' },
];
const SIZES = [
  { id: 'var(--ps-step--1)', label: 'Small' },
  { id: 'var(--ps-step-0)', label: 'Body' },
  { id: 'var(--ps-step-1)', label: 'Large' },
  { id: 'var(--ps-step-2)', label: 'Heading 3' },
  { id: 'var(--ps-step-3)', label: 'Heading 2' },
  { id: 'var(--ps-step-4)', label: 'Heading 1' },
];

const select = (property: string, label: string, options: { id: string; label: string }[]) =>
  ({ property, label, type: 'select', default: '', options: [{ id: '', label: 'Default' }, ...options] });
const spacing = (property: string, label: string) => select(property, label, SPACES);

/** Only the brand's own values: nothing here can step outside Settings → Brand. */
export const SECTORS = [
  {
    name: 'Text', open: true, properties: [
      select('font-family', 'Font', [{ id: 'var(--ps-font-heading)', label: 'Headings' }, { id: 'var(--ps-font-body)', label: 'Body' }]),
      select('font-size', 'Size', SIZES),
      select('font-weight', 'Weight', [{ id: '400', label: 'Regular' }, { id: '500', label: 'Medium' }, { id: '600', label: 'Semibold' }, { id: '700', label: 'Bold' }]),
      select('text-align', 'Align', [{ id: 'left', label: 'Left' }, { id: 'center', label: 'Centre' }, { id: 'right', label: 'Right' }]),
      select('color', 'Colour', COLORS),
    ],
  },
  {
    name: 'Box', open: true, properties: [
      select('background-color', 'Background', BACKGROUNDS),
      spacing('padding-top', 'Space inside, top'), spacing('padding-bottom', 'Space inside, bottom'),
      spacing('padding-left', 'Space inside, left'), spacing('padding-right', 'Space inside, right'),
      spacing('margin-top', 'Space above'), spacing('margin-bottom', 'Space below'),
      select('border-radius', 'Corners', [{ id: '0', label: 'Square' }, { id: 'var(--ps-radius)', label: 'Theme' }, { id: '999px', label: 'Round' }]),
      select('border', 'Border', [{ id: 'none', label: 'None' }, { id: '1px solid var(--ps-border)', label: 'Thin' }]),
    ],
  },
  {
    name: 'Layout', open: false, properties: [
      select('display', 'Arrange', [{ id: 'block', label: 'Stacked' }, { id: 'flex', label: 'In a row' }, { id: 'grid', label: 'Grid' }, { id: 'none', label: 'Hidden' }]),
      select('grid-template-columns', 'Grid columns', [{ id: '1fr', label: '1' }, { id: '1fr 1fr', label: '2' }, { id: 'repeat(3, 1fr)', label: '3' }, { id: 'repeat(4, 1fr)', label: '4' }]),
      select('gap', 'Gap', SPACES),
      select('flex-wrap', 'Wrap', [{ id: 'wrap', label: 'Wrap' }, { id: 'nowrap', label: "Don't wrap" }]),
      select('justify-content', 'Spread', [{ id: 'flex-start', label: 'Start' }, { id: 'center', label: 'Centre' }, { id: 'flex-end', label: 'End' }, { id: 'space-between', label: 'Apart' }]),
      select('align-items', 'Line up', [{ id: 'flex-start', label: 'Top' }, { id: 'center', label: 'Middle' }, { id: 'flex-end', label: 'Bottom' }, { id: 'stretch', label: 'Stretch' }]),
      select('max-width', 'Width', [{ id: 'none', label: 'Full' }, { id: '42rem', label: 'Narrow' }, { id: 'var(--ps-max-width)', label: 'Site width' }]),
      select('margin-left', 'Left edge', [{ id: 'auto', label: 'Centre' }, { id: '0', label: 'Edge' }]),
      select('margin-right', 'Right edge', [{ id: 'auto', label: 'Centre' }, { id: '0', label: 'Edge' }]),
    ],
  },
];
