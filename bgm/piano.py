"""Pinned acoustic piano assets and their required credits."""

import hashlib
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Piano:
    name: str
    url: str
    archive_sha256: str
    sha256: str
    source: str
    spdx: str
    license_url: str
    credit: str


PIANOS = {
    "kawai": Piano(
        "Kawai Upright KW",
        "https://freepats.zenvoid.org/Piano/UprightPianoKW/UprightPianoKW-SF2-20220221.7z",
        "17c084c6e4205233dc49b34e4bc44a9b2d7c7a2c02b04729ecda77079b07c826",
        "d9f5157720963671906727ca2e12b3293fd822c831bb0de477dd1c5f3ad37108",
        "https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html#UprightKW",
        "CC0-1.0", "https://creativecommons.org/publicdomain/zero/1.0/",
        "Piano samples: FreePats Upright Piano KW, CC0 1.0.",
    ),
    "yamaha": Piano(
        "Yamaha C5 Salamander",
        "https://freepats.zenvoid.org/Piano/SalamanderGrandPiano/SalamanderGrandPiano-SF2-V3+20200602.tar.xz",
        "15edb061d7ba60d58332f72dba8f8ce40988048cc703f935e6320f37d650e213",
        "712d0e681efbe5203a8014e9b3e84168f1908c82f2f6fb13bd2c77d6d72c70b7",
        "https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html#SalamanderGrandPiano",
        "CC-BY-3.0", "https://creativecommons.org/licenses/by/3.0/",
        "Piano samples: Salamander Grand Piano (Yamaha C5), by Alexander Holm; FreePats SF2 conversion "
        "by Roberto, V3+20200602. Source: "
        "https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html#SalamanderGrandPiano "
        "| CC BY 3.0: https://creativecommons.org/licenses/by/3.0/ "
        "| Changes: rendered from original MIDI, trimmed/faded, normalized and encoded.",
    ),
}


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def identify(path):
    actual = digest(path)
    for key, piano in PIANOS.items():
        if actual == piano.sha256:
            return key, piano
    raise ValueError("Piano SoundFont failed its audited hash check")


def manifest(piano):
    return asdict(piano)
