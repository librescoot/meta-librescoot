#!/bin/sh
set -eu

ROOT=$(CDPATH='' cd -- "$(dirname "$0")/.." && pwd)
SCRIPT="$ROOT/files/ppp-link-rate"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/bin"

cat > "$TMP/bin/pppd" <<'STUB'
#!/bin/sh
printf '%s\n' "$*" > "$PPPD_LOG"
STUB
cat > "$TMP/bin/systemd-cat" <<'STUB'
#!/bin/sh
cat >> "$JOURNAL_LOG"
STUB
chmod +x "$TMP/bin/pppd" "$TMP/bin/systemd-cat"

export PATH="$TMP/bin:$PATH" PPPD_LOG="$TMP/pppd.log" JOURNAL_LOG="$TMP/journal.log"
export PPP_RATE_FILE="$TMP/rate"

expect_pppd() {
    sh "$SCRIPT" start
    [ "$(cat "$PPPD_LOG")" = "$1" ] || {
        printf 'pppd args: %s, expected: %s\n' "$(cat "$PPPD_LOG")" "$1" >&2
        exit 1
    }
}

stopped() {
    EXIT_STATUS="$1" sh "$SCRIPT" stopped
}

# A fresh session uses the peers file's rate.
expect_pppd 'call uart-link nodetach'

# A clean stop or a dropped link keeps the rate.
stopped 5
stopped 16
expect_pppd 'call uart-link nodetach'

# Negotiation gave up: the restart tries the old rate, the next failure the new.
stopped 10
expect_pppd 'call uart-link nodetach 250000'
grep -q 'retrying at 250000' "$JOURNAL_LOG"
stopped 15
expect_pppd 'call uart-link nodetach 250000'
stopped 10
expect_pppd 'call uart-link nodetach'

# The boards switch at different periods, or two current boards out of step
# could stay on opposite rates.
mdb=$(sed -n 's/^maxfail //p' "$ROOT/files/uart-link-mdb")
dbc=$(sed -n 's/^maxfail //p' "$ROOT/files/uart-link-dbc")
[ "$mdb" -gt 0 ] && [ "$dbc" -gt 0 ] && [ "$mdb" != "$dbc" ] || {
    echo "maxfail must be nonzero and differ between boards (mdb=$mdb dbc=$dbc)" >&2
    exit 1
}
# A passive MDB never gives up, so it would never switch.
! grep -qx passive "$ROOT/files/uart-link-mdb" || { echo "uart-link-mdb is passive" >&2; exit 1; }
