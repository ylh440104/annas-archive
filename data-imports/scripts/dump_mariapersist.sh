#!/bin/bash

set -Eeuxo pipefail

sleep 120 # Wait a bit so we can run this in parallel with the other dump scripts without getting too much of a CPU spike.

# Run this script by running: docker exec -it aa-data-import--web /scripts/dump_mariapersist.sh
# Feel free to comment out steps in order to retry failed parts of this script, when necessary.
# Dump scripts are idempotent, and can be rerun without losing too much work.

# Make core dumps and other debug output to go to /temp-dir.
cd /temp-dir

rm -rf /exports/mariapersist
mkdir /exports/mariapersist
cd /exports/mariapersist
mydumper \
  --threads 16 \
  --tables-list mariapersist.mariapersist_comments,mariapersist.mariapersist_downloads_hourly_by_md5,mariapersist.mariapersist_list_entries,mariapersist.mariapersist_lists,mariapersist.mariapersist_md5_report,mariapersist.mariapersist_reactions \
  --defaults-extra-file /app/data-imports/scripts/dump_mariadb_and_mariapersist_mydumper.cnf \
  --exit-if-broken-table-found \
  --tz-utc \
  --host ${MARIAPERSIST_HOST:-mariapersist} \
  --port ${MARIAPERSIST_PORT:-3333} \
  --user ${MARIAPERSIST_USER:-mariapersist} \
  --password ${MARIAPERSIST_PASSWORD:-password} \
  --database ${MARIAPERSIST_DATABASE:-mariapersist} \
  --compress gzip \
  --verbose 3 \
  --long-query-guard 999999 \
  --long-query-retries 3 \
  --sync-thread-lock-mode NO_LOCK \
  --compress-protocol \
  --order-by-primary \
  --format CSV \
  --include-header \
  --rows 50000000 \
  --build-empty-files \
  --outputdir /exports/mariapersist

# Not as acutely necessary to verify gzip integrity here (compared to elasticdump scripts), but might as well.
time parallel --jobs 16 --halt now,fail=1 'bash -o pipefail -c "echo -n {}: ; zcat {} | wc -l"' ::: *.gz
