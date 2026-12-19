#!/bin/bash
set -eu
exec bash "$(dirname "$0")/quota-steer/install.sh" "$@"
