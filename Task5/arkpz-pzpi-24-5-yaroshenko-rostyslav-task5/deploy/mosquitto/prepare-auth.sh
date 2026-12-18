#!/bin/sh
set -eu

: "${MQTT_GATEWAY_USERNAME:?MQTT_GATEWAY_USERNAME is not set}"
: "${MQTT_GATEWAY_PASSWORD:?MQTT_GATEWAY_PASSWORD is not set}"

umask 077
auth_dir=/mosquitto/auth
cert_dir=/mosquitto/certs

rm -f "$auth_dir/passwd"
touch "$auth_dir/passwd"
mosquitto_passwd -b "$auth_dir/passwd" "$MQTT_GATEWAY_USERNAME" "$MQTT_GATEWAY_PASSWORD"
cp /deploy/acl "$auth_dir/acl"
chown -R mosquitto:mosquitto "$auth_dir"
chmod 0700 "$auth_dir"
chmod 0600 "$auth_dir/passwd" "$auth_dir/acl"

chown mosquitto:mosquitto "$cert_dir/server.key" "$cert_dir/server.crt" "$cert_dir/ca.crt"
chmod 0600 "$cert_dir/server.key"
chmod 0644 "$cert_dir/server.crt" "$cert_dir/ca.crt"
