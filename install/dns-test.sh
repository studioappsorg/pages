#!/usr/bin/env bash
# What the installer says when its address isn't ready: no DNS record, one pointing elsewhere, and
# one pointing here. Runs the real installer with stand-ins for the commands that ask the outside
# world; it stops before anything is installed. Needs no root:
#
#   bash install/dns-test.sh
set -euo pipefail

installer=$(cd "$(dirname "$0")" && pwd)/install.sh
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/bin"
stand_in() { printf '#!/bin/sh\n%s\n' "$2" > "$work/bin/$1"; chmod +x "$work/bin/$1"; }
stand_in id 'echo 0'
stand_in ip 'echo "default via 203.0.113.1"'
stand_in docker 'echo 29.0.0'
stand_in curl 'exit 22'  # so a good address gets no further than fetching the shared Caddy
stand_in resolvectl 'exit 1'
# As the real one: a name that doesn't exist prints nothing and fails with 2.
# shellcheck disable=SC2016  # for the stand-in to expand, not us
stand_in getent '[ -n "$FAKE_IP" ] || exit 2; echo "$FAKE_IP STREAM pages.example.com"'

failed=0
check() {  # check WHAT ADDRESS-FOUND EXPECTED-TEXT...
  local what=$1 found=$2 out code=0 text
  shift 2
  out=$(PATH="$work/bin:$PATH" FAKE_IP=$found PAGES_PUBLIC_IP=203.0.113.10 STUDIOAPPS_COMMAND="$work/none" \
    bash "$installer" --yes --domain pages.example.com --dir "$work/pages" 2>&1) || code=$?
  for text in "$@"; do
    if ! grep -qF -- "$text" <<< "$out"; then echo "FAIL $what: no \"$text\""; failed=1; fi
  done
  if grep -q "stopped unexpectedly" <<< "$out"; then echo "FAIL $what: stopped unexpectedly"; failed=1; fi
  if [ "$code" -eq 0 ]; then echo "FAIL $what: exit code 0, though nothing was installed"; failed=1; fi
  [ "$failed" -eq 0 ] && echo "ok   $what" || printf '%s\n' "$out"
}

check "no DNS record" "" "pages.example.com doesn't exist yet: it has no DNS record." "203.0.113.10" "Pages isn't installed yet"
check "points elsewhere" 198.51.100.7 "pages.example.com points somewhere else: 198.51.100.7" "203.0.113.10" "Pages isn't installed yet"
check "points here" 203.0.113.10 "pages.example.com → 203.0.113.10" "The server's shared Caddy"
exit "$failed"
