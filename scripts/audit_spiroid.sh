#!/usr/bin/env bash
set -euo pipefail
LOCK="$(realpath "$1")"
test -s "$LOCK"
TMP="$(mktemp -d)"
trap 'rm -rf -- "$TMP"' EXIT
ARCHIVE="$TMP/cargo-audit.tgz"
curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --max-time 120   'https://github.com/rustsec/rustsec/releases/download/cargo-audit/v0.23.0/cargo-audit-x86_64-unknown-linux-gnu-v0.23.0.tgz' -o "$ARCHIVE"
echo "b77993532b253fcbf550996d7716465ec3d734d4e74e7f87bfb65a19add0fb59  $ARCHIVE" | sha256sum -c -
# Extract only the reviewed binary to a private temporary path.
ENTRY="$(tar -tzf "$ARCHIVE" | grep -E '(^|/)cargo-audit$')"
test "$(printf '%s\n' "$ENTRY" | wc -l)" -eq 1
tar -xOzf "$ARCHIVE" "$ENTRY" > "$TMP/cargo-audit"
chmod 700 "$TMP/cargo-audit"
"$TMP/cargo-audit" audit --file "$LOCK" --deny warnings
