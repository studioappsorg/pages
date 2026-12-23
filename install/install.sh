#!/usr/bin/env bash
# Pages installer: https://getstudioapps.com/pages
#
#   curl -fsSL https://getstudioapps.com/pages | sudo bash
#
# On a fresh Ubuntu or Debian server, this:
#   1. installs Docker (if it isn't there),
#   2. checks the address you choose points at this server,
#   3. sets up the server's shared Caddy (the `studioapps` command), which every Studio app
#      shares and which gets and renews the HTTPS certificates,
#   4. runs Pages behind it, in /opt/studioapps/pages,
#   5. adds a `pages` command for updates, backups and logs, a daily backup, and the
#      hook that puts sites' own domains live when you add them in Pages.
#
# Running it again is safe: it keeps your sites and settings and updates the setup.
#
# Options (all optional; you're asked for anything missing):
#   --domain pages.example.com   the address Pages itself will live at
#   --email you@example.com        for certificate notices from Let's Encrypt
#   --dir /opt/studioapps/pages   where it's installed
#   --image IMAGE                  the Pages container image to run
#   --yes                          don't ask questions (needs --domain)
#   --skip-dns-check               don't check the address points here
#   --edge-script FILE             use this copy of the shared Caddy's script (it must still match)
#   --dry-run                      write the files, but don't install or start anything

# Plain `sh` (dash on Ubuntu) can't run this script. Say so before it trips over Bash syntax.
if [ -z "${BASH_VERSION:-}" ]; then
  echo "Pages' installer needs bash. Run it like this:" >&2
  echo "  curl -fsSL https://getstudioapps.com/pages | sudo bash" >&2
  exit 1
fi

set -Eeuo pipefail
trap 'printf "\nError: the installer stopped unexpectedly (line %s). Please report this, with the output above.\n" "$LINENO" >&2' ERR

# Until 1.0 the newest release; from 1.0, the major version (`:1`), so a future 2.0 with
# breaking changes never arrives through `pages update` by surprise.
DEFAULT_IMAGE="ghcr.io/studioappsorg/pages:latest"
DEFAULT_DIR="/opt/studioapps/pages"
APP_UID=10001  # the container's pages user

# The shared Caddy (studio-edge) this installer was tested with.
EDGE_VERSION="0.1.0"
EDGE_SHA256="e52391e30d05f40ff1c0c42074e36c4658f9892d0be76277d058d7a6cb066bef"
EDGE_URL="https://getstudioapps.com/edge/edge-${EDGE_VERSION}.sh"
STUDIOAPPS="${STUDIOAPPS_COMMAND:-/usr/local/bin/studioapps}"
EDGE_IP="172.31.250.2"  # the shared Caddy's fixed address on the studioapps network

bold=""; dim=""; red=""; green=""; reset=""
if [ -t 1 ]; then
  bold=$'\e[1m'; dim=$'\e[2m'; red=$'\e[31m'; green=$'\e[32m'; reset=$'\e[0m'
fi

say()  { printf '%s\n' "$*"; }
step() { printf '\n%s==> %s%s\n' "$bold" "$*" "$reset"; }
ok()   { printf '%s✓%s %s\n' "$green" "$reset" "$*"; }
warn() { printf '%s!%s %s\n' "$red" "$reset" "$*" >&2; }
die()  { printf '\n%sError:%s %s\n' "$red" "$reset" "$*" >&2; exit 1; }

# Questions read from the terminal, because stdin is this script when piped from curl.
has_tty() { [ -r /dev/tty ] && [ -w /dev/tty ] && { : < /dev/tty; } 2>/dev/null; }
ask() {
  local prompt=$1 default=${2:-} answer
  if [ -n "$default" ]; then prompt="$prompt [$default]"; fi
  printf '%s: ' "$prompt" > /dev/tty
  IFS= read -r answer < /dev/tty || answer=""
  printf '%s' "${answer:-$default}"
}

valid_domain() {
  [[ $1 =~ ^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$ ]]
}

usage() { sed -n '2,26p' "$0" 2>/dev/null | sed 's/^# \{0,1\}//'; }

# ---------------------------------------------------------------------------

parse_args() {
  DOMAIN=""; ACME_EMAIL=""; DIR="$DEFAULT_DIR"; IMAGE=""; YES=0; DRY_RUN=0; SKIP_DNS=0; EDGE_SCRIPT=""
  while [ $# -gt 0 ]; do
    case $1 in
      --domain) DOMAIN=${2:-}; shift 2 ;;
      --email) ACME_EMAIL=${2:-}; shift 2 ;;
      --dir) DIR=${2:-}; shift 2 ;;
      --image) IMAGE=${2:-}; shift 2 ;;
      --edge-script) EDGE_SCRIPT=${2:-}; shift 2 ;;
      --yes|-y) YES=1; shift ;;
      --skip-dns-check) SKIP_DNS=1; shift ;;
      --dry-run) DRY_RUN=1; shift ;;
      --help|-h) usage; exit 0 ;;
      *) die "Unknown option: $1 (try --help)" ;;
    esac
  done
  DOMAIN=$(printf '%s' "$DOMAIN" | tr '[:upper:]' '[:lower:]' | sed 's|^https\{0,1\}://||; s|/.*$||')
}

load_existing() {
  # Running again: keep what was chosen last time unless told otherwise.
  if [ -f "$DIR/.env" ]; then
    local key value
    while IFS='=' read -r key value; do
      case $key in
        PAGES_DOMAIN) [ -n "$DOMAIN" ] || DOMAIN=$value ;;
        ACME_EMAIL) [ -n "$ACME_EMAIL" ] || ACME_EMAIL=$value ;;
        PAGES_IMAGE) [ -n "$IMAGE" ] || IMAGE=$value ;;
      esac
    done < "$DIR/.env"
    EXISTING=1
  else
    EXISTING=0
  fi
  [ -n "$IMAGE" ] || IMAGE=$DEFAULT_IMAGE
}

check_system() {
  step "Checking this server"
  [ "$(uname -s)" = "Linux" ] || die "Pages installs on Linux servers."
  if [ "$DRY_RUN" -eq 0 ] && [ "$(id -u)" -ne 0 ]; then
    die "Run it as root: curl -fsSL https://getstudioapps.com/pages | sudo bash"
  fi
  case $(uname -m) in
    x86_64|amd64|aarch64|arm64) ;;
    *) die "This processor ($(uname -m)) isn't supported. Use a 64-bit Intel/AMD or ARM server." ;;
  esac
  local memory_mb disk_mb probe=$DIR
  memory_mb=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo 2>/dev/null || echo 0)
  if [ "$memory_mb" -gt 0 ] && [ "$memory_mb" -lt 900 ]; then
    warn "This server has ${memory_mb} MB of memory. 1 GB or more is recommended."
  fi
  while [ ! -d "$probe" ]; do probe=$(dirname "$probe"); done
  disk_mb=$(df -Pm "$probe" 2>/dev/null | awk 'NR==2 {print $4}' || true)
  if [ -n "$disk_mb" ] && [ "$disk_mb" -lt 2048 ]; then
    warn "Only ${disk_mb} MB of disk space is free. 2 GB or more is recommended."
  fi
  # shellcheck disable=SC1091
  ok "$(. /etc/os-release 2>/dev/null && printf '%s' "${PRETTY_NAME:-Linux}"), $(uname -m), ${memory_mb} MB memory"
}

check_internet() {
  [ "$DRY_RUN" -eq 1 ] && return
  if command -v ip >/dev/null 2>&1 && ! ip -4 route show default 2>/dev/null | grep -q .; then
    die "This server has no public IPv4 address (no IPv4 route to the internet). Pages needs one:
your domains' A records point to it. Check the server's network in your hosting provider's dashboard."
  fi
}

choose_domain() {
  step "Pages' own address"
  if [ -z "$DOMAIN" ]; then
    if [ "$YES" -eq 1 ] || ! has_tty; then die "Give the address with --domain, e.g. --domain publish.yourbusiness.com"; fi
    say "Pages, where you edit your sites, needs its own address, like ${bold}pages.yourbusiness.com${reset}."
    say "Your sites get their own domains later, from Pages' settings."
    say "In your domain's DNS settings, add an ${bold}A record${reset} for it pointing to this server's IP address."
    while :; do
      DOMAIN=$(ask "Address" | tr '[:upper:]' '[:lower:]' | sed 's|^https\{0,1\}://||; s|/.*$||')
      valid_domain "$DOMAIN" && break
      warn "That doesn't look like a domain name. Try something like publish.yourbusiness.com"
    done
  fi
  valid_domain "$DOMAIN" || die "\"$DOMAIN\" isn't a valid domain name."
  if [ -z "$ACME_EMAIL" ] && [ "$YES" -eq 0 ] && has_tty; then
    ACME_EMAIL=$(ask "Your email, for certificate notices (optional)" "")
  fi
  ok "https://$DOMAIN"
}

install_docker() {
  step "Docker"
  if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
    local version
    version=$(docker version --format '{{.Server.Version}}' 2>/dev/null) || version=""
    if [ -z "$version" ] && [ "$DRY_RUN" -eq 0 ]; then
      systemctl start docker >/dev/null 2>&1 || true
      version=$(docker version --format '{{.Server.Version}}' 2>/dev/null) || version=""
      [ -n "$version" ] || die "Docker is installed but isn't running. Try: systemctl start docker"
    fi
    ok "Docker ${version:+$version }is ready"
    return
  fi
  if [ "$DRY_RUN" -eq 1 ]; then say "${dim}(dry run: would install Docker from get.docker.com)${reset}"; return; fi
  command -v curl >/dev/null 2>&1 || { apt-get update -qq && apt-get install -y -qq curl; }
  say "Installing Docker (a minute or two)..."
  curl -fsSL https://get.docker.com | sh >/tmp/pages-docker-install.log 2>&1 \
    || die "Installing Docker failed. Details: /tmp/pages-docker-install.log"
  systemctl enable --now docker >/dev/null 2>&1 || true
  docker compose version >/dev/null 2>&1 || die "Docker installed, but 'docker compose' isn't available."
  ok "Docker installed"
}

public_ip() {
  [ -n "${PAGES_PUBLIC_IP:-}" ] && { printf '%s' "$PAGES_PUBLIC_IP"; return; }
  curl -4 -fsS --max-time 10 https://api.ipify.org 2>/dev/null \
    || curl -4 -fsS --max-time 10 https://ifconfig.me 2>/dev/null \
    || true
}

# The IPv4 addresses a name points to, or nothing. getent fails for a name that doesn't exist, which
# is an answer here, not a fault: without `|| true` it would stop the installer.
resolved_ips() {
  { getent ahostsv4 "$1" 2>/dev/null || true; } | awk '{print $1}' | sort -u | tr '\n' ' '
}

check_dns() {
  step "Checking $DOMAIN points to this server"
  if [ "$SKIP_DNS" -eq 1 ] || [ "$DRY_RUN" -eq 1 ]; then say "${dim}(skipped)${reset}"; return; fi
  [ -n "$SERVER_IP" ] || { warn "Couldn't find this server's public IP address; skipping the check."; return; }
  local found answer
  while :; do
    # A server remembers for a while that a name didn't exist; ask afresh each time.
    resolvectl flush-caches >/dev/null 2>&1 || true
    found=$(resolved_ips "$DOMAIN")
    if [[ " $found " == *" $SERVER_IP "* ]]; then ok "$DOMAIN → $SERVER_IP"; return; fi
    if [ -z "$found" ]; then
      warn "$DOMAIN doesn't exist yet: it has no DNS record."
      say "At your domain's DNS provider, add this record:"
    else
      warn "$DOMAIN points somewhere else: ${found% }"
      say "At your domain's DNS provider, change its record to this:"
    fi
    say ""
    say "  Type:  ${bold}A${reset}"
    say "  Name:  ${bold}$DOMAIN${reset}"
    say "  Value: ${bold}$SERVER_IP${reset}  (this server)"
    say ""
    say "New records usually work within a few minutes, sometimes longer."
    if [ "$YES" -eq 1 ] || ! has_tty; then stop_for_dns; fi
    answer=$(ask "Press Enter to check again, or type q to stop")
    case $answer in [qQ]*) stop_for_dns ;; esac
  done
}

# Not a fault, so no "Error": there's something to do first.
stop_for_dns() {
  say ""
  say "Stopped: Pages isn't installed yet. Once $DOMAIN points to this server, run the installer again."
  exit 1
}

# ---------------------------------------------------------------------------
# The shared Caddy

edge_current() {
  [ -x "$STUDIOAPPS" ] || return 1
  local have
  have="$("$STUDIOAPPS" version 2>/dev/null || true)"
  [ -n "$have" ] && [ "$(printf '%s\n%s\n' "$EDGE_VERSION" "$have" | sort -V | head -n 1)" = "$EDGE_VERSION" ]
}

install_edge() {
  step "The server's shared Caddy"
  if edge_current; then
    ok "The studioapps command is already installed ($("$STUDIOAPPS" version))"
  elif [ "$DRY_RUN" -eq 1 ]; then
    say "${dim}(dry run: would install ${EDGE_SCRIPT:-$EDGE_URL} as $STUDIOAPPS)${reset}"
  else
    local fetched
    fetched=$(mktemp)
    if [ -n "$EDGE_SCRIPT" ]; then
      cp "$EDGE_SCRIPT" "$fetched"
    else
      curl -fsSL --max-time 30 "$EDGE_URL" -o "$fetched" || die "Couldn't download $EDGE_URL"
    fi
    echo "$EDGE_SHA256  $fetched" | sha256sum -c --quiet - >/dev/null 2>&1 \
      || { rm -f "$fetched"; die "The shared Caddy's script doesn't match the one this installer was tested with, so it wasn't used."; }
    install -m 0755 "$fetched" "$STUDIOAPPS"
    rm -f "$fetched"
    ok "Installed the studioapps command ($EDGE_VERSION)"
  fi
  if [ "$DRY_RUN" -eq 1 ]; then say "${dim}(dry run: would run studioapps edge ensure)${reset}"; return; fi
  if [ -n "$ACME_EMAIL" ]; then
    "$STUDIOAPPS" edge ensure --email "$ACME_EMAIL"
  else
    "$STUDIOAPPS" edge ensure
  fi
}

# ---------------------------------------------------------------------------
# Files

write_env() {
  cat > "$DIR/.env" <<EOF
# Pages settings, read by docker compose. Edit, then run: pages restart
PAGES_DOMAIN=$DOMAIN
ACME_EMAIL=$ACME_EMAIL
PAGES_IMAGE=$IMAGE
PAGES_SERVER_IPS=$SERVER_IP
EOF
  chmod 600 "$DIR/.env"
}

write_compose() {
  cat > "$DIR/compose.yml" <<EOF
# Written by the Pages installer; running it again replaces this file.
# Your settings are in .env; your sites are in ./data. The server's shared Caddy
# (studioapps) holds ports 80 and 443 and passes requests to the app.
name: pages

services:
  app:
    image: \${PAGES_IMAGE}
    restart: unless-stopped
    environment:
      PAGES_BASE_URL: https://\${PAGES_DOMAIN}
      PAGES_EDGE: "on"
      PAGES_EDGE_DIR: /data/edge
      PAGES_EDGE_UPSTREAM: pages-app:8080
      PAGES_SERVER_IPS: \${PAGES_SERVER_IPS}
      # Only the shared Caddy reaches the app, so only its forwarded addresses are believed.
      PAGES_TRUSTED_PROXIES: "$EDGE_IP"
    volumes:
      - ./data:/data
    networks:
      default: {}
      studioapps:
        aliases: [pages-app]
    logging:
      driver: local
      options:
        max-size: 10m

networks:
  studioapps:
    external: true
EOF
}

write_site() {
  cat > "$DIR/pages.caddy" <<EOF
# Written by the Pages installer ($DIR). Sites' own domains are in
# data/edge/pages-sites.caddy, written by Pages itself.
$DOMAIN {
	import studio pages
	request_body {
		max_size 110MB
	}
	reverse_proxy pages-app:8080
}
EOF
}

write_files() {
  step "Writing the setup to $DIR"
  mkdir -p "$DIR/data/edge" "$DIR/backups"
  write_env
  write_compose
  write_site
  if [ "$DRY_RUN" -eq 0 ]; then chown -R "$APP_UID:$APP_UID" "$DIR/data"; fi
  chmod 700 "$DIR/backups"
  ok "compose.yml, pages.caddy and .env"
}

# The hook: when Pages changes a site's domain it rewrites
# data/edge/pages-sites.caddy; systemd notices and runs `pages apply-domains`.
install_hooks() {
  local bin=/usr/local/bin/pages cron=/etc/cron.daily/pages-backup units=/etc/systemd/system
  if [ "$DRY_RUN" -eq 1 ]; then bin="$DIR/pages"; cron="$DIR/pages-backup.cron"; units="$DIR/systemd"; mkdir -p "$units"; fi
  write_ctl > "$bin"
  chmod 755 "$bin"
  printf '#!/bin/sh\n# Daily Pages backup, keeping two weeks.\n%s backup --keep 14 --quiet\n' "$bin" > "$cron"
  chmod 755 "$cron"
  cat > "$units/pages-domains.path" <<EOF
# Installed by Pages: put sites' own domains live when Pages changes them.
[Unit]
Description=Pages: watch for domain changes

[Path]
PathChanged=$DIR/data/edge/pages-sites.caddy
Unit=pages-domains.service

[Install]
WantedBy=multi-user.target
EOF
  cat > "$units/pages-domains.service" <<EOF
# Installed by Pages: hands its sites' domains to the server's shared Caddy.
[Unit]
Description=Pages: apply domain changes to the shared Caddy

[Service]
Type=oneshot
ExecStart=$bin apply-domains
EOF
  if [ "$DRY_RUN" -eq 0 ]; then
    if [ -d /run/systemd/system ]; then
      systemctl daemon-reload
      systemctl enable --now pages-domains.path >/dev/null 2>&1 \
        || warn "Couldn't start the domain hook: systemctl enable --now pages-domains.path"
    else
      warn "This server doesn't run systemd, so after changing a site's domain run: pages apply-domains"
    fi
  fi
  ok "Added the 'pages' command, a daily backup and the domain hook"
}

# The `pages` command installed on the server.
write_ctl() {
  printf '#!/usr/bin/env bash\nPAGES_DIR=%q\nSTUDIOAPPS=%q\n' "$DIR" "$STUDIOAPPS"
  cat <<'EOF'
# Manage Pages. Installed by the Pages installer.
set -euo pipefail
cd "$PAGES_DIR"
compose() { docker compose --project-directory "$PAGES_DIR" "$@"; }
domain() { sed -n 's/^PAGES_DOMAIN=//p' .env; }
app() { compose exec -T app pages "$@"; }

usage() {
  cat <<USAGE
Usage: pages COMMAND

  status                     Is it running? Shows the address, version and sites.
  logs                       Follow the app's log (Ctrl+C to stop). Caddy's: studioapps edge logs
  update                     Get the latest version and restart. Everything is backed up first.
  backup [--keep N]          Back up everything to $PAGES_DIR/backups.
  restore FILE               Replace everything with a backup (asks first).
  restart | stop | start
  sites                      The sites, their ids and domains.
  publish SITE|--all         Publish a site (or every site) again.
  reset-password EMAIL       Set a new password for someone who's locked out.
  reset-two-step EMAIL       Turn off two-step sign-in for someone who's lost their phone.
  template-install ZIP       Install a template from a zip on this server.
  apply-domains              Hand the sites' domains to the shared Caddy (done automatically).
  version
USAGE
}

backup() {
  local keep=0 quiet=0 stamp file
  while [ $# -gt 0 ]; do
    case $1 in --keep) keep=$2; shift 2 ;; --quiet) quiet=1; shift ;; *) shift ;; esac
  done
  stamp=$(date +%Y-%m-%d-%H%M%S)
  file="pages-$stamp.tar.gz"
  app backup "/data/backups/$file" --quiet
  mv "data/backups/$file" "backups/$file"
  chmod 600 "backups/$file"
  if [ "$keep" -gt 0 ]; then
    find backups -maxdepth 1 -name 'pages-*.tar.gz' | sort -r | tail -n +"$((keep + 1))" | xargs -r rm -f
  fi
  [ "$quiet" -eq 1 ] || echo "Backed up to $PAGES_DIR/backups/$file"
}

restore() {
  local file=${1:-} answer name
  [ -f "$file" ] || { echo "Usage: pages restore backups/pages-....tar.gz" >&2; exit 1; }
  printf 'This replaces ALL current Pages data with %s. A backup of the current data is made first.\nType "restore" to continue: ' "$file"
  read -r answer
  [ "$answer" = "restore" ] || { echo "Cancelled."; exit 1; }
  backup
  name=$(basename "$file")
  mkdir -p data/backups
  cp "$file" "data/backups/restore-$name"
  chown 10001:10001 "data/backups/restore-$name"
  compose stop app
  if ! compose run --rm --no-deps app pages restore "/data/backups/restore-$name"; then
    rm -f "data/backups/restore-$name"
    compose start app
    echo "Nothing was restored; Pages is running as before." >&2
    exit 1
  fi
  rm -f "data/backups/restore-$name"
  chown -R 10001:10001 data
  compose start app
  apply_domains
  echo "Restored. Open https://$(domain), and publish each site again to refresh its files."
}

# Caddy's last few lines as one JSON string: colours and control characters out, quotes escaped.
json_text() {
  printf '%s' "$1" | tail -n 6 | sed $'s/\x1b\\[[0-9;]*m//g' | tr '\n\r\t' '   ' | tr -d '\000-\037' \
    | sed 's/\\/\\\\/g; s/"/\\"/g'
}

apply_domains() {
  local file=data/edge/pages-sites.caddy status=data/edge/status.json out ok sha
  [ -f "$file" ] || return 0
  sha=$(sha256sum "$file" | cut -d' ' -f1)
  if grep -q 'reverse_proxy' "$file"; then
    if out=$("$STUDIOAPPS" site add pages-sites --file "$file" 2>&1); then ok=true; else ok=false; fi
  else
    out=$("$STUDIOAPPS" site remove pages-sites 2>&1 || true); ok=true
  fi
  printf '{"ok": %s, "sha256": "%s", "message": "%s", "at": "%s"}\n' \
    "$ok" "$sha" "$(json_text "$out")" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$status.tmp"
  chown 10001:10001 "$status.tmp" 2>/dev/null || true
  mv "$status.tmp" "$status"
  [ "$ok" = true ] || { echo "$out" >&2; return 1; }
}

case ${1:-help} in
  status)
    compose ps
    printf '\nAddress: https://%s\n' "$(domain)"
    curl -fsS --max-time 5 "https://$(domain)/api/v1/health" && echo || echo "Not answering at https://$(domain) yet."
    app sites || true
    ;;
  logs) compose logs -f --tail 200 app ;;
  update)
    backup
    compose pull --ignore-pull-failures  # an image built on this server has nothing to pull
    compose up -d --remove-orphans
    docker image prune -f >/dev/null
    echo "Updated. The databases are brought up to date automatically on start."
    ;;
  backup) shift; backup "$@" ;;
  restore) shift; restore "$@" ;;
  restart) compose restart ;;
  stop) compose stop ;;
  start) compose up -d ;;
  sites) app sites ;;
  publish)
    shift
    [ $# -gt 0 ] || set -- --all
    app publish "$@"
    ;;
  reset-password) app reset-password --email "${2:?Usage: pages reset-password EMAIL}" ;;
  reset-two-step) app reset-two-step --email "${2:?Usage: pages reset-two-step EMAIL}" ;;
  template-install)
    zip=${2:?Usage: pages template-install FILE.zip}
    mkdir -p data/incoming
    cp "$zip" data/incoming/template.zip && chown 10001:10001 data/incoming/template.zip
    if app template install /data/incoming/template.zip; then status=0; else status=$?; fi
    rm -f data/incoming/template.zip
    exit "$status"
    ;;
  apply-domains) apply_domains ;;
  version) app version ;;
  help|--help|-h) usage ;;
  *) usage; exit 1 ;;
esac
EOF
}

# ---------------------------------------------------------------------------

start() {
  step "Starting Pages"
  if [ "$DRY_RUN" -eq 1 ]; then say "${dim}(dry run: would start it and add its site to the shared Caddy)${reset}"; return; fi
  (cd "$DIR" && docker compose pull --quiet --ignore-pull-failures && docker compose up -d --remove-orphans) \
    || die "Starting failed. See: cd $DIR && docker compose logs"
  "$STUDIOAPPS" site add pages --file "$DIR/pages.caddy" \
    || die "The shared Caddy didn't accept Pages' site (its message is above). Nothing else was changed."
  /usr/local/bin/pages apply-domains || warn "Sites' own domains weren't applied; see the message above."
  say "Waiting for the HTTPS certificate (usually under a minute)..."
  local i
  for i in $(seq 1 60); do
    if curl -fsS --max-time 5 "https://$DOMAIN/api/v1/health" >/dev/null 2>&1; then
      ok "Running at https://$DOMAIN"
      return
    fi
    sleep 3
    [ $((i % 10)) -eq 0 ] && say "${dim}still waiting...${reset}"
  done
  warn "Pages started, but https://$DOMAIN isn't answering yet."
  say "Check the address's A record, and that ports 80 and 443 are open in your provider's firewall."
  say "Then see what Caddy says: studioapps edge logs pages"
}

finish() {
  printf '\n%sStudioApps Pages is installed.%s\n\n' "$bold" "$reset"
  if [ "$EXISTING" -eq 1 ]; then
    say "  Open ${bold}https://$DOMAIN${reset} and sign in as usual."
  else
    say "  Open ${bold}https://$DOMAIN${reset} to create your login. Do it now:"
    say "  the first person to open it becomes the owner."
  fi
  say ""
  say "  Give a site its own domain in Settings → Site → Domain."
  say "  Useful commands:  pages status | logs | update | backup"
  say "  Your sites:       $DIR/data   (backed up daily to $DIR/backups)"
  say ""
}

main() {
  parse_args "$@"
  load_existing
  printf '%sStudioApps Pages installer%s\n' "$bold" "$reset"
  check_system
  check_internet
  choose_domain
  install_docker
  SERVER_IP=""
  [ "$DRY_RUN" -eq 1 ] || SERVER_IP=$(public_ip)
  check_dns
  install_edge
  write_files
  install_hooks
  start
  finish
}

main "$@"
