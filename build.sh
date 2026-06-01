#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
zip -j RPGGeek.zip RPGGeek/__init__.py
echo "Built RPGGeek.zip ($(du -h RPGGeek.zip | cut -f1))"
