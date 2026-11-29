#!/usr/bin/env bash
set -euo pipefail

ios_dir="$(cd "$(dirname "$0")/.." && pwd)"
probe_dir="$(mktemp -d)"
trap 'rm -rf "$probe_dir"' EXIT

xcrun swiftc -parse-as-library -module-cache-path "$probe_dir/modules" \
  "$ios_dir"/Sources/Core/*.swift "$ios_dir/Tools/CheckWeatherBackend.swift" \
  -o "$probe_dir/check-weather-backend"
"$probe_dir/check-weather-backend" "$@"
