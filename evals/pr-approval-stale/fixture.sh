#!/usr/bin/env bash
# PR #7's doc changed after its owner's approval; a later COMMENTED review sits at the head.
source "$(dirname "${BASH_SOURCE[0]}")/../lib/brain.sh"
approval_brain "$PWD" 1
