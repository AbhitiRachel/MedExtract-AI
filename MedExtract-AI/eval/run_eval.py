"""Evaluate the prescription extractor against the synthetic dataset."""

from __future__ import annotations

import csv
import json
import logging
import re
import sys
import time
from pathlib import Path
from statistics import mean
from typing import Any

from PIL import Image, ImageOps
import pytesseract

# Allow `python eval\run_eval.py` to import the project-level app module.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

logging.disable(logging.WARNING)
try:
    from app import (
        MEDICINE_OCR_CONFIG,
        OCR_CONFIG,
        TESSERACT_PATH,
        extract_details,
        extract_medicines,
        normalize_ocr_text,
    )
finally:
    logging.disable(logging.NOTSET)


ROOT = Path(__file__).parent
IMAGE_DIR = ROOT / "images"
GROUND_TRUTH_PATH = ROOT / "ground_truth.json"
CSV_PATH = ROOT / "predictions.csv"
TESSERACT_DATA = "--psm 6"
OPTIONS = ("original", "enhanced", "threshold", "deskew")
SCALAR_FIELDS = {
    "patient_name": "patient_name",
    "prescription_date": "date",
}
MEDICINE_FIELDS = {
    "medicine_name": "name",
    "dosage": "dosage",
    "frequency": "frequency",
    "duration": "duration",
}
PREDICTED_MEDICINE_KEYS = {
    "medicine_name": "Medicine name",
    "dosage": "Dosage",
    "frequency": "Frequency",
    "duration": "Duration",
}


def normalize_value(value: object) -> str:
    """Normalize whitespace and case for exact evaluation comparisons."""
    return re.sub(r"\s+", " ", str(value or "").strip().casefold())


def edit_distance(left: str, right: str) -> int:
    """Return Levenshtein distance without adding a dependency."""
    previous = list(range(len(right) + 1))
    for left_index, left_char in enumerate(left, start=1):
        current = [left_index]
        for right_index, right_char in enumerate(right, start=1):
            insert = current[right_index - 1] + 1
            delete = previous[right_index] + 1
            replace = previous[right_index - 1] + (left_char != right_char)
            current.append(min(insert, delete, replace))
        previous = current
    return previous[-1]


def character_error_rate(predicted: str, expected: str) -> float:
    """Calculate character error rate against the exact rendered text."""
    expected_normalized = normalize_value(expected)
    if not expected_normalized:
        return 0.0
    return edit_distance(normalize_value(predicted), expected_normalized) / len(
        expected_normalized
    )


def preprocess_image(image: Image.Image, option: str) -> Image.Image:
    """Apply one of the evaluation preprocessing options."""
    if option == "original":
        return image.copy()

    grayscale = ImageOps.grayscale(image)
    enlarged = grayscale.resize((grayscale.width * 2, grayscale.height * 2))
    enhanced = ImageOps.autocontrast(enlarged)

    if option == "threshold":
        return enhanced.point(lambda pixel: 0 if pixel < 180 else 255)
    if option == "deskew":
        return choose_deskew_angle(enhanced)
    return enhanced


def choose_deskew_angle(image: Image.Image) -> Image.Image:
    """Apply a small deterministic correction for mildly tilted scans."""
    return image.rotate(-2, expand=False, fillcolor=255)


def run_extractor(image: Image.Image, option: str) -> dict[str, Any]:
    """Run the same two-pass extraction flow used by the Streamlit app."""
    processed = preprocess_image(image, option)
    full_text = pytesseract.image_to_string(processed, config=OCR_CONFIG)

    header = processed.crop((0, 0, processed.width, int(processed.height * 0.30)))
    header_text = pytesseract.image_to_string(header, config="--psm 4")

    medicine_region = processed.crop(
        (
            int(processed.width * 0.08),
            int(processed.height * 0.28),
            int(processed.width * 0.95),
            int(processed.height * 0.92),
        )
    )
    medicine_text = pytesseract.image_to_string(
        medicine_region, config=MEDICINE_OCR_CONFIG
    )

    normalized_full_text = normalize_ocr_text(f"{full_text}\n{header_text}")
    details = extract_details(normalized_full_text)
    medicine_records = extract_medicines(
        normalize_ocr_text(medicine_text).splitlines()
    )
    if medicine_records:
        details["medicines"] = medicine_records

    return {
        "details": details,
        "ocr_text": full_text,
    }


def score_bucket(results: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    """Calculate precision, recall, and F1 for one easy/hard result bucket."""
    counts = {
        field: {"tp": 0, "fp": 0, "fn": 0}
        for field in (*SCALAR_FIELDS, *MEDICINE_FIELDS)
    }

    for result in results:
        expected = result["ground_truth"]
        predicted = result["prediction"]["details"]

        for field, expected_key in SCALAR_FIELDS.items():
            expected_value = normalize_value(expected[expected_key])
            predicted_value = normalize_value(predicted.get(field, ""))
            if predicted_value == expected_value:
                counts[field]["tp"] += 1
            else:
                counts[field]["fn"] += 1
                if predicted_value and predicted_value != "not detected":
                    counts[field]["fp"] += 1

        expected_medicines = expected["medicines"]
        predicted_medicines = predicted.get("medicines", [])
        for field, expected_key in MEDICINE_FIELDS.items():
            maximum = max(len(expected_medicines), len(predicted_medicines))
            for index in range(maximum):
                expected_value = (
                    normalize_value(expected_medicines[index][expected_key])
                    if index < len(expected_medicines)
                    else ""
                )
                predicted_value = (
                    normalize_value(
                        predicted_medicines[index].get(
                            PREDICTED_MEDICINE_KEYS[field], ""
                        )
                    )
                    if index < len(predicted_medicines)
                    else ""
                )
                if expected_value and predicted_value == expected_value:
                    counts[field]["tp"] += 1
                else:
                    if expected_value:
                        counts[field]["fn"] += 1
                    if predicted_value and predicted_value != "not detected":
                        counts[field]["fp"] += 1

    metrics = {}
    for field, values in counts.items():
        precision = values["tp"] / (values["tp"] + values["fp"] or 1)
        recall = values["tp"] / (values["tp"] + values["fn"] or 1)
        f1 = 2 * precision * recall / (precision + recall or 1)
        metrics[field] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }
    return metrics


def print_metrics(option: str, group: str, results: list[dict[str, Any]]) -> None:
    metrics = score_bucket(results)
    print(f"\n{option.upper()} / {group.upper()} ({len(results)} images)")
    print(f"{'Field':<20} {'Precision':>10} {'Recall':>10} {'F1':>10}")
    for field, values in metrics.items():
        print(
            f"{field:<20} {values['precision']:>10.3f} "
            f"{values['recall']:>10.3f} {values['f1']:>10.3f}"
        )


def write_csv(results: list[dict[str, Any]], path: Path) -> None:
    """Write predictions beside their expected values for manual review."""
    fieldnames = [
        "preprocessing",
        "difficulty",
        "filename",
        "seconds_per_image",
        "ocr_cer",
        "correct_text",
        "predicted_ocr_text",
        "correct_patient_name",
        "predicted_patient_name",
        "correct_date",
        "predicted_date",
        "correct_medicines",
        "predicted_medicines",
    ]
    with path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        for result in results:
            expected = result["ground_truth"]
            prediction = result["prediction"]
            details = prediction["details"]
            writer.writerow(
                {
                    "preprocessing": result["option"],
                    "difficulty": "hard" if expected["hard"] else "easy",
                    "filename": expected["filename"],
                    "seconds_per_image": f"{result['seconds']:.4f}",
                    "ocr_cer": f"{result['cer']:.4f}",
                    "correct_text": expected["text"],
                    "predicted_ocr_text": prediction["ocr_text"],
                    "correct_patient_name": expected["patient_name"],
                    "predicted_patient_name": details.get("patient_name", ""),
                    "correct_date": expected["date"],
                    "predicted_date": details.get("prescription_date", ""),
                    "correct_medicines": json.dumps(expected["medicines"]),
                    "predicted_medicines": json.dumps(details.get("medicines", [])),
                }
            )


def print_comparison(all_results: dict[str, list[dict[str, Any]]]) -> None:
    """Print one comparison table for all preprocessing options."""
    print("\nPREPROCESSING COMPARISON")
    print(f"{'Option':<12} {'Group':<8} {'Macro F1':>10} {'CER':>10} {'Sec/image':>12}")
    for option in OPTIONS:
        for group in ("easy", "hard", "all"):
            bucket = [
                result
                for result in all_results[option]
                if group == "all"
                or ("hard" if result["ground_truth"]["hard"] else "easy") == group
            ]
            metrics = score_bucket(bucket)
            macro_f1 = mean(values["f1"] for values in metrics.values())
            print(
                f"{option:<12} {group:<8} {macro_f1:>10.3f} "
                f"{mean(result['cer'] for result in bucket):>10.3f} "
                f"{mean(result['seconds'] for result in bucket):>12.4f}"
            )


def main() -> None:
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH
    ground_truth = json.loads(GROUND_TRUTH_PATH.read_text(encoding="utf-8"))
    all_results: dict[str, list[dict[str, Any]]] = {}

    for option in OPTIONS:
        option_results = []
        for image_number, expected in enumerate(ground_truth, start=1):
            image_path = IMAGE_DIR / expected["filename"]
            image = Image.open(image_path)
            start = time.perf_counter()
            prediction = run_extractor(image, option)
            elapsed = time.perf_counter() - start
            option_results.append(
                {
                    "option": option,
                    "ground_truth": expected,
                    "prediction": prediction,
                    "seconds": elapsed,
                    "cer": character_error_rate(prediction["ocr_text"], expected["text"]),
                }
            )
            print(f"{option}: {image_number}/{len(ground_truth)}", flush=True)
        all_results[option] = option_results

    for option in OPTIONS:
        for group in ("easy", "hard"):
            grouped = [
                result
                for result in all_results[option]
                if ("hard" if result["ground_truth"]["hard"] else "easy") == group
            ]
            print_metrics(option, group, grouped)

    print_comparison(all_results)

    # The enhanced pipeline is the app's closest matching configuration.
    write_csv(all_results["enhanced"], CSV_PATH)
    print(f"\nSaved enhanced predictions to {CSV_PATH}")


if __name__ == "__main__":
    main()
