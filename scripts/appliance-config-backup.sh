#!/usr/bin/env bash
# Nightly copy of the two appliance configurations that live outside every Proxmox guest:
# the firewall (OPNsense config.xml) and the NAS (TrueNAS config database). They land in
# the NAS share that the off-site restic job already copies, so a rebuild from the
# off-site backup alone has them.
#
# Runs on the control node (Jarvis) from a systemd user timer. Needs two API keys, kept
# outside the repo (mode 600):
#   ~/.config/opnsense-backup-key   two lines: key, secret   (OPNsense: System -> Access ->
#                                   Users -> a user with only "Diagnostics: Configuration
#                                   History" -> API keys -> +)
#   ~/.config/truenas-backup-key    one line: API key        (TrueNAS: user menu -> API Keys)
# Settings come from the environment or ~/.config/appliance-config-backup.env:
#   OPNSENSE_URL=https://<firewall-ip>   TRUENAS_URL=https://<nas-ip>
#   DEST=/path/to/nas/share/90_Backups/appliance-configs   KEEP_DAYS=60
#   HC_URL=<optional Healthchecks ping URL>
#
# The TrueNAS file includes the secret seed, so encrypted fields (cloud credentials,
# keys) still work after a restore. Both files hold password hashes and private keys:
# they are as sensitive as the .env files on the same share.
set -euo pipefail

CONF="${APPLIANCE_BACKUP_ENV:-$HOME/.config/appliance-config-backup.env}"
[ -f "$CONF" ] && . "$CONF"
: "${OPNSENSE_URL:?set OPNSENSE_URL}" "${TRUENAS_URL:?set TRUENAS_URL}" "${DEST:?set DEST}"
KEEP_DAYS="${KEEP_DAYS:-60}"
STAMP="$(date +%Y-%m-%d)"
fail=0

ping_hc() { [ -n "${HC_URL:-}" ] && curl -fsS -m 10 --retry 3 -o /dev/null "$HC_URL$1" || true; }
ping_hc /start

[ -d "$(dirname "$DEST")" ] || { echo "$(dirname "$DEST") missing: NAS share not mounted, refusing to write locally" >&2; ping_hc /fail; exit 1; }
mkdir -p "$DEST/opnsense" "$DEST/truenas"

# OPNsense: the running config.xml.
if [ -f "$HOME/.config/opnsense-backup-key" ]; then
  { read -r OKEY; read -r OSECRET; } < "$HOME/.config/opnsense-backup-key"
  out="$DEST/opnsense/config-$STAMP.xml"
  if curl -fsS -k -m 60 -u "$OKEY:$OSECRET" "$OPNSENSE_URL/api/core/backup/download/this" -o "$out.tmp" \
     && grep -q '<opnsense>' "$out.tmp"; then
    mv "$out.tmp" "$out"; echo "opnsense: $(stat -c %s "$out") bytes -> $out"
  else
    rm -f "$out.tmp"; echo "opnsense: download failed" >&2; fail=1
  fi
else
  echo "opnsense: no key at ~/.config/opnsense-backup-key" >&2; fail=1
fi

# TrueNAS: config database plus secret seed, as a tar.
if [ -f "$HOME/.config/truenas-backup-key" ]; then
  TKEY="$(head -n1 "$HOME/.config/truenas-backup-key")"
  out="$DEST/truenas/config-$STAMP.tar"
  if curl -fsS -k -m 120 -X POST -H "Authorization: Bearer $TKEY" -H 'Content-Type: application/json' \
       -d '{"secretseed": true}' "$TRUENAS_URL/api/v2.0/config/save" -o "$out.tmp" \
     && tar -tf "$out.tmp" >/dev/null 2>&1; then
    mv "$out.tmp" "$out"; echo "truenas: $(stat -c %s "$out") bytes -> $out"
  else
    rm -f "$out.tmp"; echo "truenas: download failed" >&2; fail=1
  fi
else
  echo "truenas: no key at ~/.config/truenas-backup-key" >&2; fail=1
fi

# Keep KEEP_DAYS days, but never delete the newest copy of either.
for d in opnsense truenas; do
  newest="$(ls -1t "$DEST/$d" 2>/dev/null | head -n1)"
  find "$DEST/$d" -type f -name 'config-*' -mtime +"$KEEP_DAYS" ! -name "$newest" -delete
done

if [ "$fail" -eq 0 ]; then ping_hc ""; else ping_hc /fail; exit 1; fi
