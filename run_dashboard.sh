#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

set -euo pipefail
cd "$(dirname "$0")"
exec python -m streamlit run src/dashboard/app.py "$@"
