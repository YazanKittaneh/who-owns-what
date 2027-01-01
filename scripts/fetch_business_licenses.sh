#!/bin/sh
# Download the city's business licences, and how many there are, for the first load.
#
#   scripts/fetch_business_licenses.sh [supplemental data directory]
#
# The count is asked for first and kept beside the file (.rows); the loader refuses a
# file with fewer. The old file stays until the new one is here.
set -eu

DIR=${1:-/root/who-owns-what/data/supplemental-20260329}/corporate
FILE=$DIR/chicago_business_licenses
CITY=https://data.cityofchicago.org

# The whole answer must be "count" and "<number>", each on its own line. A failed
# request stops the script here.
answer=$(curl -fsS -m 120 "$CITY/resource/r5kz-chrr.csv?\$select=count(*)")
rows=$(printf '%s\n' "$answer" | awk '
    { sub(/\r$/, "") }
    NR == 1 { heading = $0 }
    NR == 2 && /^"[1-9][0-9]*"$/ { rows = substr($0, 2, length($0) - 2) }
    END { if (NR == 2 && heading == "\"count\"") print rows }')
[ -n "$rows" ] || { echo "The city did not say how many licences there are." >&2; exit 1; }
curl -fL -o "$FILE.part" "$CITY/api/v3/views/r5kz-chrr/export.csv?accessType=DOWNLOAD"
# This order: if it stops in between, the loader refuses the old file.
echo "$rows" > "$FILE.rows"
mv "$FILE.part" "$FILE.csv"
echo "$FILE.csv: the city lists $rows rows"
