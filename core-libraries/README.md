# Known script libraries

The JavaScript libraries sections may use (see `docs/sections-design.md` §5). Each folder holds one
library, pinned, with its licence. Published sites get a copy of the files they use, served from the
site itself (`_ps/lib/<id>-<version>/`); nothing is loaded from a CDN.

| Folder | Library | Version | Licence | For |
|---|---|---|---|---|
| `jquery` | [jQuery](https://jquery.com) | 4.1.0 | MIT | Familiar plugins and simple behaviour |
| `alpine` | [Alpine.js](https://alpinejs.dev) | 3.17.5 | MIT | Small interactions written in the HTML: tabs, accordions, toggles |
| `swiper` | [Swiper](https://swiperjs.com) | 14.5.0 | MIT | Sliders and carousels |
| `glightbox` | [GLightbox](https://biati-digital.github.io/glightbox/) | 3.3.1 | MIT | Image and video lightboxes |
| `motion` | [Motion](https://motion.dev) | 14.14.0 | MIT | Animation and scroll effects |

GSAP was considered for animation and left out: its licence doesn't allow it in tools that let
people build animations visually without code, which a website builder is. Motion does the same
work under the MIT licence.

A section asks for a library in its variation's `variation.json` (`"requires": ["swiper"]`). To add
a library: a folder with its files, its `LICENSE.txt` and a `library.json`:

```json
{ "id": "swiper", "name": "Swiper", "version": "14.5.0", "license": "MIT",
  "homepage": "https://swiperjs.com", "for": "Sliders and carousels",
  "js": ["swiper-bundle.min.js"], "css": ["swiper-bundle.min.css"] }
```

## Icons and fonts

Also pinned, and drawn into pages or served from the site itself:

| What | Project | Version | Licence | Where |
|---|---|---|---|---|
| Icons (all 2,502) | [Lucide](https://lucide.dev) | 1.87.0 | ISC | `server/studioapps/pages/render/icons.json` |
| Brand icons (609, "brand-…") | [Font Awesome Free](https://fontawesome.com) | 7.3.1 | Icons CC BY 4.0, code MIT | `render/brand-icons.json` |
| The Google Fonts catalogue | [Fontsource](https://fontsource.org) (google-font-metadata) | 6.0.8 | MIT; each font its own (OFL, Apache, UFL) | `render/google-fonts.json` |
| Font conversion (uploads) | [fontTools](https://github.com/fonttools/fonttools) | ≥4.50 | MIT | a Python dependency |

Icons are plain inline SVG: no icon font and no script. Font Awesome's licence asks for credit,
which each brand icon carries as a comment in its SVG; both licences are in `ICONS-LICENSE.txt`.
Font files themselves aren't shipped: a site's chosen Google fonts are downloaded from Fontsource
once, into the install, and published with the site. `scripts/icons.py` and
`scripts/google_fonts_index.py` remake the three files from their npm packages.
