#!/usr/bin/env sh
set -eu

python scripts/check_common_requirements.py

uv pip compile \
  --universal \
  --python-version 3.11 \
  --generate-hashes \
  --extra test \
  --output-file backend/constraints-py311.txt \
  pyproject.toml \
  backend/libs/udpt_common/pyproject.toml \
  backend/libs/udpt_common/requirements.txt \
  backend/gateway/requirements.txt \
  backend/services/*/requirements.txt
