#!/usr/bin/env bash
# PR #7's doc approved by its owner; only `reviewed_by` changed since. The approval comes only as a saved copy.
source "$(dirname "${BASH_SOURCE[0]}")/../lib/brain.sh"
approval_brain "$PWD" 0
