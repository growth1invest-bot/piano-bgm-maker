"""Non-uploaded, matched-loudness review renders for the owner."""

import argparse
import html
import json
import re
import time
from pathlib import Path

from .media import ffmpeg, piano_wave, run
from .music import STYLES, compose
from .piano import digest, identify, manifest

SEED = "5am-v2-listening"
LABELS = dict(zip(STYLES, ("A", "B", "C")))


def loudnorm_json(wav, seconds):
    _, log = ffmpeg("-nostats", "-i", wav, "-af",
                    f"highpass=f=34,atrim=duration={seconds},loudnorm=I=-18:TP=-2:LRA=9:print_format=json",
                    "-f", "null", "-")
    return json.loads(log[log.rindex("{"):log.rindex("}")+1])


def encode(wav, out, seconds, credit):
    measured = loudnorm_json(wav, seconds)
    suffix = ":".join(
        f"measured_{key}={measured['input_'+key.lower()]}" for key in ("I", "TP", "LRA", "thresh")
    )
    filters = (f"highpass=f=34,atrim=duration={seconds},"
               f"loudnorm=I=-18:TP=-2:LRA=9:{suffix}:offset={measured['target_offset']}:linear=true,"
               f"aresample=44100,afade=t=in:d=0.35,afade=t=out:st={seconds-1.8}:d=1.8")
    ffmpeg("-loglevel", "error", "-i", wav, "-af", filters, "-c:a", "libmp3lame", "-b:a", "160k",
           "-metadata", f"comment={credit}", "-metadata", "artist=5AM STUDIO", out)


def analyze(mp3, seconds):
    out, _ = run("ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(mp3))
    details = json.loads(out)
    stream = details["streams"][0]
    duration = float(details["format"]["duration"])
    _, log = ffmpeg("-nostats", "-xerror", "-i", mp3, "-af",
                    "silencedetect=n=-53dB:d=2.25,ebur128=peak=true", "-f", "null", "-")
    summary = log.rsplit("Summary:", 1)[-1]
    metrics = {}
    for key, pattern in (("lufs", r"I:\s+([\d.-]+) LUFS"),
                         ("true_peak", r"Peak:\s+([\d.-]+) dBFS"), ("lra", r"LRA:\s+([\d.-]+) LU")):
        match = re.search(pattern, summary)
        if not match:
            raise ValueError(f"Missing {key} measurement")
        metrics[key] = float(match[1])
    # Exclude the fade-in/out from level comparisons. The decoder is still checked end to end.
    momentary = [float(value) for t, value in re.findall(r"t:\s*([\d.]+).*?M:\s*([\d.-]+)", log)
                 if 2 < float(t) < seconds-2 and float(value) > -50]
    if not momentary:
        raise ValueError("No music activity")
    metrics["momentary_p95"] = sorted(momentary)[int(0.95*(len(momentary)-1))]
    defects = (abs(duration-seconds) > 0.12 or stream["codec_name"] != "mp3" or stream["channels"] != 2
               or abs(metrics["lufs"]+18) > 0.45 or metrics["true_peak"] > -1.2 or metrics["lra"] > 8
               or "silence_start:" in log)
    return {**metrics, "seconds": duration, "passed": not defects, "sha256": digest(mp3)}


def make_previews(out, paths, style=None, minutes=None):
    out.mkdir(parents=True, exist_ok=False)
    clips = []
    seconds = 60*minutes if minutes else 90
    banks = [(*identify(path), path) for path in paths]
    expected = {"kawai", "yamaha"}
    if not style and (len(banks) != 2 or {key for key, *_ in banks} != expected):
        raise ValueError("Comparison requires both pinned instruments")
    for arrangement in (style,) if style else STYLES:
        midi = out/f"{LABELS[arrangement]}-score.mid"
        score = compose(midi, SEED if not minutes else f"{SEED}/long", "focus", 0, seconds, style=arrangement)
        for key, piano, bank in banks:
            name = f"{LABELS[arrangement]}-{key}"
            mp3 = out/f"{name}.mp3"
            wav = out/f"{name}.wav"
            started = time.monotonic()
            piano_wave(bank, midi, wav)
            encode(wav, mp3, seconds, piano.credit)
            wav.unlink()
            clips.append({"file": mp3.name, "label": LABELS[arrangement], "piano": key, "style": arrangement,
                          "midi_sha256": score["score_sha256"], "score": score,
                          "license": manifest(piano), "audio": analyze(mp3, seconds),
                          "render_seconds": round(time.monotonic()-started, 2)})
    finalists = []
    for arrangement in dict.fromkeys(clip["style"] for clip in clips):
        group = [c for c in clips if c["style"] == arrangement and c["audio"]["passed"]]
        if group:
            finalists.append(min(group, key=lambda c: (c["audio"]["momentary_p95"],
                                                       abs(c["audio"]["lufs"]+18),
                                                       c["audio"]["true_peak"]))["file"])
    data = {"target_lufs": -18, "selection": "Audio QA pass, then lower momentary p95 per arrangement.",
            "finalists": finalists, "clips": clips}
    (out/"manifest.json").write_text(json.dumps(data, indent=2, ensure_ascii=False)+"\n")
    if not finalists:
        raise ValueError("No preview passed audio quality checks")
    return data



def write_player(out, data):
    names = {"ambient": "旋律なしの分散和音", "lyrical": "控えめな旋律", "jazz": "穏やかなスロージャズ"}
    cards = []
    for clip in data["clips"]:
        filename = clip["file"]
        if filename not in data["finalists"]:
            continue
        file = html.escape(filename, quote=True)
        description = html.escape(clip["license"]["credit"])
        piano = html.escape(clip["license"]["name"])
        cards.append(f"""
        <section>
          <h2>{clip['label']}　{names[clip['style']]}</h2>
          <p>{piano}</p>
          <audio controls preload="none" src="{file}" aria-label="{clip['label']} 試聴"></audio>
          <details><summary>音源クレジット・ダウンロード</summary>
            <p>{description}</p><a href="{file}" download>MP3を保存</a>
          </details>
        </section>""")
    (out/"index.html").write_text("""<!doctype html>
<html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>5AM STUDIO | ピアノ試聴</title>
<style>
:root{color-scheme:dark;background:#181c21;color:#f5efe3;font:100%/1.55 system-ui,sans-serif}
body{margin:auto;max-width:36rem;padding:1.4rem}h1{font-size:1.55rem;color:#ffdbab}
h2{font-size:1.125rem;margin:.2rem 0}section{background:#252b32;border:1px solid #515963;
border-radius:12px;padding:1rem;margin:1rem 0}audio{width:100%;margin:.3rem 0;color-scheme:light}
a{color:#ffdbab}summary{cursor:pointer}details{font-size:.85rem}p{margin:.5rem 0}
</style>
<h1>5AM STUDIO　ピアノ試聴</h1>
<p>音量を変えず、普段の作業中にお聴きください。返信は A・B・C または「全部不合格」だけで構いません。</p>
"""+''.join(cards)+"""
<script>
const players=document.querySelectorAll('audio');
for(const player of players) player.addEventListener('play', () => {
  for(const other of players) if(other!==player) other.pause();
});
</script>
</html>
""", encoding="utf-8")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("banks", type=Path, nargs="+")
    parser.add_argument("--style", choices=STYLES)
    parser.add_argument("--minutes", type=int, choices=(30,))
    args = parser.parse_args()
    if args.minutes and (not args.style or len(args.banks) != 1):
        parser.error("A long review requires the selected style and exactly one piano")
    data = make_previews(args.output, args.banks, args.style, args.minutes)
    write_player(args.output, data)
    print(json.dumps({"finalists": data["finalists"], "audio": {c["file"]: c["audio"]
                                                               for c in data["clips"]}}, indent=2))


if __name__ == "__main__":
    main()
