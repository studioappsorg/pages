# Installing Pages

## On a server

Use a fresh Ubuntu or Debian server with 1 GB of memory or more and a public IPv4 address.

1. Pick an address for Pages itself, such as `publish.yourbusiness.com`. Point it at the server with an **A record**.
2. Run:

   ```sh
   curl -fsSL https://getstudioapps.com/pages | sudo bash
   ```

3. Open the address it prints. The first person to open it becomes the owner.
4. In **Owner**, set up [email, your business's look and your people](standalone.md).

The installer:

- Installs Docker if it isn't there.
- Checks the address points at the server. If it doesn't exist yet or points elsewhere, it says so, shows the record to add, and lets you check again or stop.
- Sets up the server's **shared Caddy**: the `studioapps` command from [studio-edge](https://github.com/studioappsorg/studio-edge), pinned to the version this installer was tested with. Every Studio app on the server shares it. It holds ports 80 and 443 and gets every HTTPS certificate.
- Runs Pages behind it, in `/opt/studioapps/pages`:

  ```
  /opt/studioapps/pages/
    compose.yml           the app (no ports of its own: the shared Caddy reaches it as pages-app)
    .env                  the address, image and this server's IP
    pages.caddy   Pages' own address, added to the shared Caddy
    data/                 sites, media, templates, databases (backed up daily)
      edge/               sites' own domains: domains.json, pages-sites.caddy, status.json
    backups/              the last two weeks of daily backups
  ```

- Adds the `pages` command, a daily backup, and the domain hook (below).

Running the installer again is safe. It keeps everything and updates the setup.

Options are `--domain`, `--email` (for Let's Encrypt), `--dir`, `--image`, `--yes`, `--skip-dns-check` and `--dry-run`.

## A site on its own domain

In **Settings → Site → Domain** (owners only):

1. Type the domain (`example.com` or `www.example.com`).
2. Choose whether the other name, with or without `www`, is sent to it.
3. Save.

**Check DNS** shows what each name points to. It says what to change if a name doesn't point at the server, and explains Cloudflare's proxy: set SSL/TLS to *Full (strict)*.

Behind the scenes:

1. Pages writes one block per site into `data/edge/pages-sites.caddy`.
2. A systemd path unit (`pages-domains.path`) notices the change and runs `pages apply-domains`.
3. That command hands the file to the shared Caddy (`studioapps site add pages-sites`), which checks the whole configuration before reloading. A refused file changes nothing for the other sites.
4. The outcome is written to `data/edge/status.json`. The domain card shows *Being set up*, then *Live* or Caddy's message.

The site is served by Pages itself, from the files **Publish** wrote. Caddy adds HTTPS, compression and HSTS. At a site's domain:

- Only the published files are reachable, not the editor or the API.
- `/dl/<item>/` counts a download, then sends the visitor to the file.
- `/_ps/health` answers for uptime checks.
- Any other missing page gets the site's `404.html`.

## The `pages` command

| Command | Does |
|---|---|
| `pages status` | Containers, address, health and sites |
| `pages logs` | Follows the app's log. Caddy's log is `studioapps edge logs pages` |
| `pages update` | Backs up, pulls the new image and restarts. Databases migrate on start |
| `pages backup [--keep N]` | One `.tar.gz` of everything in `backups/`. Databases are copied with SQLite's online backup |
| `pages restore FILE` | Asks first, backs up the current data, stops the app, restores and starts it again. If the restore fails, nothing changes |
| `pages sites` | Sites, ids and domains |
| `pages publish [SITE]` | Publishes one site, or all of them |
| `pages reset-password EMAIL` | A new password for someone who's locked out |
| `pages reset-two-step EMAIL` | Turns off two-step sign-in for someone who's lost their phone and recovery codes |
| `pages template-install FILE.zip` | Installs a template, with the same checks as uploading one |
| `pages apply-domains` | Hands the domains to the shared Caddy. This happens automatically |
| `restart`, `stop`, `start`, `version` | |

## Behind StudioHub

Pages meets the Studio Apps contract, the same as Campaign:

- **Address:** it runs at `/pages` under the hub's address.
- **Signing in:** the hub signs people in, and its roles (owner, user) are Pages'.
- **Data:** each hub account gets its own folder, `<hub data>/<username>/pages/`, which holds that account's people, sites, templates and media. A new account starts with the sample site.
- **The hub's calls:** `/_studio/` (manifest, health, provision, people, sync, local logins) checks the hub's signed token.

Sites' own domains aren't available behind StudioHub yet. The domain card says so. Publishing works, and the files can be copied anywhere.

**In the hub's catalogue.** Pages is in studio_hub's `catalog/catalog.json` as `pages` (from 0.20.4). For each new release, put its version and the digest from the release run in that entry:

```json
{
  "slug": "pages",
  "name": "Pages",
  "description": "Websites built from templates and sections: a blog, downloads, forms from Forms and newsletter signups from Campaign.",
  "version": "0.20.4",
  "image": "ghcr.io/studioappsorg/pages@sha256:<digest>",
  "port": 8080,
  "env": {
    "PAGES_BASE_URL": "{public_url}/{slug}"
  }
}
```

## Releasing

1. On GitHub: Actions → **Release** → **Run workflow** on `main` with the version (`0.8.0`, as in
   `server/pyproject.toml`); it makes the tag. Or tag on `main`:
   `git tag -a v0.8.0 -m "Pages 0.8.0" && git push origin v0.8.0`.
2. The release workflow:
   - runs the checks;
   - builds the image for Intel/AMD and ARM;
   - pushes it as `ghcr.io/studioappsorg/pages:0.8.0`, `:0.8` and `:latest`;
   - attaches `install.sh` and its SHA-256 to a GitHub release.
3. Point `https://getstudioapps.com/pages` at that release's `install.sh`, as for the other apps.
4. In GitHub, make the package `pages` public, so servers can pull it without signing in.

**First time only:** add Pages to studio-checks' `addresses.json` (the patch comes with this release). The addresses check in CI fails until it's there.
