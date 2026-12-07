"""Fit Taiwan Mandarin speech to a bilingual edit manifest."""

import argparse
import json
import math
import os
from array import array
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import wave

import openai_voice


RATE = 16_000
PEAK_LIMIT = 23_197  # -3 dBFS
ACTIVE_LEVEL = 58  # -55 dBFS, for trimming generated silence
DEFAULT_VOICE = "Microsoft Hanhan"
ROLE_VOICES = {
    "britt": "Microsoft Yating",
    "huang": "Microsoft Zhiwei",
    "chair": "Microsoft Zhiwei",
}

SYNTHESIZE_PS = r"""
param([Parameter(Mandatory=$true)][string]$ItemsFile)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]
$null = [Windows.Media.SpeechSynthesis.SpeechSynthesisStream, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1
} | Select-Object -First 1).MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
$voices = @{}
foreach ($voice in [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices) {
    if ($voice.Language -eq 'zh-TW') {
        $voices[$voice.DisplayName] = $voice
    }
}
$items = ConvertFrom-Json -InputObject ([IO.File]::ReadAllText($ItemsFile))
$synth = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::new()
try {
    foreach ($item in $items) {
        if (!$voices.ContainsKey($item.voice)) {
            throw "Taiwan Mandarin voice '$($item.voice)' is unavailable. Installed zh-TW voices: $($voices.Keys -join ', ')."
        }
        $synth.Voice = $voices[$item.voice]
        $operation = $synth.SynthesizeTextToStreamAsync($item.text)
        $audio = $asTask.Invoke($null, @($operation)).GetAwaiter().GetResult()
        try {
            $inputStream = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($audio)
            try {
                $destination = [IO.File]::Open($item.path, [IO.FileMode]::CreateNew)
                try { $inputStream.CopyTo($destination) } finally { $destination.Dispose() }
            } finally { $inputStream.Dispose() }
        } finally { $audio.Dispose() }
    }
} finally {
    $synth.Dispose()
}
"""


def seconds(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number of seconds.")
    return value


def speech_speed(value, label):
    speed = seconds(value, label)
    if not 0.25 <= speed <= 1.5:
        raise ValueError(f"{label} must be between 0.25 and 1.5.")
    return float(speed)


def load_edit(edit_path, synthesis_dir, backend="windows"):
    plan = json.loads(edit_path.read_text(encoding="utf-8-sig"))
    if not isinstance(plan, dict):
        raise ValueError("The edit manifest must be a JSON object.")
    start = seconds(plan.get("source_start"), "source_start")
    end = seconds(plan.get("source_end"), "source_end")
    frame_count = round((end - start) * RATE)
    base_tempo = seconds(plan.get("dub_tempo", 1.0), "dub_tempo")
    if not 1.0 <= base_tempo <= 1.5:
        raise ValueError("dub_tempo must be between 1.0 and 1.5.")
    if start < 0 or not 0 < frame_count <= (2**32 - 44) // 2:
        raise ValueError("The source time range must be positive and fit one PCM WAV.")
    voice_field = "openai_voices" if backend == "openai" else "voices"
    overrides = plan.get(voice_field, {})
    if not isinstance(overrides, dict) or any(
        not isinstance(voice, str) or not voice.strip() for voice in overrides.values()
    ):
        raise ValueError(f"{voice_field} must map speaker names to voice names.")
    default_voice = openai_voice.DEFAULT_VOICE if backend == "openai" else DEFAULT_VOICE
    role_voices = openai_voice.ROLE_VOICES if backend == "openai" else ROLE_VOICES
    roles = role_voices | overrides
    default_speed = 1.0
    role_tones = {}
    if backend == "openai":
        default_speed = speech_speed(plan.get("openai_speed", 1.0), "openai_speed")
        role_tones = plan.get("openai_tones", {})
        if not isinstance(role_tones, dict) or any(not isinstance(tone, str) for tone in role_tones.values()):
            raise ValueError("openai_tones must map speakers to text delivery instructions.")
    raw_cues = plan.get("cues")
    if not isinstance(raw_cues, list) or not raw_cues:
        raise ValueError("cues must be a nonempty array.")
    cues = []
    end_of_previous = 0
    for number, cue in enumerate(raw_cues, 1):
        if not isinstance(cue, dict):
            raise ValueError(f"Cue {number} must be an object.")
        begin = round(seconds(cue.get("start"), f"Cue {number} start") * RATE)
        finish = round(seconds(cue.get("end"), f"Cue {number} end") * RATE)
        if not end_of_previous <= begin < finish <= frame_count:
            raise ValueError(f"Cue {number} must be ordered, nonoverlapping and inside the edit duration.")
        end_of_previous = finish
        spoken = cue.get("dub", cue.get("zh"))
        speaker = cue.get("speaker", "")
        if not isinstance(spoken, str) or not isinstance(speaker, str):
            raise ValueError(f"Cue {number} requires text in zh or dub and a text speaker label if supplied.")
        spoken = " ".join(spoken.replace(r"\N", " ").split())
        options = {}
        if backend == "openai":
            speed = speech_speed(cue.get("openai_speed", default_speed), f"Cue {number} openai_speed")
            tone = cue.get("openai_tone", role_tones.get(speaker, ""))
            if not isinstance(tone, str):
                raise ValueError(f"Cue {number} openai_tone must contain text.")
            options.update(speed=speed, tone=" ".join(tone.split()))
        cues.append({
            "cue": number, "begin": begin, "finish": finish, "speaker": speaker,
            "text": spoken, "voice": roles.get(speaker, default_voice), "base_tempo": base_tempo,
            **options,
            "path": str(synthesis_dir / f"{number:05}.wav"),
        })
    if not any(cue["text"] for cue in cues):
        raise ValueError("No Mandarin dialogue to synthesize.")
    return frame_count, cues


def synthesize(cues, directory):
    powershell = shutil.which("powershell.exe")
    if not powershell:
        raise OSError("Windows PowerShell is required for local Windows Speech Synthesis.")
    script = directory / "synthesize.ps1"
    items = directory / "speech.json"
    script.write_text(SYNTHESIZE_PS, encoding="utf-8-sig")
    items.write_text(json.dumps([cue for cue in cues if cue["text"]], ensure_ascii=False), encoding="utf-8")
    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-File", str(script), str(items)],
        capture_output=True, encoding="utf-8", errors="replace", timeout=900,
    )
    if result.returncode:
        raise RuntimeError(f"Windows Speech Synthesis failed:\n{result.stderr.strip()}")


def load_speech(path):
    with wave.open(path, "rb") as source:
        if (source.getnchannels(), source.getsampwidth(), source.getframerate()) != (1, 2, RATE):
            raise ValueError(f"Expected 16 kHz mono signed PCM from the speech backend: {path}.")
        samples = array("h", source.readframes(source.getnframes()))
    first = next((index for index, sample in enumerate(samples) if abs(sample) >= ACTIVE_LEVEL), None)
    if first is None:
        raise ValueError(f"The speech backend returned silent audio: {path}.")
    last = next(index for index, sample in enumerate(reversed(samples)) if abs(sample) >= ACTIVE_LEVEL)
    return samples[max(0, first - RATE // 20):len(samples) - max(0, last - RATE * 7 // 100)]


def change_tempo(ffmpeg, samples, tempo):
    result = subprocess.run(
        [ffmpeg, "-v", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1",
         "-i", "pipe:0", "-af", f"atempo={tempo:.6f}", "-f", "s16le", "pipe:1"],
        input=samples.tobytes(), capture_output=True, timeout=30,
    )
    if result.returncode:
        raise RuntimeError(f"FFmpeg could not change speech tempo: {result.stderr.decode(errors='replace').strip()}")
    fitted = array("h", result.stdout)
    if not fitted:
        raise RuntimeError("FFmpeg returned empty speech.")
    return fitted


def speech_at_target_level(samples):
    peak = max(map(abs, samples))
    rms = math.sqrt(sum(sample * sample for sample in samples) / len(samples))
    # Match voice level, cap gain on quiet voices and preserve peak headroom.
    gain = min(2.0, PEAK_LIMIT / peak, 2603 / rms)
    return array("h", (round(sample * gain) for sample in samples)).tobytes()


def fit_cue(ffmpeg, cue, max_tempo):
    slots = cue["finish"] - cue["begin"]
    timing = {
        "cue": cue["cue"], "speaker": cue["speaker"], "voice": cue["voice"],
        "start": cue["begin"] / RATE, "end": cue["finish"] / RATE,
        "slot_seconds": slots / RATE,
    }
    if not cue["text"]:
        return b"", dict(timing, status="SILENT")
    if "generation" in cue:
        timing["generation"] = cue["generation"]
    speech = load_speech(cue["path"])
    needed = len(speech) / slots
    baseline = cue.get("base_tempo", 1.0)
    tempo = min(max_tempo, max(baseline, needed * 1.015 if needed > 1 else 1.0))
    fitted = speech if tempo == 1 else change_tempo(ffmpeg, speech, tempo)
    if len(fitted) > slots and 1 < tempo < max_tempo:
        tempo = max_tempo
        fitted = change_tempo(ffmpeg, speech, tempo)
    status = "PASS" if len(fitted) <= slots else "FAIL"
    timing.update(status=status, natural_seconds=len(speech) / RATE, tempo=round(tempo, 5),
                  minimum_estimated_tempo=round(needed, 5), fitted_seconds=len(fitted) / RATE)
    if status == "FAIL":
        return b"", dict(timing, text=cue["text"])
    return speech_at_target_level(fitted), timing


def write_silence(output, frames):
    block = bytes(2 * RATE)
    while frames >= RATE:
        output.writeframesraw(block)
        frames -= RATE
    output.writeframesraw(block[:frames * 2])


def normalize(ffmpeg, staged, normalized, frame_count):
    result = subprocess.run(
        [ffmpeg, "-v", "error", "-nostdin", "-i", str(staged),
         "-af", "loudnorm=I=-17:TP=-2:LRA=7", "-ar", str(RATE), "-ac", "1",
         "-c:a", "pcm_s16le", str(normalized)],
        capture_output=True, encoding="utf-8", errors="replace", timeout=900,
    )
    if result.returncode:
        raise RuntimeError(f"FFmpeg could not normalize the dub: {result.stderr.strip()}")
    with wave.open(str(normalized), "rb") as audio:
        if audio.getnframes() != frame_count:
            raise RuntimeError("Loudness normalization changed the synchronized track length.")


def save_staged(path, staged, overwrite):
    if overwrite:
        staged.replace(path)
    elif os.name == "nt":
        staged.rename(path)  # On Windows this fails if another writer created the target.
    else:
        os.link(staged, path)  # Publish without clobbering an existing path.


def make_dub(args):
    if args.backend == "windows" and sys.platform != "win32":
        raise OSError("This local speech backend requires Windows.")
    if args.cache_dir is not None and args.backend != "openai":
        raise ValueError("--cache-dir is only available with --backend openai.")
    if not 1.0 <= args.max_tempo <= 1.5:
        raise ValueError("--max-tempo must be between 1.0 and 1.5.")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise OSError("FFmpeg is required on PATH for voice fitting.")
    output = args.output.resolve()
    report = args.report.resolve() if args.report else None
    if output.suffix.lower() != ".wav" or (report and report.suffix.lower() != ".json"):
        raise ValueError("--output must end in .wav and --report in .json.")
    for path in (output, report):
        if path and (path == args.edit.resolve() or (path.exists() and not args.overwrite)):
            raise FileExistsError(f"Refusing to overwrite {path}. Use --overwrite only for generated outputs.")
    output.parent.mkdir(parents=True, exist_ok=True)
    timeline = []
    with TemporaryDirectory(prefix=".dub-", dir=output.parent) as temp:
        temp = Path(temp)
        frame_count, cues = load_edit(args.edit, temp, args.backend)
        if cues[0]["base_tempo"] > args.max_tempo:
            raise ValueError("dub_tempo cannot exceed --max-tempo.")
        if args.backend == "openai":
            openai_voice.synthesize(cues, ffmpeg, RATE, args.cache_dir)
            provider = {"backend": "OpenAI Realtime (zh-TW)", "model": openai_voice.MODEL}
        else:
            synthesize(cues, temp)
            provider = {"backend": "Windows Speech Synthesis (zh-TW)"}
        staged = temp / "render.wav"
        with wave.open(str(staged), "wb") as result:
            result.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            cursor = 0
            for cue in cues:
                payload, timing = fit_cue(ffmpeg, cue, args.max_tempo)
                timeline.append(timing)
                write_silence(result, cue["begin"] - cursor)
                result.writeframesraw(payload)
                cursor = cue["begin"] + len(payload) // 2
            write_silence(result, frame_count - cursor)
        failures = [entry for entry in timeline if entry["status"] == "FAIL"]
        normalized = temp / "normalized.wav"
        if not failures:
            normalize(ffmpeg, staged, normalized, frame_count)
        summary = {
            "status": "FAIL" if failures else "PASS",
            **provider, "sample_rate": RATE,
            "duration_seconds": frame_count / RATE, "max_tempo": args.max_tempo,
            "loudness_target_lufs": -17 if not failures else None,
            "true_peak_target_dbtp": -2 if not failures else None,
            "failed_cues": [entry["cue"] for entry in failures], "cues": timeline,
        }
        # A successful report confirms that this run published its WAV.
        if not failures:
            save_staged(output, normalized, args.overwrite)
        if report:
            report.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(prefix=".dub-qa-", dir=report.parent) as report_temp:
                staged_report = Path(report_temp) / "report.json"
                staged_report.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                save_staged(report, staged_report, args.overwrite)
        if failures:
            descriptions = [
                f'{cue["cue"]} ({cue["natural_seconds"]:.2f}s speech / {cue["slot_seconds"]:.2f}s slot)'
                for cue in failures
            ]
            raise ValueError(f'Spoken text exceeds the allowed tempo at cues {", ".join(descriptions)}. Shorten dub text or revise timing.')
    return {name: value for name, value in summary.items() if name != "cues"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edit", required=True, type=Path, help="Bilingual edit manifest (JSON).")
    parser.add_argument("--output", required=True, type=Path, help="Output WAV.")
    parser.add_argument("--report", type=Path, help="Optional per-cue timing report (JSON).")
    parser.add_argument("--backend", choices=("windows", "openai"), default="windows",
                        help="Voice provider (default: windows for existing commands).")
    parser.add_argument("--cache-dir", type=Path,
                        help="Local OpenAI speech cache to resume without regenerating completed cues.")
    parser.add_argument("--max-tempo", type=float, default=1.30, help="Max allowed speech speed-up (default 1.30).")
    parser.add_argument("--overwrite", action="store_true", help="Replace existing generated WAV or timing report.")
    args = parser.parse_args()
    try:
        summary = make_dub(args)
    except (OSError, RuntimeError, ValueError, wave.Error, subprocess.TimeoutExpired) as error:
        print(f"make_dub: {error}", file=sys.stderr)
        return 1
    print(json.dumps(summary, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
