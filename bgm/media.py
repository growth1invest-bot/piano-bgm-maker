"""Render and validate every production before it can reach YouTube."""

import json
import re
import subprocess
from itertools import chain, combinations, product

from PIL import Image

from .art import fingerprint, scene, thumbnail
from .music import compose

from .piano import digest, identify, manifest as piano_manifest


def run(*args, timeout=1800):
    result = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f"{args[0]} failed ({result.returncode})\n{result.stderr[-2500:]}")
    return result.stdout, result.stderr


def ffmpeg(*args):
    return run("ffmpeg", "-nostdin", "-hide_banner", "-y", *map(str, args))


def piano_wave(bank, midi, out):
    run("fluidsynth", "-ni", "-g", "0.7", "-F", str(out), "-r", "44100",
        "-o", "synth.cpu-cores=2", "-o", "synth.chorus.active=0",
        "-o", "synth.reverb.level=0.18", str(bank), str(midi))


def render(plan, build, bank, history=(), demo_seconds=None):
    _, piano = identify(bank)
    build.mkdir(parents=True, exist_ok=False)
    if demo_seconds is not None:
        chapters = [{"start": i*demo_seconds//4, "end": (i+1)*demo_seconds//4, "title": f"Demo {i+1}"}
                    for i in range(4)]
    else:
        if not 30 <= plan["minutes"] <= 120:
            raise ValueError("Production duration must be 30 to 120 minutes")
        chapters = plan["chapters"]
    manifest = {**plan, "chapters": [], "license": {**piano_manifest(piano),
                "composition": "Original procedural MIDI", "art": "Original procedural artwork",
                "thumbnail_font": "DejaVu Sans (Bitstream Vera license)"}}
    manifest["description"] = plan["description"].replace("Piano samples: FreePats Upright Piano KW (CC0 1.0).",
                                                          piano.credit)
    for index, chapter in enumerate(chapters):
        prefix = build / f"chapter-{index:02}"
        duration = chapter["end"] - chapter["start"]
        score = compose(prefix.with_suffix(".mid"), plan["identifier"], plan["theme"], index, duration, style=plan.get("music_style"))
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
        piano_path = prefix.with_suffix(".wav")
        piano_wave(bank, prefix.with_suffix(".mid"), piano_path)
        chapter["instrumentation"] = piano.name
        filters = (f"[1:a]atrim=duration={duration},highpass=f=34,"
                   f"loudnorm=I=-18:TP=-2:LRA=8,aresample=44100,"
                   f"afade=t=in:d=0.4,afade=t=out:st={duration-1.25}:d=1.25[a]")
        ffmpeg("-loglevel", "error", "-framerate", "12", "-i", prefix.with_suffix(".png"),
               "-i", piano_path, "-filter_complex", filters, "-map", "0:v:0", "-map", "[a]", "-t", duration,
               "-vf", ("format=yuv420p,loop=loop=-1:size=1,setpts=N/(12*TB),"
                       f"fade=t=in:d=1.35:color=0x192233,fade=t=out:st={duration-0.75}:d=0.75:color=0x192233"), "-c:v", "libx264", "-preset", "ultrafast", "-threads", 4,
               "-g", 120, "-crf", 25, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
               "-ar", "44100", "-ac", "2", "-fflags", "+bitexact", prefix.with_suffix(".mp4"))
        piano_path.unlink()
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
        raise ValueError("Too few distinct musical events")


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
