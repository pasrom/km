#!/usr/bin/env bash
# PR #7's doc approved by its owner, only `reviewed_by` committed since; an uncommitted edit changes its body.
source "$(dirname "${BASH_SOURCE[0]}")/../lib/brain.sh"
approval_brain "$PWD" 0 1
