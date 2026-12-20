#!/bin/sh
# Writes /config.js from CLIENT_API_URL and CLIENT_SOCKET_URL when the client container starts (owner C4).
# The same image then works on any computer: only .env changes, no rebuild (REQ-79). The client reads the values
# through window.__CONFIG__ (client/src/app/config.ts).
set -eu

: "${CLIENT_API_URL:?CLIENT_API_URL is required, e.g. http://192.168.1.10:5000/api}"
: "${CLIENT_SOCKET_URL:?CLIENT_SOCKET_URL is required, e.g. http://192.168.1.10:5000}"

for url in "$CLIENT_API_URL" "$CLIENT_SOCKET_URL"; do
  case "$url" in
    http://* | https://*) ;;
    *)
      echo "CLIENT_API_URL and CLIENT_SOCKET_URL must start with http:// or https://" >&2
      exit 1
      ;;
  esac
done

newline='
'
case "$CLIENT_API_URL$CLIENT_SOCKET_URL" in
  *\'* | *\\* | *"<"* | *">"* | *"$newline"*)
    echo "CLIENT_API_URL and CLIENT_SOCKET_URL must be plain URLs" >&2
    exit 1
    ;;
esac

CONFIG_JS_PATH="${CONFIG_JS_PATH:-/usr/share/nginx/html/config.js}"
cat > "$CONFIG_JS_PATH" <<CONFIG
// Generated at container start from CLIENT_API_URL and CLIENT_SOCKET_URL. Do not edit.
window.__CONFIG__ = {
  API_URL: '${CLIENT_API_URL}',
  SOCKET_URL: '${CLIENT_SOCKET_URL}',
};
CONFIG
echo "config.js: API_URL=${CLIENT_API_URL} SOCKET_URL=${CLIENT_SOCKET_URL}"
