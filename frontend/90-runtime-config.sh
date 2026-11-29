#!/bin/sh
set -eu

json_string() {
  escaped=$(printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' -e 's/</\\u003c/g')
  printf '"%s"' "$escaped"
}

auth_mode=${UDPT_AUTH_MODE:-${VITE_AUTH_MODE:-demo}}
authority=${OIDC_AUTHORITY:-${VITE_OIDC_AUTHORITY:-}}
client_id=${OIDC_CLIENT_ID:-${VITE_OIDC_CLIENT_ID:-}}
redirect_uri=${OIDC_REDIRECT_URI:-${VITE_OIDC_REDIRECT_URI:-}}
scope=${OIDC_SCOPE:-${VITE_OIDC_SCOPE:-openid profile email}}

printf 'window.__UDPT_CONFIG__ = {authMode:%s,oidcAuthority:%s,oidcClientId:%s,oidcRedirectUri:%s,oidcScope:%s};\n' \
  "$(json_string "$auth_mode")" \
  "$(json_string "$authority")" \
  "$(json_string "$client_id")" \
  "$(json_string "$redirect_uri")" \
  "$(json_string "$scope")" \
  > /usr/share/nginx/html/runtime-config.js
