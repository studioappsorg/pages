# Visits

Pages records visits to a published site in two ways.

## Counts, for everyone (0.24)

As Pages serves the site it counts the pages opened and how many different people opened them, day by day. This works with no cookies and no script, and nobody's address is kept.

- A visitor is told apart for one day only. Pages uses a hash of their address and browser, with a salt that changes every day.
- The day's hashes and salt are deleted once that day is over.
- Robots that say so in their user agent aren't counted.
- The counts are kept for 400 days.

## Detailed visits, with consent (0.26)

Turn this on under **Settings → Site → Publishing → Detailed visits**, then publish. Published pages then ask each visitor whether they accept a cookie. **Accept** and **Decline** sit side by side and look the same.

For visitors who accept, Pages records each visit:

| What | Kept |
| --- | --- |
| IP address | 30 days, then blanked |
| Location: country, region and city, worked out from the address | 400 days |
| Browser, system and device (desktop, mobile or tablet) | 400 days |
| The site they came from (its host only, such as `www.google.com`) | 400 days |
| Each page opened, in order, and how long it was in view | 400 days |
| Time on the site: from the first page to leaving the last | 400 days |

A visit is one visitor's pages until they've been away for 30 minutes. A visitor who comes back later is shown as *returning*.

### Cookies

| Cookie | Set by | What it holds |
| --- | --- | --- |
| `ps_consent` | the banner | `yes` or `no`, for 180 days |
| `ps_vid` | Pages, after a yes | a random id that links one visitor's visits, for 180 days. It is HttpOnly, SameSite=Lax, and Secure on https. |

- Nothing is recorded without `ps_consent=yes`.
- Nothing is recorded when the browser sends Global Privacy Control. Those visitors are never asked.
- A link to `#cookie-settings` anywhere on the site opens the question again. Put one in the footer.
- Declining after accepting deletes everything recorded about that visitor, along with `ps_vid`.
- On the Visits screen, a site's managers can **Forget this visitor**, for example when someone asks.
- Authors can't see detailed visits.

### The Visits screen

The Visits screen shows the following for the last 30 days:

- visits and visitors;
- average time on site and pages per visit;
- top places, countries, referring sites, devices and browsers;
- the most recent visits, each with its pages.

### The privacy page

Settings has a **Privacy page** field. That link appears in the banner. Settings also offers suggested wording for the page:

> With your permission, this site sets a cookie (ps_vid) to recognise your visits for six months. It records the pages you open, how long you stay, the site you came from, your browser and device, and your approximate location worked out from your IP address. Your IP address is deleted after 30 days and everything else after 400 days. It's used only to understand how this site is used and is never shared or sold. You can change your answer at any time with the Cookie settings link.

This wording is a starting point, not legal advice. Check what applies where the site's visitors are.

### Locations

Locations come from DB-IP's free **IP to City Lite** database, licensed under CC BY 4.0. The Visits screen credits DB-IP, as that licence requires.

- Pages downloads the database (about 120 MB) the first time a site with detailed visits is visited, and again once it is a month old.
- Until the database is there, locations are blank.
- Private addresses always show as blank.

| Setting | Default | |
| --- | --- | --- |
| `PAGES_GEO_DIR` | `<data>/geo` | Where `dbip-city-lite.mmdb` is kept. Behind StudioHub, every account shares one copy. |
| `PAGES_GEO_DOWNLOAD` | `on` | Set to `off` to stop the monthly download. Then either put `dbip-city-lite.mmdb` in that folder yourself or leave locations blank. |

### How it works

- `render/visits.js` holds the banner. It also sends `POST /_ps/hit` when a page opens and `POST /_ps/leave` when the page is hidden or left (by `sendBeacon`, with the seconds it was in view).
- `/_ps/forget` is called when someone declines after accepting.
- `sitehost.py` answers these calls on the site's own domain. It refuses requests whose Origin is another site.
- `tracking.py` records the visits and once a day clears old addresses and visits (`upkeep`).
- `geo.py` reads and refreshes the location database.
- These tables are in each site's database (migration 013): `visitors`, `visitor_visits`, `visitor_views` and `visitor_upkeep`.
