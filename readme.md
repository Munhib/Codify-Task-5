# AI Answer Marking System

An AI-powered desktop application that automates the marking of handwritten student answer sheets. It detects answer boxes in a PDF, extracts handwritten text using an AI vision model (OCR), evaluates each answer against a model answer using an LLM, and stamps the score and remarks directly back onto the original PDF.

## How It Works

```
PDF Upload → Box Detection (OpenCV) → OCR (OpenRouter vision model)
   → Question/Model Answer input (GUI) → Evaluation (Groq LLaMA-3.3-70B)
      → Score + Remarks stamped back onto PDF (overlay technique)
```

1. **`pdf_extractor.py`** — Renders each PDF page to an image, detects bordered answer boxes using OpenCV (edge detection + contours), and crops each box into a separate image.
2. **`ocr_engine.py`** — Sends each cropped image to a free AI vision model via OpenRouter to extract the handwritten text, with automatic fallback across multiple models.
3. **`evaluator_core.py`** — Sends the question, model answer, and extracted student answer to Groq's LLaMA-3.3-70B model, which returns a score (0–10) and instructor-style remarks.
4. **`autofiller.py`** — Re-detects the same boxes in the original PDF and stamps the score/remarks onto the correct box using a transparent overlay layer, merged with the original PDF.
5. **`marking_app.py`** — PyQt5 desktop GUI that orchestrates the full pipeline: upload → extract & OCR → review/evaluate each answer → generate the final marked PDF.

## Tech Stack

- **GUI**: PyQt5
- **Computer Vision**: OpenCV, PyMuPDF (fitz)
- **OCR**: OpenRouter free vision models (Gemma, Nemotron)
- **Answer Evaluation**: Groq API (LLaMA-3.3-70B)
- **PDF Generation**: pypdf, ReportLab

## Setup

```bash
git clone <this-repo-url>
cd ai-answer-marking-system
python -m venv venv
venv\Scripts\activate       # Windows
source venv/bin/activate    # Mac/Linux

pip install -r requirements.txt
```

Create a `.env` file in the project root with your API keys:

```
GROQ_API_KEY=your_groq_key_here
OPENROUTER_API_KEY=your_openrouter_key_here
```

- Get a free Groq key at [console.groq.com](https://console.groq.com)
- Get a free OpenRouter key at [openrouter.ai](https://openrouter.ai)

## Usage

```bash
python marking_app.py
```

1. **Upload PDF** — select the scanned answer sheet
2. **Step 1: Extract + OCR** — detects answer boxes and runs OCR on each
3. Select an extracted answer → enter the **Question** and **Model Answer** → click **Evaluate This Answer**
4. Repeat for each answer, then click **Step 3: Generate Marked PDF** to produce the final scored PDF

## Key Design Notes

- Box detection order (top-to-bottom, left-to-right) determines the answer numbering — this order is identical across the extraction and stamping stages, so no filename parsing is needed to map results back onto the original PDF.
- All PDF rendering uses a consistent DPI (200) across modules, since coordinate mapping between PDF space and image space depends on it.

## Project Structure

```
├── pdf_extractor.py     # Box detection + image cropping
├── ocr_engine.py         # Vision-model OCR with fallback
├── evaluator_core.py     # LLM-based answer evaluation
├── autofiller.py          # PDF overlay stamping
├── marking_app.py         # PyQt5 GUI (entry point)
├── requirements.txt
└── .env                   # API keys (not committed)
```


# Changelog

All changes made to the Automated Marking codebase.

---

## `marking_app.py`

| # | Problem | Fix |
|---|---------|-----|
| 1 | `evaluate_answer()` was called on the GUI thread — UI froze for 3–10 s during the API call | Added `EvalWorker(QThread)` — evaluation runs in the background and emits `finished_ok(dict, int)` or `failed(str)` when done; the GUI stays responsive |
| 2 | Missing API key was only discovered mid-workflow when the first API call failed | Startup check in `__init__` — if `resolve_api_key()` returns an empty string, a red notice banner is shown immediately and the Extract button stays disabled |
| 3 | Single hardcoded OpenRouter key field in UI (previously two separate fields for OpenRouter + Groq) | Unified to one key: `OPENROUTER_API_KEY` constant at the top of the file, resolved via `resolve_api_key()` which falls back to the `OPENROUTER_API_KEY` environment variable; no UI key entry required |
| 4 | Groq dependency removed | `evaluator_core.py` now uses OpenRouter exclusively — no second API key, no second service, no second dependency |
| 5 | Extracted answers only appeared after the entire OCR batch completed | `ExtractWorker` emits `result_ready(int, dict)` as each image finishes via the `on_result` callback in `ocr_engine`; the answer list populates live during processing |
| 6 | Evaluation UI was a separate pop-up flow disconnected from the answer list | Evaluation panel is now inline in the main workspace: select an answer → OCR text loads → fill Question + Model Answer → click Evaluate → score and remarks appear in the result panel; evaluated answers update in the list to show `[score/10]` |
| 7 | No visual feedback during long-running operations | `LoaderOverlay` with an `OrbitLoader` (orbiting dots animation at ~60 fps) covers the workspace panel during extraction; stage text updates live as each answer is processed |

---

## `ocr_engine.py`

| # | Problem | Fix |
|---|---------|-----|
| 1 | `worker()` had no `try/except` — one corrupt or unreadable image file raised an unhandled exception that killed the entire concurrent batch | Wrapped `worker()` body in `try/except`; on failure writes an error result dict (`status: "error"`) at that index and continues processing remaining images |
| 2 | `progress()` signal call was inside the `try` block — if an exception occurred, the progress counter was never incremented and the bar stalled | Moved `on_result()` call and the `completed` counter increment to a `finally:` block — they always execute regardless of success or failure |
| 3 | Manual retry loop: on rate-limit hit, waited 60 s then retried the same model, then tried the next model — blocked the thread and printed noisy log lines | Replaced with a single API call using OpenRouter's `extra_body={"models": rotated}` fallback array (≤ 3 entries); OpenRouter handles retry/fallback server-side with no client-side wait |
| 4 | All concurrent workers used the same primary model simultaneously — caused immediate rate-limit collisions | `start_index = index % len(OCR_MODELS)` rotates which model is listed first per worker, spreading load across the model list |
| 5 | `on_result` callback parameter added | `extract_text_from_images()` accepts `on_result: Callable[[int, dict], None]` — called immediately when each image finishes so callers (the GUI) can update without waiting for the full batch |

---

## `evaluator_core.py`

| # | Problem | Fix |
|---|---------|-----|
| 1 | Used Groq (`groq` package, `GROQ_API_KEY`) as a second service for evaluation | Replaced entirely with OpenRouter via the `openai` SDK (same client already used for OCR); single key, single dependency |
| 2 | Single hardcoded model (`meta-llama/llama-3.3-70b-instruct:free`) — pulled from OpenRouter's free tier in late July 2026, causing 404 errors | Replaced with `EVAL_MODELS` list of 3 currently-free models; passed via `extra_body={"models": EVAL_MODELS}` so OpenRouter tries them in order automatically |
| 3 | `evaluate_answer()` read `GROQ_API_KEY` from the environment at module import time via a module-level `_client` singleton | `evaluate_answer()` now accepts `api_key: str` as a parameter — the caller supplies it, making the function stateless and testable with no environment dependency |
| 4 | Eval models shared the same providers as OCR models — both pipelines hit the same rate-limit buckets simultaneously | `EVAL_MODELS` uses different providers (`inclusionai`, `poolside`, `nvidia`) from `OCR_MODELS` (`google/gemma`) so extraction and evaluation don't compete |

---

## `autofiller.py`

No changes — API unchanged, called as before from `_on_generate_pdf()` in `marking_app.py`.

---

## `pdf_extractor.py`

No changes — API unchanged.