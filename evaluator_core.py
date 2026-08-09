"""
evaluator_core.py
------------------
Uses OpenRouter exclusively — no Groq dependency.
The API key is injected by the caller (marking_app.py).
"""

from __future__ import annotations

from typing import Optional

try:
    from openai import OpenAI
    IMPORT_ERROR: Optional[str] = None
except ImportError as exc:
    OpenAI = None
    IMPORT_ERROR = str(exc)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# Ordered fallback list — OpenRouter's `models` array is capped at 3 entries.
# These are deliberately different providers from the OCR_MODELS in ocr_engine.py
# so both pipelines don't hammer the same rate-limit bucket simultaneously.
# Check openrouter.ai/collections/free-models and update as models rotate.
EVAL_MODELS = [
    "inclusionai/ling-3.0-flash:free",
    "poolside/laguna-xs-2.1:free",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
]


def build_prompt(question: str, model_answer: str, student_answer: str) -> str:
    return f"""You are a strict but fair examiner evaluating a student's written answer.

Judge based on: factual accuracy, completeness, and understanding (not just keyword matching).
Do NOT penalize different wording if the meaning is correct.
Do NOT give credit for correct-sounding phrases that show no real understanding.

QUESTION:
{question}

MODEL ANSWER:
{model_answer}

STUDENT ANSWER:
{student_answer}

Return your evaluation in EXACTLY this format, nothing else:

Score: X/10
Remarks:
- (short bullet point 1)
- (short bullet point 2)
- (short bullet point 3, only if applicable)
- (short bullet point 4, only if applicable)

Write each remark in direct instructor style — as if a teacher is marking the answer directly.
Do NOT start remarks with phrases like "The student..." or "The student's answer...".
Keep each remark short and direct, like a real margin note on a graded paper."""


def parse_response(response_text: str) -> tuple[int | None, list[str]]:
    if not response_text:
        return None, []
    lines = response_text.strip().split("\n")
    score, remarks = None, []
    for line in lines:
        line = line.strip()
        if line.lower().startswith("score:"):
            try:
                score = int(line.split(":")[1].strip().split("/")[0].strip())
            except (ValueError, IndexError):
                score = None
        elif line.startswith("-"):
            remarks.append(line.lstrip("-").strip())
    return score, remarks


def evaluate_answer(question: str, model_answer: str, student_answer: str,
                    api_key: str) -> dict:
    """
    Main entry point called by the GUI.
    Returns: {"score": int|None, "remarks": [...], "error": str|None}
    """
    if IMPORT_ERROR:
        return {"score": None, "remarks": [],
                "error": f"Missing dependency: {IMPORT_ERROR}. Run: pip install openai"}

    if not api_key:
        return {"score": None, "remarks": [],
                "error": "No OpenRouter API key provided."}

    client = OpenAI(base_url=OPENROUTER_BASE_URL, api_key=api_key)
    prompt = build_prompt(question, model_answer, student_answer)

    try:
        response = client.chat.completions.create(
            model=EVAL_MODELS[0],          # primary; OpenRouter falls back via `models`
            extra_body={"models": EVAL_MODELS},
            messages=[{"role": "user", "content": prompt}],
        )
        raw = response.choices[0].message.content.strip()
    except Exception as exc:
        return {"score": None, "remarks": [],
                "error": f"OpenRouter API call failed: {exc}"}

    score, remarks = parse_response(raw)
    if score is None:
        return {"score": None, "remarks": [],
                "error": "Could not parse the AI response. Please try again."}

    return {"score": score, "remarks": remarks, "error": None}