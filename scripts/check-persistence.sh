#!/bin/sh
set -eu

docker compose exec -T app python -m pigeon.verify
docker compose down
docker compose up -d --wait
docker compose exec -T app python -m pigeon.verify --read-only
