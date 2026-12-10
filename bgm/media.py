"""Render and validate every production before it can reach YouTube."""

import hashlib
import json
import re
import subprocess
import wave
from itertools import chain, combinations, product

import mido
import numpy as np
from PIL import Image

from .art import fingerprint, scene, thumbnail
from .music import compose

BANK_URL = "https://freepats.zenvoid.org/Piano/UprightPianoKW/UprightPianoKW-SF2-20220221.7z"
BANK_ARCHIVE_SHA256 = "17c084c6e4205233dc49b34e4bc44a9b2d7c7a2c02b04729ecda77079b07c826"
BANK_SHA256 = "d9f5157720963671906727ca2e12b3293fd822c831bb0de477dd1c5f3ad37108"
BANK_LICENSE = "https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html#UprightKW"


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def run(*args, timeout=1800):
    result = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f"{args[0]} failed ({result.returncode})\n{result.stderr[-2500:]}")
    return result.stdout, result.stderr


def ffmpeg(*args):
    return run("ffmpeg", "-nostdin", "-hide_banner", "-y", *map(str, args))


def layer(mid, path, seconds, theme):
    """Optional original electric-key layer. All oscillator samples are synthesized."""
    rate = 22050
    buffer = np.zeros(seconds * rate, dtype=np.float32)
    clock = 0.0
    for message in mido.MidiFile(mid):
        clock += message.time
        if message.type != "note_on" or message.channel != 1 or not message.velocity:
            continue
        start = round(clock*rate)
        count = min(round(rate*1.1), len(buffer)-start)
        if count <= 0:
            continue
        t = np.arange(count)/rate
        phase = 2*np.pi*440 * 2**((message.note-69)/12)*t
        envelope = np.minimum(t/0.024, 1)*np.exp(-t*5)*np.minimum((count/rate-t)/0.08, 1)
        signal = np.sin(phase) + (0.18 if theme == "lofi" else 0.07)*np.sin(phase*2.01)
        buffer[start:start+count] += 0.065*(message.velocity/80)*envelope*signal
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        out.writeframes(np.rint(np.clip(buffer, -1, 1)*32767).astype("<i2").tobytes())


def render(plan, build, bank, history=(), demo_seconds=None):
    if digest(bank) != BANK_SHA256:
        raise ValueError("SoundFont does not match the audited CC0 asset")
    build.mkdir(parents=True, exist_ok=False)
    if demo_seconds is not None:
        chapters = [{"start": i*demo_seconds//4, "end": (i+1)*demo_seconds//4, "title": f"Demo {i+1}"}
                    for i in range(4)]
    else:
        if not 30 <= plan["minutes"] <= 120:
            raise ValueError("Production duration must be 30 to 120 minutes")
        chapters = plan["chapters"]
    manifest = {**plan, "chapters": [], "license": {"soundfont": BANK_LICENSE, "spdx": "CC0-1.0",
                "sha256": BANK_SHA256, "archive_sha256": BANK_ARCHIVE_SHA256,
                "composition": "Original procedural MIDI", "layers": "Original additive synthesis",
                "art": "Original procedural artwork", "thumbnail_font": "DejaVu Sans (Bitstream Vera license)"}}
    for index, chapter in enumerate(chapters):
        prefix = build / f"chapter-{index:02}"
        duration = chapter["end"] - chapter["start"]
        score = compose(prefix.with_suffix(".mid"), plan["identifier"], plan["theme"], index, duration)
        image = scene(plan["identifier"], index, plan["motif"], (plan["palette"]+index//2)%6)
        visual, pixels = fingerprint(image)
        score.update({**chapter, "visual": visual, "pixels": pixels})
        manifest["chapters"].append(score)
        image.save(prefix.with_suffix(".png"))
        if index == 0:
            thumbnail(image, plan["thumbnail_label"], plan["minutes"], build/"thumbnail.jpg")

    check_similarity(manifest["chapters"], history)
    for index, chapter in enumerate(manifest["chapters"]):
        prefix = build / f"chapter-{index:02}"
        duration = chapter["end"] - chapter["start"]
        piano = prefix.with_suffix(".wav")
        run("fluidsynth", "-ni", "-g", "0.9", "-F", str(piano), "-r", "44100",
            "-o", "synth.cpu-cores=2", str(bank), str(prefix.with_suffix(".mid")))
        audio_inputs = ["-i", piano]
        instrument = "upright piano"
        if plan["theme"] == "lofi" or (plan["theme"] == "morning" and index % 3 == 1):
            harmony = prefix.with_suffix(".keys.wav")
            layer(prefix.with_suffix(".mid"), harmony, duration, plan["theme"])
            audio_inputs += ["-i", harmony]
            instrument += " and synthesized electric keys"
            filters = "[1:a][2:a]amix=inputs=2:duration=first:normalize=0,"
        else:
            filters = "[1:a]"
        chapter["instrumentation"] = instrument
        filters += (f"atrim=duration={duration},highpass=f=38,"
                    f"loudnorm=I=-17:TP=-2:LRA=8,aresample=44100,"
                    f"afade=t=in:d=0.4,afade=t=out:st={duration-1.25}:d=1.25[a]")
        ffmpeg("-loglevel", "error", "-framerate", "12", "-i", prefix.with_suffix(".png"),
               *audio_inputs, "-filter_complex", filters, "-map", "0:v:0", "-map", "[a]", "-t", duration,
               "-vf", ("format=yuv420p,loop=loop=-1:size=1,setpts=N/(12*TB),"
                       f"fade=t=in:d=1.35:color=0x192233,fade=t=out:st={duration-0.75}:d=0.75:color=0x192233"), "-c:v", "libx264", "-preset", "ultrafast", "-threads", 4,
               "-g", 120, "-crf", 25, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
               "-ar", "44100", "-ac", "2", "-fflags", "+bitexact", prefix.with_suffix(".mp4"))
        piano.unlink()
        prefix.with_suffix(".keys.wav").unlink(missing_ok=True)
    concat = build/"chapters.txt"
    concat.write_text("".join(f"file 'chapter-{i:02}.mp4'\n" for i in range(len(chapters))))
    output = build/"video.mp4"
    ffmpeg("-loglevel", "error", "-f", "concat", "-safe", "1", "-i", concat, "-c", "copy",
           "-movflags", "+faststart", output)
    manifest["quality"] = validate(output, build/"thumbnail.jpg", chapters[-1]["end"], chapters)
    manifest["video_sha256"] = digest(output)
    (build/"manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+"\n")
    return manifest


def check_similarity(chapters, history):
    archived = [chapter for record in history for chapter in record.get("chapters", [])]
    for first, second in chain(combinations(chapters, 2), product(chapters, archived)):
        a, b = set(first["fingerprint"]), set(second["fingerprint"])
        if first["score_sha256"] == second["score_sha256"] or (a and b and len(a & b)/min(len(a), len(b)) > 0.65):
            raise ValueError("Duplicate or near-duplicate composition")
        if first["pixels"] == second["pixels"]:
            raise ValueError("Duplicate scene")
    for record in history:
        previous = record.get("chapters", [])
        if previous and (int(chapters[0]["visual"], 16) ^ int(previous[0]["visual"], 16)).bit_count() < 11:
            raise ValueError("Opening image is too similar to an earlier video")
    if any(not c["notes"] or len(c["fingerprint"]) < 5 for c in chapters):
        raise ValueError("Too few distinct melodic phrases")


def validate(video, thumb, expected, chapters):
    stdout, _ = run("ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(video))
    probe = json.loads(stdout)
    visuals = [s for s in probe["streams"] if s["codec_type"] == "video"]
    audio = [s for s in probe["streams"] if s["codec_type"] == "audio"]
    if (len(visuals) != 1 or len(audio) != 1 or visuals[0]["codec_name"] != "h264"
            or (visuals[0]["width"], visuals[0]["height"]) != (1920, 1080)
            or audio[0]["codec_name"] != "aac" or audio[0]["channels"] != 2
            or int(audio[0]["sample_rate"]) != 44100):
        raise ValueError("Unexpected video or audio format")
    duration = float(probe["format"]["duration"])
    if abs(duration-expected) > 1 or any(abs(float(s["duration"])-expected) > 1 for s in (*visuals, *audio)):
        raise ValueError("Duration or A/V sync check failed")
    with Image.open(thumb) as image:
        if image.format != "JPEG" or image.size != (1280, 720) or thumb.stat().st_size >= 2_000_000:
            raise ValueError("Invalid YouTube thumbnail")
        image.verify()
    for chapter in chapters:
        when = (chapter["start"]+chapter["end"])/2
        progress, log = ffmpeg("-xerror", "-nostats", "-progress", "pipe:1", "-ss", when,
                               "-i", video, "-an", "-frames:v", "1",
                               "-vf", "blackframe=amount=98:threshold=32", "-f", "null", "-")
        frames = re.findall(r"^frame=(\d+)$", progress, re.MULTILINE)
        if "pblack:" in log or not frames or int(frames[-1]) != 1:
            raise ValueError("Black or undecodable chapter image")
    _, logs = ffmpeg("-xerror", "-threads", "4", "-i", video,
                     "-vf", "blackdetect=d=0.5:pix_th=0.1:pic_th=0.98",
                     "-af", "silencedetect=n=-52dB:d=2.5,ebur128=peak=true", "-f", "null", "-")
    if "black_start:" in logs:
        raise ValueError("Unexpected black interval")
    summary = logs.rsplit("Summary:", 1)[-1]
    loudness = re.search(r"I:\s+(-?[0-9.]+) LUFS", summary)
    peak = re.search(r"Peak:\s+(-?[0-9.]+) dBFS", summary)
    if not loudness or not peak or not -22 <= float(loudness[1]) <= -13 or float(peak[1]) > -0.8:
        raise ValueError("Unexpected loudness or true peak")
    if "silence_start:" in logs:
        raise ValueError("Unexpected silence of 2.5 seconds or more")
    return {"passed": True, "duration": duration, "lufs": float(loudness[1]),
            "true_peak_dbfs": float(peak[1]), "size_bytes": video.stat().st_size}
