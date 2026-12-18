#!/bin/sh
set -eu

project_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
out_dir="$project_dir/deploy/out"
image="likolens-api:0.5.0"
seed_file="/tmp/demo-device.env"
seed=false
check=false

for argument in "$@"; do
    case "$argument" in
        --seed) seed=true ;;
        --check) check=true ;;
        *) echo "Usage: $0 [--seed] [--check]" >&2; exit 2 ;;
    esac
done

step() {
    printf '==> %s\n' "$1"
}

env_value() {
    value=$(grep -E "^$1=" "$project_dir/.env" | head -n 1 | cut -d= -f2-)
    printf '%s' "${value:-$2}"
}

cd "$project_dir"

step "Checking Docker"
docker compose version

step "Building application image"
docker build --tag "$image" .

step "Preparing .env"
docker run --rm --user "$(id -u):$(id -g)" --volume "$project_dir:/work" "$image" \
    python -m scripts.init_env /work/.env.example /work/.env

step "Starting services"
docker compose up --detach --wait

step "Reloading broker certificates, passwords and bridge"
docker compose restart mosquitto
docker compose up --detach --wait

mkdir -p "$out_dir"
if [ "$seed" = true ]; then
    step "Loading demo data"
    docker compose exec -T api python -m scripts.seed --device-env "$seed_file"
    docker compose cp "api:$seed_file" "$out_dir/demo-device.env" 2>/dev/null || true
    docker compose exec -T api rm -f "$seed_file"
fi

step "Exporting broker CA"
docker compose cp mosquitto:/mosquitto/certs/ca.crt "$out_dir/mqtt-ca.crt"
docker compose cp proxy:/data/caddy/pki/authorities/local/root.crt "$out_dir/https-root.crt" 2>/dev/null || true

if [ "$check" = true ]; then
    step "Checking the deployment"
    python="$project_dir/.venv/bin/python"
    [ -x "$python" ] || python=python3
    "$python" -m scripts.smoke_test
fi

host=$(env_value PUBLIC_HOST localhost)
https_port=$(env_value HTTPS_PORT 443)
mqtts_port=$(env_value MQTTS_PORT 8883)
suffix=""
[ "$https_port" = "443" ] || suffix=":$https_port"

printf '\nLikoLens is running\n'
printf '  API documentation: https://%s%s/docs\n' "$host" "$suffix"
printf '  MQTT over TLS:     %s:%s\n' "$host" "$mqtts_port"
printf '  Certificates:      %s\n' "$out_dir"
