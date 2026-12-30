#!/usr/bin/env bash
# Harbor runs this after the agent finishes. If the evidence is missing, verify.py
# exits without writing a reward, so the run counts as invalid instead of failed.
set -euo pipefail
python "$(dirname "$0")/verify.py"
