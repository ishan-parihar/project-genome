#!/usr/bin/env bash
# Tier 4.1 — what does each consumer see when the single real tree is mid-edit?
set -u
DEV=/home/ishanp/Documents/github/my-projects/project-genome
MARK='// mid-edit probe 2026-11-22'
echo "=== BEFORE ==="
for p in "$DEV/scripts/genome" ~/.agents/skills/project-genome/scripts/genome ~/.local/bin/genome; do
  printf "  %-52s " "${p/#$HOME/~}"
  grep -qF "$MARK" "$p" 2>/dev/null && echo "SEES EDIT" || echo "clean"
done
echo
echo "=== apply an uncommitted edit to the single real tree ==="
echo "$MARK" >> "$DEV/scripts/genome"
for p in "$DEV/scripts/genome" ~/.agents/skills/project-genome/scripts/genome ~/.local/bin/genome; do
  printf "  %-52s " "${p/#$HOME/~}"
  grep -qF "$MARK" "$p" 2>/dev/null && echo "SEES EDIT" || echo "clean"
done
echo
echo "=== does the CLI still run mid-edit? ==="
genome --version 2>&1 | head -1
echo
echo "=== revert ==="
sed -i "/$MARK/d" "$DEV/scripts/genome"
grep -qF "$MARK" "$DEV/scripts/genome" && echo "  REVERT FAILED" || echo "  reverted clean"
