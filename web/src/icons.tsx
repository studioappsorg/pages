/** Line icons in the colour of the text around them, one size. */

import type { ComponentChildren } from 'preact';

function Icon({ children }: { children: ComponentChildren }) {
  return (
    <svg class="ic" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"
         stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{children}</svg>
  );
}

export const SunIcon = () => (
  <Icon><circle cx="12" cy="12" r="4" /><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4" /></Icon>
);
export const MoonIcon = () => <Icon><path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z" /></Icon>;
export const KeyIcon = () => <Icon><circle cx="8" cy="15" r="4.5" /><path d="m11.3 11.7 8.2-8.2M16 7l3 3" /></Icon>;
export const PaletteIcon = () => (
  <Icon>
    <path d="M12 3a9 9 0 1 0 0 18c1.2 0 1.8-.8 1.8-1.7 0-.5-.2-.9-.5-1.3-.3-.4-.5-.8-.5-1.3 0-1 .8-1.7 1.8-1.7H17a4 4 0 0 0 4-4C21 6.6 17 3 12 3z" />
    <path d="M7.5 11h.01M10 7.3h.01M14.5 7.3h.01M17.2 11h.01" stroke-width="2.6" />
  </Icon>
);
// The Manage menu's.
export const MessagesIcon = () => <Icon><rect x="3" y="5" width="18" height="14" rx="2.5" /><path d="m4 7.5 8 6 8-6" /></Icon>;
export const DesignIcon = () => <Icon><path d="M4 20c3.5 0 5-1.200 5-3.500a2.500 2.500 0 0 0-5 0c0 1.500-.5 2.500-1.500 3 .5.300 1 .5 1.500.5z" /><path d="M8.500 14 18.800 3.700a1.700 1.700 0 0 1 2.400 2.400L11 16.500" /></Icon>;
export const SettingsIcon = () => <Icon><path d="M4 7h9M17 7h3M4 17h3M11 17h9" /><circle cx="15" cy="7" r="2" /><circle cx="9" cy="17" r="2" /></Icon>;
export const OwnerIcon = () => <Icon><path d="M4 10v9.500h16V10M3 10l1.800-5.500h14.400L21 10zM10 19.500V14h4v5.500" /></Icon>;
export const CheckIcon = () => <Icon><path d="m5 12.500 4.500 4.500L19 7.500" /></Icon>;
export const FolderIcon = () => <Icon><path d="M3 7a2 2 0 0 1 2-2h4.200l2 2.500H19a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" /></Icon>;
export const BinIcon = () => <Icon><path d="M4 7h16M9 7V4.500h6V7M6.500 7l.8 12.500h9.400L17.500 7M10 11v5M14 11v5" /></Icon>;
