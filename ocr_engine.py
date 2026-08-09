"""
ocr_engine.py
--------------
Key changes:
  - Added `on_result` callback — called with (index, result_dict) as
    each image finishes, so the GUI can display results immediately
    without waiting for the full batch.
  - worker() wraps body in try/except — a bad image won't kill the batch.
  - Single API key (OpenRouter); no Groq.
"""

from __future__ import annotations

import base64
import io
import re
import time
from pathlib import Path
from typing import Callable, List, Optional

try:
    from openai import OpenAI
    from PIL import Image
    IMPORT_ERROR: Optional[str] = None
except ImportError as exc:
    OpenAI = None
    Image = None
    IMPORT_ERROR = str(exc)


# Vision-capable free models — max 3 for OpenRouter's `models` fallback array.
# Deliberately different providers from EVAL_MODELS in evaluator_core.py to
# avoid sharing rate-limit buckets. Update from openrouter.ai/collections/free-models.
OCR_MODELS = [
    "google/gemma-3-27b-it:free",
    "google/gemma-4-31b-it:free",
    "google/gemma-4-26b-a4b-it:free",
]

OCR_PROMPT = (
    "This image contains a handwritten answer written by a student. "
    "Extract ALL the text exactly as written, preserving line breaks. "
    "Output only the extracted text — no commentary, no labels, no formatting."
)

DEFAULT_RETRY_WAIT_SECONDS = 60
DEFAULT_DELAY_BETWEEN_IMAGES = 3
MAX_PARALLEL_REQUESTS = 3
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


def make_client(api_key: str):
    if IMPORT_ERROR:
        raise RuntimeError(
            f"Missing OCR dependencies: {IMPORT_ERROR}\nRun: pip install openai pillow"
        )
    return OpenAI(base_url=OPENROUTER_BASE_URL, api_key=api_key)


def image_to_base64(image_path: Path) -> tuple:
    img = Image.open(image_path).convert("RGB")
    max_dimension = 1200
    if max(img.size) > max_dimension:
        ratio = max_dimension / max(img.size)
        new_size = (int(img.width * ratio), int(img.height * ratio))
        img = img.resize(new_size)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return base64.b64encode(buf.getvalue()).decode("utf-8"), "image/jpeg"


def extract_text(
    image_path: Path,
    client,
    log: Callable[[str], None] = lambda msg: None,
    models: List[str] = OCR_MODELS,
    start_index: int = 0,
) -> dict:
    """
    Single API call using OpenRouter's `models` fallback array (≤3 entries).
    OpenRouter handles the retry/fallback server-side — no manual wait loops needed.
    `start_index` rotates which model is listed first so concurrent workers don't
    all hammer the same primary model.
    """
    rotated = (models[start_index:] + models[:start_index])[:3]  # hard cap at 3
    try:
        b64_data, media_type = image_to_base64(image_path)
        response = client.chat.completions.create(
            model=rotated[0],
            extra_body={"models": rotated},
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{media_type};base64,{b64_data}"},
                        },
                        {"type": "text", "text": OCR_PROMPT},
                    ],
                }
            ],
        )
        text = response.choices[0].message.content.strip()
        model_used = getattr(response, "model", rotated[0])
        return {
            "image": image_path.name,
            "path": str(image_path.resolve()),
            "extracted_text": text,
            "status": "success",
            "model_used": model_used,
            "char_count": len(text),
        }
    except Exception as exc:
        log(f"  all models failed for {image_path.name}: {exc}")
        return {
            "image": image_path.name,
            "path": str(image_path.resolve()),
            "extracted_text": None,
            "status": "error",
            "error": str(exc),
        }


def extract_text_from_images(
    image_paths: List[Path],
    api_key: str,
    log: Callable[[str], None] = lambda msg: None,
    progress: Callable[[int, int], None] = lambda current, total: None,
    on_result: Callable[[int, dict], None] = lambda index, result: None,
    delay_between_images: int = DEFAULT_DELAY_BETWEEN_IMAGES,
    max_workers: int = MAX_PARALLEL_REQUESTS,
) -> List[dict]:
    """
    `on_result(index, result)` is called as soon as each image finishes,
    so callers can update the UI immediately rather than waiting for the batch.
    """
    import threading
    from concurrent.futures import ThreadPoolExecutor, as_completed

    client = make_client(api_key)
    total = len(image_paths)
    results: List[Optional[dict]] = [None] * total
    completed = 0
    lock = threading.Lock()

    def worker(index: int, img_path: Path) -> None:
        nonlocal completed
        try:
            log(f"[{index + 1}/{total}] OCR: {img_path.name}")
            start_idx = index % len(OCR_MODELS)
            result = extract_text(img_path, client, log=log, start_index=start_idx)
            results[index] = result

            if result["status"] == "success":
                preview = (result["extracted_text"] or "")[:60].replace("\n", " ")
                log(f'  done ({img_path.name}): "{preview}..."')
            else:
                log(f"  failed ({img_path.name}): {result.get('error')}")
        except Exception as exc:
            results[index] = {
                "image": img_path.name,
                "path": str(img_path.resolve()),
                "extracted_text": None,
                "status": "error",
                "error": f"Unexpected error: {exc}",
            }
            log(f"  unexpected error on {img_path.name}: {exc}")
        finally:
            # Notify caller immediately with this result
            on_result(index, results[index])
            with lock:
                completed += 1
                current = completed
            progress(current, total)

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = []
        for i, img_path in enumerate(image_paths):
            futures.append(executor.submit(worker, i, img_path))
            time.sleep(delay_between_images / max_workers)
        for future in as_completed(futures):
            future.result()

    return results


if __name__ == "__main__":
    import json
    import os
    import sys

    if len(sys.argv) < 3:
        print("Usage: python ocr_engine.py <images_dir> <api_key> [output.json]")
        sys.exit(1)

    images_dir = Path(sys.argv[1])
    key = sys.argv[2]
    output_path = Path(sys.argv[3]) if len(sys.argv) > 3 else Path("output.json")

    supported = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".webp"}
    paths = sorted(f for f in images_dir.iterdir() if f.suffix.lower() in supported)
    if not paths:
        print(f"No images found in {images_dir}")
        sys.exit(1)

    all_results = extract_text_from_images(paths, key, log=print)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(all_results, f, indent=2, ensure_ascii=False)
    print(f"\nSaved results to {output_path}")