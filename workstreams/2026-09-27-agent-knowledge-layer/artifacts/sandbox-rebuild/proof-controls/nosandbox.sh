#!/usr/bin/env bash
ws="$1"; shift; cd "$ws" && exec "$@"
