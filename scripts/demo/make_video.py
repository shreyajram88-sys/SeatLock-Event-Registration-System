"""Build docs/demo/seatlock-demo.mp4: screenshots and demo results, narrated.

Uses a local AI voice (Piper, en_US-libritts_r-medium, CC BY 4.0). Needs
piper-tts, imageio-ffmpeg and pillow in their own virtual environment.

    python make_video.py results.json voice.onnx
"""

import json
import subprocess
import sys
import tempfile
import textwrap
import wave
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

DEMO = Path(__file__).resolve().parents[2] / "docs" / "demo"
SPEAKER = "92"
WIDTH, HEIGHT, STRIP = 1280, 720, 130
INK, PAPER, ACCENT, MUTED = "#e8eef7", "#0f172a", "#34d399", "#94a3b8"
URL = "seatlock-cdgz.onrender.com/api/docs"


def font(size, name="segoeui.ttf"):
    return ImageFont.truetype(f"C:/Windows/Fonts/{name}", size)


def card(title, lines, note=""):
    image = Image.new("RGB", (WIDTH, HEIGHT), PAPER)
    draw = ImageDraw.Draw(image)
    draw.rectangle((80, 110, 92, 176), fill=ACCENT)
    draw.text((116, 108), title, font=font(52, "segoeuib.ttf"), fill=INK)
    y = 250
    for left, right in lines:
        draw.text((116, y), left, font=font(34), fill=INK)
        if right:
            draw.text((760, y), right, font=font(34, "segoeuib.ttf"), fill=ACCENT)
        y += 70
    draw.text((116, 650), note, font=font(22), fill=MUTED)
    return image


def with_caption(image, text):
    frame = Image.new("RGB", (WIDTH, HEIGHT + STRIP), "black")
    frame.paste(image.convert("RGB").resize((WIDTH, HEIGHT)), (0, 0))
    draw = ImageDraw.Draw(frame)
    lines = textwrap.wrap(text, 100)
    y = HEIGHT + (STRIP - 30 * len(lines)) // 2
    for line in lines:
        draw.text((WIDTH // 2, y), line, font=font(23), fill="white", anchor="ma")
        y += 30
    return frame


def scenes(results):
    rush = results["rush"]
    names = results["registrations"]
    shot = lambda name: Image.open(DEMO / name)  # noqa: E731
    local = "Run on a local copy with demo data."
    return [
        (
            card("SeatLock", [("An event registration backend", ""),
                              ("Django, PostgreSQL, Redis and Celery", ""),
                              ("Never sells the same seat twice", "")], URL),
            "This is SeatLock, an event registration backend built with Django and PostgreSQL. "
            "Its one promise is that it never sells the same seat twice.",
        ),
        (
            shot("01-live-api-docs.png"),
            "It is deployed, and this is the live, interactive documentation. "
            "You can sign up, create events and register from here.",
        ),
        (
            card("A full event has a waitlist",
                 [(f"{name} registers for a 2-seat bootcamp", status) for name, status in names.items()]
                 + [("Asha cancels, so Chitra is", results["after_cancel"])], local),
            "A bootcamp has two seats. Asha and Ben get them, and Chitra is waitlisted. "
            "When Asha cancels, Chitra is confirmed automatically, and is told by email.",
        ),
        (
            card("50 people, 5 seats, the same instant",
                 [("Confirmed", str(rush["confirmed"])),
                  ("Waitlisted", str(rush["waitlisted"])),
                  ("Errors", str(rush["errors"]))], local),
            f"Now fifty people go for five seats at the same moment. Exactly {rush['confirmed']} are "
            f"confirmed and {rush['waitlisted']} join the waitlist. A database row lock makes "
            "requests for one event take turns.",
        ),
        (
            shot("03-full-event.png"),
            "The event shows zero seats remaining, and it can never go below zero.",
        ),
        (
            shot("02-search-by-meaning.png"),
            "Search understands meaning. Asking to learn to code finds the Python Bootcamp, "
            "although its listing shares none of those words. This runs on a local AI model; "
            "the free live copy searches by words only.",
        ),
        (
            card("Measured, not claimed",
                 [("Search: right events in the top five", "95%"),
                  ("Plain text matching, same queries", "32%"),
                  ("1,000 people, 100 seats: confirmed", "exactly 100")],
                 "50 queries over 100 made-up events. Load test run on a laptop."),
            "On fifty test queries over made-up events, meaning search found ninety five percent "
            "of the right events, against thirty two percent for plain text matching. "
            "In a local load test, a thousand people got exactly one hundred seats.",
        ),
        (
            card("Try it", [(URL, ""), ("Code, tests and results are on GitHub", "")],
                 "Voice: Piper, en_US-libritts_r-medium (CC BY 4.0). The narration is AI generated."),
            "The code, the tests and the measurements are all on GitHub. Thanks for watching.",
        ),
    ]


def main(results_path, voice):
    results = json.loads(Path(results_path).read_text(encoding="utf-8"))
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    DEMO.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        parts = []
        for number, (image, text) in enumerate(scenes(results)):
            if number == 0:
                image.save(DEMO / "video-cover.png")
            picture, sound, part = (work / f"{number}.{ext}" for ext in ("png", "wav", "mp4"))
            with_caption(image, text).save(picture)
            subprocess.run(
                [sys.executable, "-m", "piper", "-m", voice, "-s", SPEAKER, "-f", str(sound)],
                input=text, text=True, check=True, capture_output=True,
            )
            with wave.open(str(sound)) as audio:
                seconds = audio.getnframes() / audio.getframerate() + 0.7
            subprocess.run(
                [ffmpeg, "-y", "-loop", "1", "-framerate", "10", "-i", str(picture),
                 "-i", str(sound), "-af", "apad", "-t", f"{seconds:.2f}",
                 "-c:v", "libx264", "-tune", "stillimage", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-b:a", "128k", "-ar", "44100", str(part)],
                check=True, capture_output=True,
            )
            parts.append(part)
        listing = work / "parts.txt"
        listing.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
        subprocess.run(
            [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
             "-c", "copy", "-movflags", "+faststart", str(DEMO / "seatlock-demo.mp4")],
            check=True, capture_output=True,
        )


if __name__ == "__main__":
    main(*sys.argv[1:3])
