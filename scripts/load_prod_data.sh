#!/bin/sh
# Load the Chicago source files into a running WOW stack's database.
#
#   scripts/load_prod_data.sh [--first-load] [data directory]
#
# Runs the loader with the running API's own image, network and database address,
# so it always fills the database that the site reads. Nothing is changed unless
# every file is present and readable and there is room. Each core table is swapped
# in only once its file has loaded completely (see dbtool.py).
#
# --first-load also loads tax sales, recorder documents, business links and
# neighborhood indicators. It is safe to repeat; the weekly refresh does not need
# it, because those files do not change.
#
# Does not run the owner-contact loaders or import PropStream records. Those stay
# a separate, deliberate step.
set -eu

PROJECT=${WOW_PROJECT:-who-owns-what-prod}
FIRST_LOAD=no
if [ "${1:-}" = --first-load ]; then
    FIRST_LOAD=yes
    shift
fi
DATA_DIR=${1:-/root/who-owns-what/data}
SUPPLEMENTAL=supplemental-20260329
EXPANSION=supplemental-20260331
CORE="chi_parcels.csv chi_owners.csv chi_permits.csv chi_violations.csv chi_311.csv
    chi_geographies.csv"
OPTIONAL=chi_foreclosed_rental_properties.csv # loaded when it is there
EXTRA="$SUPPLEMENTAL/tax/treasurer_annual_tax_sale.csv
    $SUPPLEMENTAL/tax/treasurer_scavenger_tax_sale.csv
    $SUPPLEMENTAL/recorder/recorder_foreclosures_mortgages_quitclaim_2013_2015.csv
    $SUPPLEMENTAL/corporate/chicago_business_owners.csv
    $SUPPLEMENTAL/corporate/chicago_business_licenses.csv
    $EXPANSION/normalized/ihs_indicators.csv"

say() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*"; }
fail() { echo "Not loading: $*" >&2; exit 1; }
container() {
    docker ps -q --filter "label=com.docker.compose.project=$PROJECT" \
        --filter "label=com.docker.compose.service=$1"
}

API=$(container api)
DB=$(container db)
[ -n "$API" ] && [ -n "$DB" ] || fail "the $PROJECT stack has no running API and database"
docker exec "$API" test -f scripts/load_prod_data.sh ||
    fail "the running API is older than this script; release first"
IMAGE=$(docker inspect -f '{{.Image}}' "$API")
NETWORK=$(docker inspect -f '{{range $name, $_ := .NetworkSettings.Networks}}{{println $name}}{{end}}' "$API" | head -n 1)

# The database address holds a password: keep it in a private file, out of the
# process list, and delete it on the way out.
ENV_FILE=$(mktemp)
trap 'rm -f "$ENV_FILE"' EXIT
trap 'exit 1' HUP INT TERM
chmod 600 "$ENV_FILE"
settings=$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$API")
printf '%s\n' "$settings" | grep '^DATABASE_URL=' > "$ENV_FILE" ||
    fail "the running API has no DATABASE_URL"
settings=
echo "WOW_ALLOW_SHRINK=${WOW_ALLOW_SHRINK:-}" >> "$ENV_FILE"

# Plain `docker run`, not `docker compose run api`: that service is limited to 1 GB,
# and grouping the owners of a whole city needs about 2 GB.
run() {
    docker run --rm --network "$NETWORK" --env-file "$ENV_FILE" \
        -v "$DATA_DIR:/app/data:ro" "$IMAGE" "$@"
}

# The site and the loader read the address with different code. Compare where each
# one actually ends up before anything is written.
# shellcheck disable=SC2016
WHERE='SELECT current_database(), inet_server_addr(), inet_server_port(), extract(epoch FROM pg_postmaster_start_time())::bigint'
site=$(docker exec -e WHERE="$WHERE" "$API" python manage.py shell -c '
import os
from django.db import connections
with connections["wow"].cursor() as cursor:
    cursor.execute(os.environ["WHERE"])
    print("at", *cursor.fetchone())' | grep '^at ') || fail "the running API cannot reach its database"
loader=$(docker run --rm --network "$NETWORK" --env-file "$ENV_FILE" -e WHERE="$WHERE" "$IMAGE" python -c '
import os
from dbtool import DbContext
with DbContext.from_url(os.environ["DATABASE_URL"]).connection().cursor() as cursor:
    cursor.execute(os.environ["WHERE"])
    print("at", *cursor.fetchone())' | grep '^at ') || fail "the loader cannot reach the database"
[ "$site" = "$loader" ] || fail "the site and the loader would use different databases"

# A refresh updates summaries of tables that only the first load creates.
if [ "$FIRST_LOAD" = no ]; then
    docker run --rm --network "$NETWORK" --env-file "$ENV_FILE" "$IMAGE" python -c '
import os, sys
from dbtool import DbContext
with DbContext.from_url(os.environ["DATABASE_URL"]).connection().cursor() as cursor:
    cursor.execute("SELECT to_regclass(%s)", ["chi_business_licenses"])
    sys.exit(cursor.fetchone()[0] is None)' ||
        fail "this database has never had its first load; use --first-load"
fi

files=$CORE
[ "$FIRST_LOAD" = no ] || files="$CORE $EXTRA"
[ ! -e "$DATA_DIR/$OPTIONAL" ] || files="$files $OPTIONAL"
# Read as the loader will: same user, same mount. A download that was cut off almost
# never ends with a newline. $1 and $file belong to that shell.
# shellcheck disable=SC2016,SC2086
run sh -c 'for file; do
    [ -s "data/$file" ] && head -c 1 "data/$file" > /dev/null &&
        [ -z "$(tail -c 1 "data/$file")" ] || { echo "  data/$file"; exit 1; }
done' check $files || fail "that file is missing, empty, cut off or not readable by the loader"

bytes=0
for file in $CORE; do
    bytes=$((bytes + $(wc -c < "$DATA_DIR/$file")))
done
# While the largest file loads, its text, its staged copy and the new table all
# exist at once, next to the tables built so far.
need_kb=$((bytes * 5 / 2 / 1024))
for place in "$(docker exec "$DB" df -Pk /var/lib/postgresql/data | awk 'NR == 2 { print $4 }')" \
    "$(df -Pk "$(docker info -f '{{.DockerRootDir}}')" | awk 'NR == 2 { print $4 }')"; do
    [ "$place" -gt "$need_kb" ] ||
        fail "needs about $((need_kb / 1048576)) GB free, found $((place / 1048576)) GB"
done

say "loading core data into $PROJECT"
run python dbtool.py builddb
if [ "$FIRST_LOAD" = yes ]; then
    say "loading tax sales, recorder documents and business links"
    run python scripts/load_supplemental_data.py --data-dir "data/$SUPPLEMENTAL"
    say "loading neighborhood indicators"
    run python scripts/load_source_expansion.py \
        --data-dir "data/$EXPANSION" --dataset ihs_indicators
else
    say "updating the tax sale, recorder and business summaries"
    run python scripts/load_supplemental_data.py --summaries-only
fi

say "checking that the site has data to serve"
docker exec "$(container api)" curl -fsS http://127.0.0.1:8000/api/health/data/
echo
say "done"
