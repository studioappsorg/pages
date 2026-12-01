# Sky today (example pack)

A section that calls an API from the browser through one of the site's connections, with the key kept
on the server. Use it with the ephemeris stand-in (`examples/ephemeris-standin/`) or the real
ephemeralREST.

1. Start the stand-in: `python examples/ephemeris-standin/server.py` (key `demo-key`).
2. Settings → Connections → Add: name `ephemeris`, address `http://127.0.0.1:8060`, key `demo-key` in the
   header `X-API-Key`, allowed path `/v1/positions`.
3. Zip this folder (`cd examples/packs/sky-today && zip -r ../sky-today.zip .`) and upload it in
   Library → Packs. Approve its script.
4. Add the *Sky today* section to a page.

For the same data without JavaScript (and seen by search engines), add a *From an API* section: connection
`ephemeris`, path `/v1/positions`, query `date={today}`, list at `bodies`, title `{glyph} {name}`, small
print `{degree}° {sign}`. Set *Refresh* to daily in Settings → Connections.
