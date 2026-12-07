"""Generate a reproducible synthetic prescription-image evaluation dataset."""

from __future__ import annotations

import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont


SEED = 20261208
IMAGE_COUNT = 30
IMAGE_SIZE = (1000, 1400)
OUTPUT_DIR = Path(__file__).parent
IMAGE_DIR = OUTPUT_DIR / "images"

FONT_PATHS = [
    Path(r"C:\Windows\Fonts\arial.ttf"),
    Path(r"C:\Windows\Fonts\calibri.ttf"),
    Path(r"C:\Windows\Fonts\segoeui.ttf"),
    Path(r"C:\Windows\Fonts\Inkfree.ttf"),
    Path(r"C:\Windows\Fonts\LHANDW.TTF"),
    Path(r"C:\Windows\Fonts\comic.ttf"),
]

PATIENT_FIRST_NAMES = [
    "Avery",
    "Jordan",
    "Morgan",
    "Taylor",
    "Riley",
    "Casey",
    "Parker",
    "Quinn",
    "Cameron",
    "Drew",
    "Skyler",
    "Rowan",
]
PATIENT_LAST_NAMES = [
    "Bennett",
    "Carter",
    "Hayes",
    "Morgan",
    "Reed",
    "Brooks",
    "Parker",
    "Ellis",
    "Mason",
    "Foster",
    "Dalton",
    "Harper",
]

# These are invented medicine-like names for evaluation only.
MEDICINES = [
    "Alveron",
    "Bexafor",
    "Cardionex",
    "Dorinex",
    "Elaris",
    "Fenovar",
    "Glimora",
    "Noveril",
    "Rivacel",
    "Solveta",
    "Trinova",
    "Viresta",
]
DOSAGES = ["5 mg", "10 mg", "20 mg", "25 mg", "50 mg", "100 mg"]
FREQUENCIES = [
    "once daily",
    "twice daily",
    "three times daily",
    "every 8 hours",
    "at night",
]
DURATIONS = ["3 days", "5 days", "7 days", "10 days", "2 weeks", "1 month"]


def load_font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    """Load a font, falling back to Arial if a Windows font is unavailable."""
    available_path = path if path.exists() else FONT_PATHS[0]
    return ImageFont.truetype(str(available_path), size)


def add_noise(image: Image.Image, rng: random.Random) -> Image.Image:
    """Add deterministic per-pixel grayscale noise."""
    pixels = image.load()
    noisy_image = image.copy()
    noisy_pixels = noisy_image.load()
    for y in range(image.height):
        for x in range(image.width):
            red, green, blue = pixels[x, y]
            offset = rng.randint(-14, 14)
            noisy_pixels[x, y] = tuple(
                max(0, min(255, channel + offset))
                for channel in (red, green, blue)
            )
    return noisy_image


def build_record(index: int, rng: random.Random) -> dict[str, object]:
    """Create the exact text and structured metadata for one image."""
    patient_name = f"{rng.choice(PATIENT_FIRST_NAMES)} {rng.choice(PATIENT_LAST_NAMES)}"
    date = f"{rng.randint(1, 28):02d}-{rng.randint(1, 12):02d}-{rng.randint(24, 27):02d}"
    medicine_count = rng.randint(1, 4)
    selected_medicines = rng.sample(MEDICINES, medicine_count)
    medicine_records = []
    medicine_lines = []

    for number, medicine_name in enumerate(selected_medicines, start=1):
        dosage = rng.choice(DOSAGES)
        frequency = rng.choice(FREQUENCIES)
        duration = rng.choice(DURATIONS)
        medicine_records.append(
            {
                "name": medicine_name,
                "dosage": dosage,
                "frequency": frequency,
                "duration": duration,
            }
        )
        medicine_lines.append(
            f"{number}. {medicine_name} {dosage} - {frequency} - {duration}"
        )

    text_lines = [
        "SYNTHETIC PRESCRIPTION",
        f"NAME: {patient_name}",
        f"DATE: {date}",
        "",
        "RX",
        *medicine_lines,
    ]
    return {
        "filename": f"prescription_{index:03d}.png",
        "text": "\n".join(text_lines),
        "patient_name": patient_name,
        "date": date,
        "medicines": medicine_records,
    }


def draw_record(record: dict[str, object], index: int, rng: random.Random) -> bool:
    """Render one record and return whether it received hard transformations."""
    is_hard = index % 3 == 0
    image = Image.new("RGB", IMAGE_SIZE, (250, 248, 239))
    draw = ImageDraw.Draw(image)

    margin = 85
    title_font = load_font(rng.choice(FONT_PATHS[:3]), 42)
    body_font = load_font(rng.choice(FONT_PATHS), 34)
    label_font = load_font(rng.choice(FONT_PATHS[:3]), 30)
    handwriting_font = load_font(rng.choice(FONT_PATHS[3:]), 36)

    draw.rectangle(
        (35, 35, IMAGE_SIZE[0] - 35, IMAGE_SIZE[1] - 35),
        outline=(105, 105, 95),
        width=3,
    )
    draw.text((margin, 80), "SYNTHETIC PRESCRIPTION", fill=(30, 45, 80), font=title_font)
    draw.line((margin, 145, IMAGE_SIZE[0] - margin, 145), fill=(90, 90, 90), width=2)

    draw.text((margin, 190), f"NAME: {record['patient_name']}", fill=(25, 25, 25), font=body_font)
    draw.text((620, 190), f"DATE: {record['date']}", fill=(25, 25, 25), font=label_font)
    draw.line((margin, 260, IMAGE_SIZE[0] - margin, 260), fill=(160, 160, 150), width=2)
    draw.text((margin, 320), "RX", fill=(35, 35, 35), font=title_font)

    y_position = 430
    for line in str(record["text"]).splitlines()[5:]:
        selected_font = handwriting_font if index % 4 == 0 else body_font
        draw.text((margin + 20, y_position), line, fill=(25, 45, 120), font=selected_font)
        y_position += 125

    if is_hard:
        hard_mode = index % 4
        if hard_mode == 0:
            image = image.rotate(rng.choice([-3, -2, 2, 3]), expand=True, fillcolor=(250, 248, 239))
        elif hard_mode == 1:
            image = image.filter(ImageFilter.GaussianBlur(radius=1.2))
        elif hard_mode == 2:
            image = add_noise(image, rng)
        else:
            image = ImageEnhance.Contrast(image).enhance(0.55)

    image.save(IMAGE_DIR / str(record["filename"]), format="PNG")
    return is_hard


def main() -> None:
    rng = random.Random(SEED)
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    ground_truth = []

    for index in range(1, IMAGE_COUNT + 1):
        record = build_record(index, rng)
        record["hard"] = draw_record(record, index, rng)
        ground_truth.append(record)

    (OUTPUT_DIR / "ground_truth.json").write_text(
        json.dumps(ground_truth, indent=2), encoding="utf-8"
    )
    print(f"Generated {len(ground_truth)} images in {IMAGE_DIR}")
    print(f"Saved ground truth to {OUTPUT_DIR / 'ground_truth.json'}")


if __name__ == "__main__":
    main()
