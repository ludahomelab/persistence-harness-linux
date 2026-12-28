#!/bin/sh
# Sets up Persistence Harness on a Debian 13 machine of its own (docs/SETUP-PROXMOX.md):
#     sudo ./install.sh
set -eu
cd "$(dirname "$0")"
[ "$(id -u)" = 0 ] || { echo "Run this as root: sudo ./install.sh" >&2; exit 1; }
command -v python3 >/dev/null || { apt-get update -q; apt-get install -y -q --no-install-recommends python3; }
exec /usr/bin/python3 -B linux/install.py "$@"
