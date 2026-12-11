#!/usr/bin/env bash
set -euo pipefail
directory="$1"
piano="${2:-kawai}"
mkdir -p "$directory"
case "$piano" in
  kawai)
    archive="$directory/kw.7z"
    curl -fLsS --proto '=https' --proto-redir '=https' --retry 3 --max-time 90 \
      'https://freepats.zenvoid.org/Piano/UprightPianoKW/UprightPianoKW-SF2-20220221.7z' -o "$archive"
    printf '%s  %s\n' '17c084c6e4205233dc49b34e4bc44a9b2d7c7a2c02b04729ecda77079b07c826' "$archive" | sha256sum -c -
    7z e -y "-o$directory" "$archive" 'UprightPianoKW-SF2-20220221/UprightPianoKW-20220221.sf2'
    ;;
  yamaha)
    archive="$directory/salamander.tar.xz"
    curl -fLsS --proto '=https' --proto-redir '=https' --retry 3 --max-time 300 \
      'https://freepats.zenvoid.org/Piano/SalamanderGrandPiano/SalamanderGrandPiano-SF2-V3+20200602.tar.xz' -o "$archive"
    printf '%s  %s\n' '15edb061d7ba60d58332f72dba8f8ce40988048cc703f935e6320f37d650e213' "$archive" | sha256sum -c -
    tar -xJOf "$archive" 'SalamanderGrandPiano-SF2-V3+20200602/SalamanderGrandPiano-V3+20200602.sf2' \
      > "$directory/SalamanderGrandPiano-V3+20200602.sf2"
    printf '%s  %s\n' '712d0e681efbe5203a8014e9b3e84168f1908c82f2f6fb13bd2c77d6d72c70b7' "$directory/SalamanderGrandPiano-V3+20200602.sf2" | sha256sum -c -
    ;;
  *) echo 'Unknown piano' >&2; exit 2 ;;
esac
