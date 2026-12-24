"""Produce OpenAI-compatible multimodal content without forwarding source filenames."""

import base64
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

IMAGE = {".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".webp": "webp", ".gif": "gif"}
AUDIO = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus"}
VIDEO = {
    ".mp4": "mp4",
    ".mov": "quicktime",
    ".webm": "webm",
    ".mkv": "x-matroska",
    ".avi": "x-msvideo",
}


def b64(data):
    return base64.b64encode(data).decode("ascii")


def image(data, ext):
    return {
        "type": "image_url",
        "image_url": {"url": f"data:image/{IMAGE[ext]};base64,{b64(data)}"},
    }


def audio(data, ext):
    return {"type": "input_audio", "input_audio": {"format": ext[1:], "data": b64(data)}}


def ffmpeg():
    exe = shutil.which("ffmpeg")
    if not exe:
        try:
            import imageio_ffmpeg

            exe = imageio_ffmpeg.get_ffmpeg_exe()
        except (ImportError, RuntimeError):
            raise ValueError("Install imageio-ffmpeg or ffmpeg for conversion") from None
    return exe


def convert(file, out, flags):
    cmd = [
        ffmpeg(),
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-protocol_whitelist",
        "file,pipe",
        "-i",
        str(file),
        "-map_metadata",
        "-1",
        *flags,
        str(out),
    ]
    p = subprocess.run(cmd, capture_output=True, check=False)
    if p.returncode:
        raise ValueError("Media conversion failed. Check streams and chosen media mode.")


def pcm_audio(file):
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp) / "sound.wav"
        convert(file, dst, ["-map", "0:a:0", "-c:a", "pcm_s16le"])
        return audio(dst.read_bytes(), ".wav")


def archive_parts(file):
    """Read members in directory order. Never extract an untrusted member name."""
    with zipfile.ZipFile(file) as z:
        members = [
            i
            for i in z.infolist()
            if not i.is_dir()
            and "__MACOSX" not in Path(i.filename).parts
            and Path(i.filename).name != ".DS_Store"
        ]
        if not 1 <= len(members) <= 256 or sum(i.file_size for i in members) > 256 * 1024**2:
            raise ValueError("Unsupported archive size or empty archive")
        for item in members:
            ext = Path(item.filename).suffix.lower()
            if item.flag_bits & 1 or not item.file_size:
                raise ValueError("Encrypted or empty media inside a ZIP")
            if ext in IMAGE:
                yield image(z.read(item), ext), "image"
            elif ext in {".mp3", ".wav"}:
                yield audio(z.read(item), ext), ext[1:]
            elif ext in AUDIO:
                with tempfile.TemporaryDirectory() as tmp:
                    src = Path(tmp) / ("clip" + ext)
                    src.write_bytes(z.read(item))
                    yield pcm_audio(src), f"{ext[1:]} to wav"
            else:
                raise ValueError(
                    "ZIPs must contain only images or audio. Use a native harness for other files."
                )


def prepare(root, q, video="video_url", fps=1.0):
    parts = [{"type": "text", "text": q["prompt"]}]
    changes = []
    for n, rel in enumerate(q["media"], 1):
        file = root / rel
        ext = file.suffix.lower()
        if ext in IMAGE:
            parts.append(image(file.read_bytes(), ext))
        elif ext == ".zip":
            formats = []
            for block, kind in archive_parts(file):
                parts.append(block)
                formats.append(kind)
            if all(fmt == "image" for fmt in formats):
                changes.append(f"{n}: zip -> {len(formats)} images, archive order")
            else:
                changes.append(
                    f"{n}: zip -> {len(formats)} items in archive order ({', '.join(formats)})"
                )
        elif ext in {".mp3", ".wav"}:
            parts.append(audio(file.read_bytes(), ext))
        elif ext in AUDIO:
            parts.append(pcm_audio(file))
            changes.append(f"{n}: {ext} -> PCM WAV")
        elif ext in VIDEO and video == "video_url":
            url = f"data:video/{VIDEO[ext]};base64,{b64(file.read_bytes())}"
            parts.append({"type": "video_url", "video_url": {"url": url}})
        elif ext in VIDEO:
            with tempfile.TemporaryDirectory() as t:
                tmp = Path(t)
                convert(
                    file,
                    tmp / "%06d.jpg",
                    [
                        "-map",
                        "0:v:0",
                        "-vf",
                        f"fps={fps}:round=up",
                        "-frames:v",
                        "257",
                        "-q:v",
                        "2",
                    ],
                )
                frames = sorted(tmp.glob("*.jpg"))
                if not 1 <= len(frames) <= 256:
                    raise ValueError("Video needs 1-256 frames. Adjust --fps or use video_url.")
                parts.extend(image(f.read_bytes(), ".jpg") for f in frames)
                note = f"{n}: video -> {len(frames)} JPEG frames @ {fps:g} fps"
                if video == "frames-audio":
                    sound = tmp / "sound.wav"
                    convert(file, sound, ["-map", "0:a:0", "-c:a", "pcm_s16le"])
                    parts.append(audio(sound.read_bytes(), ".wav"))
                    note += " + first audio stream (WAV)"
                else:
                    note += ", audio excluded by request"
                changes.append(note)
        else:
            raise ValueError(f"Unsupported attachment {ext}. Use a native harness.")
    return parts, changes or None
