# Connections: calling APIs from a site

A **connection** is a named API that a site's sections may call. You set connections up in
**Settings → Connections**, one list per site.

## Setting one up

| Field | What it is |
|---|---|
| **Name** | How sections refer to it: lower case, for example `ephemeris`. |
| **Address** | The API's base address, for example `https://api.example.com`. Paths are added to it. |
| **Key** | Optional. It's stored encrypted on the server (`secret.key` in the data folder, readable only by the app). It is never sent to the browser and never written into published pages. |
| **The key is sent** | Not at all, in a header (for example `X-API-Key`), as `Authorization: Bearer …`, or in the address (for example `?apikey=`). |
| **Paths sections may call** | The only paths that may be called, one per line. `*` matches one part (`/charts/*`), and a trailing `/**` matches anything below (`/v1/**`). Anything else is refused, so a connection can't be used as an open relay. |
| **Ways to call** | Read (GET) always; Send (POST) if you tick it. |
| **Keep answers for** | How long an answer is cached, from *Don't keep* to *1 day*. 5 minutes to start with. |
| **Calls per visitor per minute** | A limit for each visitor. |

When you edit a connection, leave the key box empty to keep the key you have. **Try a call** asks the API
just as a section would and shows the answer. If the API echoes the key back, it appears as `[key]`.

What the app accepts from an API:

- JSON or plain text only, up to 2 MB.
- Redirects are not followed.
- Link-local addresses (such as cloud metadata) are always refused. When the app runs as a StudioHub,
  private and loopback addresses are refused too.

## Three ways to use it

### 1. The From an API section (no code)

Add **From an API** (Collections) to a page and fill in **What to show**:

| Field | Example (the ephemeris stand-in) |
|---|---|
| Connection | `ephemeris` |
| Path | `/v1/positions` |
| Query | `date={today}` |
| Where the list is | `bodies` (a dotted path into the JSON; empty if the answer is the list) |
| Title | `{glyph} {name}` |
| Small print | `{degree}° {sign}` |
| Text | `{description}` |
| Link, Image | `{url}`, `{image.src}` |
| Show at most | 12 |

`{…}` takes a value from each item and accepts dotted paths. `{today}` works in the path and the query.
It comes in two layouts, **List** and **Cards**.

The data is fetched **when the site is published**, so the page is plain HTML: fast, readable by search
engines, and with no live call. To keep it current, set **Refresh what pages show from APIs** (under
Settings → Connections) to every hour or every day. The app checks every five minutes and republishes sites that are due. This doesn't
run in StudioHub mode.

### 2. Live, from a section's script

A layout's `section.js` gets `ps.api`:

```js
export default async function (el, ps) {
  const sky = await ps.api('ephemeris', '/v1/positions', { date: '2026-12-01' });
  // …draw sky.bodies into el
}
```

The call goes through the site's own address (`/_ps/api/ephemeris/v1/positions?…`). The app checks that
the path is allowed, adds the key, applies the cache and the limit, and returns the JSON. If something goes
wrong, `ps.api` throws an error with a plain message the section can show.

### 3. Public APIs, straight from the browser

`ps.fetch(url)` calls a public API (one that allows browsers, CORS) directly. List the addresses scripts may
reach under **Settings → Connections → Public APIs scripts may call directly**. These become the page's `connect-src`,
and anything else is blocked.

## Where the live calls run

Live calls (`ps.api`) need the app. Those work in the editor's preview and on sites the app serves on their
own domains. A site exported as plain files and hosted elsewhere keeps its published data and its
`ps.fetch` calls, but not `ps.api`.

## Trying it: the ephemeris stand-in

`examples/ephemeris-standin/server.py` is a small API shaped like ephemeralREST. It needs a key and gives
approximate positions of the Sun, Moon and planets (to about a degree).

```sh
python examples/ephemeris-standin/server.py          # http://127.0.0.1:8060, key "demo-key"
```

Then add this connection:

- **Name:** `ephemeris`
- **Address:** `http://127.0.0.1:8060`
- **Key:** `demo-key`, sent as the header `X-API-Key`
- **Paths sections may call:** `/v1/positions`

`examples/packs/sky-today/` is a pack (zip the folder and upload it in Library → Packs) with a **Sky today**
section. Its *Wheel* layout draws the zodiac and the planets live with `ps.api`.

### Moving to the real ephemeralREST

Change the connection's address and key, and set the paths to the endpoints you use. If its answers
are shaped differently, change the section's mappings (*Where the list is*, *Title* and so on), or the field
names in `sky/variations/wheel/section.js`. Nothing else changes.
