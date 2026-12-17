#!/usr/bin/env bash
# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Run on the trusted Compose host while traffic is frozen, without shell tracing.
set +x
set -euo pipefail

stop() {
    printf 'STOP %s\n' "$1" >&2
    exit 1
}

expected=${1:-}
[[ "$expected" == off || "$expected" == required ]] || stop expected_mode
[[ "${SSO_MAIL_REVIEW:-}" == "$expected" ]] || stop mail_review
port=${PROXY_PORT:-80}
[[ "$port" =~ ^[0-9]+$ ]] || stop proxy_port

# Check one instance of each service and detect restarts during collection.
snapshot() {
    local service id
    for service in api worker beat-worker live proxy; do
        id=$(docker compose ps --all -q "$service") || return 1
        [[ "$id" =~ ^[0-9a-f]+$ ]] || return 1
        docker inspect --format '{{.Id}} {{.State.StartedAt}} {{.State.Status}}' "$id" || return 1
    done
}

read_field() {
    local value
    value=$(docker compose exec -T "$1" printenv "$2") || stop "$1-$2"
    [[ -n "$value" && "$value" != *$'\n'* ]] || stop "$1-$2"
    printf '%s' "$value"
}

before=$(snapshot) || stop services
evidence=()
for service in api worker beat-worker live proxy; do
    observed=$(read_field "$service" SSO_MODE)
    configured=$(read_field "$service" SSO_EXPECTED_MODE)
    [[ "$observed" == "$expected" && "$configured" == "$expected" ]] || stop "$service-mode"
    if [[ "$service" != beat-worker ]]; then
        evidence+=(-e "SSO_${service^^}_MODE=$observed")
    fi
done
if [[ "$expected" == required ]]; then
    web=$(read_field live WEB_URL)
    cookie=$(read_field live SESSION_COOKIE_NAME)
    evidence+=(-e "SSO_LIVE_WEB_URL=$web" -e "SSO_LIVE_SESSION_COOKIE_NAME=$cookie")
fi

bucket=$(read_field proxy BUCKET_NAME)
[[ "$bucket" =~ ^[a-z0-9][a-z0-9.-]*$ ]] || stop bucket
for path in /spaces /api/public/ "/$bucket/sso-probe-missing"; do
    status=$(docker compose exec -T proxy curl -q --noproxy '*' --max-time 5 -sS -o /dev/null \
        -w '%{http_code}:%header{cache-control}' "http://127.0.0.1:$port$path") || stop proxy_probe
    if [[ "$expected" == required ]]; then
        [[ "$status" == "403:private, no-store" ]] || stop proxy_required
    elif [[ "$path" == /spaces ]]; then
        [[ "$status" == 301:* ]] || stop proxy_redirect
    elif [[ "$path" == "/$bucket/"* ]]; then
        [[ "$status" =~ ^(403|404): && "$status" != "403:private, no-store" ]] || stop proxy_bucket
    else
        [[ "$status" =~ ^[234][0-9][0-9]: && "$status" != "403:private, no-store" ]] || stop proxy_public
    fi
done

docker compose exec -T "${evidence[@]}" -e "SSO_MAIL_REVIEW=$SSO_MAIL_REVIEW" api \
    python manage.py sso_preflight --expected-mode "$expected"
after=$(snapshot) || stop services
[[ "$before" == "$after" ]] || stop services_changed
printf 'PASS %s\n' "$expected"
