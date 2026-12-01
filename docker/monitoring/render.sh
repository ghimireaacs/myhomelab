#!/usr/bin/env bash
# Render prometheus.yml from its template with the machines in .env, then (re)start the stack.
# NODE_HOSTS="name=ip:role ..." gives node-exporter targets (port 9100) with host and role labels;
# CADVISOR_HOSTS="name ..." picks which of them also run cAdvisor (port 8080).
set -euo pipefail
cd "$(dirname "$0")"
set -a; . ./.env; set +a
declare -A ip_of
NODE_STATIC=""
for entry in $NODE_HOSTS; do
  name=${entry%%=*}; rest=${entry#*=}; ip=${rest%%:*}; role=${rest#*:}
  ip_of[$name]=$ip
  NODE_STATIC+="      - targets: [\"$ip:9100\"]"$'\n'"        labels: {host: \"$name\", role: \"$role\"}"$'\n'
done
CADVISOR_STATIC=""
for name in $CADVISOR_HOSTS; do
  [[ -n ${ip_of[$name]:-} ]] || { echo "CADVISOR_HOSTS: $name is not in NODE_HOSTS" >&2; exit 1; }
  CADVISOR_STATIC+="      - targets: [\"${ip_of[$name]}:8080\"]"$'\n'"        labels: {host: \"$name\"}"$'\n'
done
export NODE_STATIC="${NODE_STATIC%$'\n'}" CADVISOR_STATIC="${CADVISOR_STATIC%$'\n'}"
envsubst '${NODE_STATIC} ${CADVISOR_STATIC} ${OPNSENSE_IP}' \
  < prometheus/prometheus.yml.tmpl > prometheus/prometheus.yml
[[ "${1:-}" == "--render-only" ]] && exit 0
docker compose up -d "$@"
