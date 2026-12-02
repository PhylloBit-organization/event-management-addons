#!/usr/bin/env bash
# Rebuild the demo database of the manuals and take every screenshot.
# Run from the repository root, inside WSL/Linux, with "docker compose up -d".
set -euo pipefail
DB=${DB:-pts_manual}
docker compose exec -T db dropdb -U odoo --if-exists --force "$DB"
docker compose run --rm -T odoo odoo -d "$DB" \
    -i payroll_timesheet,sale_project_single_project,sale_management \
    --without-demo=all --load-language=es_ES --stop-after-init --no-http
docker compose run --rm -T odoo odoo shell -d "$DB" --no-http --log-level=warn \
    < tools/manuals/seed_manual.py
docker compose restart odoo
sleep 10
docker build -q -t odoo-manual-shots tools/manuals
docker run --rm --network host -v "$PWD":/repo -w /repo odoo-manual-shots \
    python3 tools/manuals/shoot.py --db "$DB" "$@"
