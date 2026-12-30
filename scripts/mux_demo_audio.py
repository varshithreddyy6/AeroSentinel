#!/usr/bin/env python3
"""Align the demo's generated narration clips to recorded Playwright scene cues.

The muxed file is written as a candidate. The default WebM path avoids a
full H.264 re-encode and never replaces the canonical demo; promotion is a
separate, verified step.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import wave
from pathlib import Path

import imageio_ffmpeg

ROOT = Path(__file__).resolve().parent.parent
RECORDINGS = ROOT / "recordings"
DEFAULT_NARRATION = RECORDINGS / "narration_new"
DEFAULT_TIMELINE = RECORDINGS / "recording_timeline_new.json"
DEFAULT_VIDEO = RECORDINGS / "AeroSentinel_Demo_New_Candidate.webm"
DEFAULT_OUTPUT = RECORDINGS / "AeroSentinel_Demo_New_Candidate_With_Audio.webm"
SAMPLE_RATE = 48_000
SAMPLE_WIDTH = 2  # signed 16-bit PCM


def run(args: list[str], *, capture: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(args, check=True, text=capture, stdout=subprocess.PIPE if capture else None,
                          stderr=subprocess.PIPE if capture else None)


def decode_pcm(ffmpeg: str, audio_path: Path) -> bytes:
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(audio_path),
         "-f", "s16le", "-acodec", "pcm_s16le", "-ar", str(SAMPLE_RATE), "-ac", "1", "pipe:1"],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if not result.stdout:
        raise RuntimeError(f"Decoded empty narration clip: {audio_path}")
    return result.stdout


def probe_duration(ffmpeg: str, media: Path) -> float:
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", str(media), "-f", "null", "-"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    match = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", result.stderr)
    if not match:
        raise RuntimeError(f"Could not read duration for {media}")
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", type=Path, default=DEFAULT_VIDEO)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--narration-dir", type=Path, default=DEFAULT_NARRATION,
                        help="folder containing segments.json and processed/<cue>.mp3")
    parser.add_argument("--timeline", type=Path, default=DEFAULT_TIMELINE,
                        help="route-verified recording timeline JSON")
    parser.add_argument("--tail-ms", type=int, default=1500,
                        help="silent ending pad after the final spoken line")
    parser.add_argument("--speed", type=float, default=1.0,
                        help="uniform video/audio playback speed (1.0–1.12; both tracks stay synchronized)")
    parser.add_argument("--video-width", type=int, default=0,
                        help="optional output width for memory-limited re-encoding; 0 keeps source width")
    parser.add_argument("--prepare", action="store_true",
                        help="measure processed clips and create the recording manifest before capture")
    args = parser.parse_args()
    if not 1.0 <= args.speed <= 1.12:
        parser.error("--speed must be between 1.0 and 1.12")
    if args.video_width and args.video_width < 320:
        parser.error("--video-width must be at least 320, or 0 to keep the source width")

    def resolve_workspace_path(path: Path) -> Path:
        return path if path.is_absolute() else ROOT / path

    narration_dir = resolve_workspace_path(args.narration_dir)
    timeline_path = resolve_workspace_path(args.timeline)
    video_path = resolve_workspace_path(args.video)
    output_path = resolve_workspace_path(args.output)
    segments_path = narration_dir / "segments.json"
    processed_dir = narration_dir / "processed"
    manifest_path = narration_dir / "manifest.json"

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    if not segments_path.is_file():
        raise SystemExit(f"Missing narration segments: {segments_path}")
    source_segments = json.loads(segments_path.read_text(encoding="utf-8"))

    parts: list[dict] = []
    for source in source_segments:
        audio_path = processed_dir / f"{source['id']}.mp3"
        if not audio_path.is_file():
            raise SystemExit(f"Missing processed narration: {audio_path}")
        pcm = decode_pcm(ffmpeg, audio_path)
        if len(pcm) % SAMPLE_WIDTH:
            raise RuntimeError(f"Misaligned PCM sample data for {audio_path}")
        duration_ms = round(len(pcm) / (SAMPLE_RATE * SAMPLE_WIDTH) * 1000)
        parts.append({
            **source,
            "file": str(audio_path.relative_to(ROOT)),
            "duration_ms": duration_ms,
        })

    if args.prepare:
        manifest_path.write_text(json.dumps({
            "voice": "AI-generated masculine Indian English (en-IN), synthetic; not applicant-recorded",
            "sample_rate": SAMPLE_RATE,
            "segments": parts,
        }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Prepared narration manifest: {manifest_path}")
        print(f"Total speech: {sum(part['duration_ms'] for part in parts) / 1000:.2f}s across {len(parts)} clips")
        return

    if not timeline_path.is_file():
        raise SystemExit(f"Missing recording timeline: {timeline_path}")
    if not video_path.is_file():
        raise SystemExit(f"Missing candidate screen recording: {video_path}")

    timeline = json.loads(timeline_path.read_text(encoding="utf-8"))
    cues = timeline.get("scenes", [])
    if len(cues) != len(source_segments):
        raise SystemExit(f"Cue/voice segment mismatch: {len(cues)} cues vs {len(source_segments)} clips")
    if [cue["id"] for cue in cues] != [segment["id"] for segment in source_segments]:
        raise SystemExit("Scene cue order does not match the narration script")
    for part, cue in zip(parts, cues):
        part["start_ms"] = int(cue["start_ms"])

    manifest_path.write_text(json.dumps({
        "voice": "AI-generated masculine Indian English (en-IN), synthetic; not applicant-recorded",
        "sample_rate": SAMPLE_RATE,
        "source_video": str(video_path.relative_to(ROOT)),
        "timeline": str(timeline_path.relative_to(ROOT)),
        "uniform_playback_speed": args.speed,
        "segments": [
            {
                **part,
                "presentation_start_ms": round(part["start_ms"] / args.speed),
                "presentation_duration_ms": round(part["duration_ms"] / args.speed),
            }
            for part in parts
        ],
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    previous_end_ms = -1
    max_end_ms = 0
    for part in parts:
        if part["start_ms"] < previous_end_ms:
            raise SystemExit(
                f"Audio overlap: {part['id']} begins at {part['start_ms']}ms before prior clip ends at {previous_end_ms}ms"
            )
        previous_end_ms = part["start_ms"] + part["duration_ms"]
        max_end_ms = max(max_end_ms, previous_end_ms)

    total_samples = round((max_end_ms + args.tail_ms) * SAMPLE_RATE / 1000)
    aligned_wav = narration_dir / "aligned_voiceover.wav"
    with wave.open(str(aligned_wav), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(SAMPLE_WIDTH)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(b"\x00" * (total_samples * SAMPLE_WIDTH))

    # Fill each cue's exact sample range. Cues are validated not to overlap.
    with wave.open(str(aligned_wav), "rb") as wav:
        samples = bytearray(wav.readframes(total_samples))
    for part in parts:
        pcm = decode_pcm(ffmpeg, ROOT / part["file"])
        offset = round(part["start_ms"] * SAMPLE_RATE / 1000) * SAMPLE_WIDTH
        end = offset + len(pcm)
        if end > len(samples):
            raise RuntimeError(f"Audio buffer too short for {part['id']}")
        samples[offset:end] = pcm
    with wave.open(str(aligned_wav), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(SAMPLE_WIDTH)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(samples)
    # Release the full-cue PCM buffer before launching x264; the sandbox has a
    # modest memory ceiling and the encoded audio is already safely on disk.
    del samples

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fade_start = max(0.0, ((max_end_ms + args.tail_ms) / args.speed - 700) / 1000)
    audio_filters = []
    if args.speed > 1.0:
        audio_filters.append(f"atempo={args.speed:.6f}")
    audio_filters.append(f"afade=t=out:st={fade_start:.3f}:d=0.650")

    video_filters = []
    if args.video_width:
        video_filters.append(f"scale={args.video_width}:-2:flags=fast_bilinear")
    if args.speed > 1.0:
        video_filters.append(f"setpts=PTS/{args.speed:.6f}")
    needs_video_transcode = bool(video_filters)

    if output_path.suffix.lower() == ".webm":
        audio_args = ["-c:a", "libopus", "-b:a", "128k", "-ar", str(SAMPLE_RATE)]
        container_args: list[str] = []
        if not needs_video_transcode:
            # Preserve VP9 without re-encoding when speed and dimensions are unchanged.
            video_args = ["-c:v", "copy"]
        else:
            # WebM speed/size changes require a VP9 re-encode; realtime mode
            # keeps the local mux practical while retaining the source canvas.
            video_args = ["-vf", ",".join(video_filters), "-c:v", "libvpx-vp9",
                          "-deadline", "realtime", "-cpu-used", "5", "-row-mt", "1",
                          "-threads", "1", "-b:v", "0", "-crf", "33"]
    else:
        video_args = []
        if video_filters:
            video_args.extend(["-vf", ",".join(video_filters)])
        video_args.extend([
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
            "-threads", "1", "-pix_fmt", "yuv420p",
        ])
        audio_args = ["-c:a", "aac", "-b:a", "160k", "-ar", str(SAMPLE_RATE)]
        container_args = ["-movflags", "+faststart"]

    command = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(video_path), "-i", str(aligned_wav),
        "-map", "0:v:0", "-map", "1:a:0",
        *video_args,
        *audio_args,
        "-af", ",".join(audio_filters),
        "-metadata", "title=AeroSentinel Drone Security Analyst — narrated walkthrough",
        "-metadata", "comment=AI-generated synthetic masculine Indian English narration; review before promotion",
        "-metadata:s:a:0", "language=eng",
        "-metadata:s:a:0", "title=AI-generated voiceover (synthetic)",
        *container_args, "-shortest", str(output_path),
    ]
    subprocess.run(command, check=True)

    duration = probe_duration(ffmpeg, output_path)
    if not 420 <= duration <= 480:
        raise SystemExit(f"Candidate duration {duration:.2f}s is outside the requested 7–8 minutes")
    # Full decode verifies both muxed streams before this separate candidate
    # is reported complete; the canonical MP4 is never replaced automatically.
    subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(output_path),
         "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"],
        check=True,
    )
    print(f"Muxed candidate: {output_path}")
    print(f"Duration: {duration:.2f}s ({int(duration // 60)}:{duration % 60:05.2f})")
    print(f"Uniform audio/video playback speed: {args.speed:.3f}x")
    print(f"Narration cues: {len(parts)}; last voice ends at {max_end_ms / 1000:.3f}s before speed adjustment")
    print(f"Timeline: {timeline_path}")
    print(f"Manifest: {manifest_path}")


if __name__ == "__main__":
    main()
