#!/usr/bin/env python3
"""Generate a small, synthetic dataset, never overwrite existing files."""
import json
import math
import os
import shutil
import struct
import subprocess
import tempfile
import wave
from datetime import datetime, timezone, timedelta
from pathlib import Path
from xml.sax.saxutils import quoteattr

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "fixtures"
RATE = 48000
DATE = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)


def run(*args):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-n",
                    *map(str, args)], check=True)


def signal(path):
    # Non-repeating tone/chirp and transient pattern, deterministic for sync tests.
    samples = bytearray()
    for i in range(18 * RATE):
        t = i / RATE
        envelope = 0.30 + 0.22 * math.sin(2 * math.pi * 0.37 * t)
        pulse = 0.28 * math.exp(-((t % 1.37) / 0.016) ** 2) * math.sin(2 * math.pi * 1750 * t)
        s = envelope * math.sin(2 * math.pi * (220*t + 1.8*t*t)) + 0.18 * math.sin(2*math.pi*(337*t + 3.2*t*t)) + pulse
        samples.extend(struct.pack("<h", max(-32768,min(32767,round(s * 28000)))))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(samples)


def generate(stage):
    records = []
    for folder in ["camera", "camera_other", "audio", "screens", "converted", "xml", "errors"]:
        (stage / folder).mkdir()

    def add(rel, label, kind, expected, **extra):
        records.append(dict(path=rel, label=label, kind=kind, expected=expected, **extra))

    wav = stage / "audio/DJI_0001.WAV"
    raw = stage / "signal.wav"
    signal(raw)
    dji_time = DATE + timedelta(hours=6)
    run("-i", raw, "-c:a", "pcm_s16le", "-write_bext", "1",
        "-metadata", "origination_date=2026-12-15", "-metadata", "origination_time=16:00:00", wav)
    os.utime(wav, (dji_time.timestamp(), dji_time.timestamp()))
    add("audio/DJI_0001.WAV", "DJI · durchgehende Tonspur", "Audio", {"audio": True, "video": False, "duration": 18, "sample_rate": 48000},
        source_time=dji_time.isoformat(), note="Synthetischer Geräteversatz +6h; keine reale DJI-Datei.")
    for i, offset in enumerate([1, 6, 11], 1):
        rel = f"camera/IMG_{i:04d}.MOV"
        start = DATE + timedelta(seconds=offset)
        run("-f", "lavfi", "-i", f"testsrc2=size=480x270:rate=25,drawbox=x={i*65}:y=25:w=70:h=44:color=white:t=fill",
            "-ss", offset, "-i", raw, "-t", 3, "-c:v", "libx264", "-threads", 1,
            "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k",
            "-metadata", f"creation_time={start.isoformat()}", stage / rel)
        add(rel, f"Kamera · IMG_{i:04d}.MOV", "Video + Audio", {"video": True, "audio": True, "duration": 3, "width": 480, "height": 270, "fps": "25/1"},
            source_time=start.isoformat(), sync_reference="audio/DJI_0001.WAV", expected_offset_seconds=offset)
    # A same-name video from a different session and unrelated signal.
    rel = "camera_other/IMG_0001.MOV"
    run("-f", "lavfi", "-i", "color=c=0x9d3e56:s=480x270:r=25",
        "-f", "lavfi", "-i", "sine=frequency=900:sample_rate=48000", "-t", 3,
        "-c:v", "libx264", "-threads", 1, "-pix_fmt", "yuv420p", "-c:a", "aac",
        "-metadata", "creation_time=2026-12-12T10:00:00Z", stage / rel)
    add(rel, "Anderes IMG_0001.MOV (Namenskollision)", "Video + Audio", {"video": True, "audio": True, "duration": 3, "width": 480}, note="Nicht identisch mit camera/IMG_0001.MOV, keine erwartete Zuordnung.")
    rel = "screens/screen_recording.mp4"
    run("-f", "lavfi", "-i", "color=c=0x233d5b:s=640x360:r=25,drawbox=x=12:y=12:w=616:h=28:color=white:t=fill,drawbox=x=12:y=54:w=148:h=294:color=gray:t=fill,drawbox=x=178:y=54:w=450:h=294:color=0x6daaa2:t=fill",
        "-ss", 6, "-i", raw, "-t", 3, "-c:v", "libx264", "-threads", 1,
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-metadata", "creation_time=2026-12-15T10:00:06Z", stage / rel)
    add(rel, "Screen Recording · simuliert", "Video + Audio", {"video": True, "audio": True, "duration": 3, "width": 640}, sync_reference="audio/DJI_0001.WAV", expected_offset_seconds=6)
    rel = "converted/IMG_0001.mp4"
    run("-i", stage / "camera/IMG_0001.MOV", "-map_metadata", "-1", "-vf", "scale=320:180",
        "-c:v", "libx264", "-threads", 1, "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", stage / rel)
    add(rel, "Konvertiertes IMG_0001.mp4", "Video + Audio", {"video": True, "audio": True, "duration": 3, "width": 320},
        source_variant_of="camera/IMG_0001.MOV", sync_reference="audio/DJI_0001.WAV", expected_offset_seconds=1,
        note="Container-Metadaten entfernt; Audio bleibt erhalten.")
    rel = "errors/no_audio.mov"
    run("-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25", "-t", 2,
        "-c:v", "libx264", "-threads", 1, "-pix_fmt", "yuv420p", "-an", stage / rel)
    add(rel, "Video ohne Ton", "Video", {"video": True, "audio": False, "duration": 2})
    rel = "errors/damaged.mp4"
    (stage / rel).write_bytes(b"synthetic invalid media fixture\n")
    add(rel, "Defekte Datei (Negativtest)", "invalid", {"error": True})
    # Minimal synthetic XML for the later parser; deliberately not claimed as FCP-validated.
    rel = "xml/old_project.fcpxml"
    uri = "file:///Volumes/Editing-DNA-Test/camera/IMG_0001.MOV"
    (stage / rel).write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n'
        '<fcpxml version="1.8"><resources><format id="r1" name="Synthetic" frameDuration="1/25s" width="480" height="270"/>'
        '<asset id="r2" name="IMG_0001.MOV" src='+quoteattr(uri)+' start="0s" duration="3s" hasVideo="1" hasAudio="1" format="r1"/>'
        '</resources><library><event name="Fixture"><project name="Old project"><sequence format="r1" duration="2s">'
        '<spine><asset-clip name="IMG_0001.MOV" ref="r2" offset="0s" start="1s" duration="2s"/></spine>'
        '</sequence></project></event></library></fcpxml>\n', encoding="utf-8")
    add(rel, "Altes Projekt · synthetische FCPXML 1.8", "xml", {"xml_version": "1.8", "duration": 2},
        note="Nur Parser-Testmaterial, kein echter FCP-Export; Absichtlich nicht erreichbarer synthetischer Medienpfad für späteren Relink-Test. In Final Cut nicht validiert.")
    raw.unlink()
    manifest = {"schema": 1, "synthetic": True, "device_time_offset_hours": 6, "files": records}
    (stage / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")


def main():
    if OUT.exists():
        raise SystemExit("fixtures/ existiert bereits. Es wird nichts überschrieben. Bei Bedarf umbenennen und erneut starten.")
    if not shutil.which("ffmpeg"):
        raise SystemExit("FFmpeg fehlt. Siehe README.md.")
    stage = Path(tempfile.mkdtemp(prefix=".fixtures-", dir=ROOT))
    try:
        generate(stage)
        if OUT.exists():
            raise SystemExit("fixtures/ existiert bereits.")
        stage.rename(OUT)
        print(f"Testmaterial erstellt: {OUT}")
    finally:
        if stage.exists():
            shutil.rmtree(stage)


if __name__ == "__main__":
    main()
