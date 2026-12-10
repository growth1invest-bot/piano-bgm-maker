#!/usr/bin/env bash
set -euo pipefail
directory="$1"
mkdir -p "$directory"
archive="$directory/kw.7z"
curl -fLsS --proto '=https' --proto-redir '=https' --retry 3 --max-time 90 \
  'https://freepats.zenvoid.org/Piano/UprightPianoKW/UprightPianoKW-SF2-20220221.7z' -o "$archive"
printf '%s  %s\n' '17c084c6e4205233dc49b34e4bc44a9b2d7c7a2c02b04729ecda77079b07c826' "$archive" | sha256sum -c -
7z e -y "-o$directory" "$archive" 'UprightPianoKW-SF2-20220221/UprightPianoKW-20220221.sf2'
