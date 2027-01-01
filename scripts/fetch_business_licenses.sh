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

# The whole answer is a heading and one number. A failed request stops the script here.
answer=$(curl -fsS -m 120 "$CITY/resource/r5kz-chrr.csv?\$select=count(*)")
rows=$(printf '%s\n' "$answer" | tr -d '"\r' | awk 'NR == 2 { n = $0 } END { if (NR == 2) print n }')
case "$rows" in
'' | 0* | *[!0-9]*)
    echo "The city did not say how many licences there are." >&2
    exit 1
    ;;
esac
curl -fL -o "$FILE.part" "$CITY/api/v3/views/r5kz-chrr/export.csv?accessType=DOWNLOAD"
# This order: if it stops in between, the loader refuses the old file.
echo "$rows" > "$FILE.rows"
mv "$FILE.part" "$FILE.csv"
echo "$FILE.csv: the city lists $rows rows"
