#!/bin/sh
# Usage: infra/commit-module.sh <branch> <message> <paths...>
# Commits the paths on a feature branch, merges into main and pushes both (ADR-009).
set -e
branch="$1"; msg="$2"; shift 2
git checkout -q -b "$branch"
git add -- "$@"
git commit -q -m "$msg

Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>"
git checkout -q main
git merge -q --no-ff "$branch" -m "merge: $branch

Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>"
git push -q origin main "$branch"
git log --oneline -1
