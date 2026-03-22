#!/bin/bash

set -Eeuxo pipefail

sleep 120 # Wait a bit so we can run this in parallel with the other dump scripts without getting too much of a CPU spike.

# Run this script by running: docker exec -it aa-data-import--web /scripts/dump_mariadb.sh
# Feel free to comment out steps in order to retry failed parts of this script, when necessary.
# Dump scripts are idempotent, and can be rerun without losing too much work.

# Make core dumps and other debug output to go to /temp-dir.
cd /temp-dir

rm -rf /exports/mariadb
mkdir /exports/mariadb
cd /exports/mariadb
mydumper \
  --threads 16 \
  --omit-from-file /app/data-imports/scripts/dump_mariadb_omit_tables.txt \
  --defaults-extra-file /app/data-imports/scripts/dump_mariadb_and_mariapersist_mydumper.cnf \
  --exit-if-broken-table-found \
  --tz-utc \
  --host ${MARIADB_HOST:-mariadb} \
  --user allthethings \
  --password password \
  --database allthethings \
  --compress gzip \
  --verbose 3 \
  --long-query-guard 999999 \
  --sync-thread-lock-mode NO_LOCK \
  --compress-protocol \
  --order-by-primary \
  --format CSV \
  --include-header \
  --rows 50000000 \
  --build-empty-files \
  --outputdir /exports/mariadb

mydumper \
  --tables-list allthethings.annas_archive_meta__aacid__zhizhen_records \
  --threads 1 \
  --defaults-extra-file /app/data-imports/scripts/dump_mariadb_and_mariapersist_mydumper.cnf \
  --exit-if-broken-table-found \
  --tz-utc \
  --host ${MARIADB_HOST:-mariadb} \
  --user allthethings \
  --password password \
  --database allthethings \
  --compress gzip \
  --verbose 3 \
  --long-query-guard 999999 \
  --sync-thread-lock-mode NO_LOCK \
  --compress-protocol \
  --order-by-primary \
  --format CSV \
  --include-header \
  --rows 50000000 \
  --build-empty-files \
  --outputdir /exports/mariadb/annas_archive_meta__aacid__zhizhen_records

mydumper \
  --tables-list allthethings.annas_archive_meta__aacid__worldcat \
  --threads 1 \
  --defaults-extra-file /app/data-imports/scripts/dump_mariadb_and_mariapersist_mydumper.cnf \
  --exit-if-broken-table-found \
  --tz-utc \
  --host ${MARIADB_HOST:-mariadb} \
  --user allthethings \
  --password password \
  --database allthethings \
  --compress gzip \
  --verbose 3 \
  --long-query-guard 999999 \
  --sync-thread-lock-mode NO_LOCK \
  --compress-protocol \
  --order-by-primary \
  --format CSV \
  --include-header \
  --rows 50000000 \
  --build-empty-files \
  --outputdir /exports/mariadb/annas_archive_meta__aacid__worldcat

# Not as acutely necessary to verify gzip integrity here (compared to elasticdump scripts), but might as well.
time parallel --jobs 16 --halt now,fail=1 'bash -o pipefail -c "echo -n {}: ; zcat {} | wc -l"' ::: *.gz
