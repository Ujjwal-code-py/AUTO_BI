import json
import logging

logger = logging.getLogger("prompt_builder")


# ---------------------------------------------------------------------------
# PROMPT 1 — Code-generation prompt (for LLM Call 1)
# ---------------------------------------------------------------------------

def build_code_prompt(schema: dict, question: str, df) -> str:
    import json

    sample = json.dumps(df.head(5).to_dict(orient="records"), indent=2)
    schema_str = "\n".join([f"- {col}: {dtype}" for col, dtype in schema.items()])

    return f"""
You are an expert Python data analyst.

-------------------------------------
SCHEMA
-------------------------------------
{schema_str}

-------------------------------------
SAMPLE DATA
-------------------------------------
{sample}

-------------------------------------
QUESTION
-------------------------------------
{question}

-------------------------------------
RULES (STRICT)
-------------------------------------

1. Analyze if the QUESTION can be accurately answered using ONLY the provided columns in the SCHEMA.
2. If the question requires data not present (e.g., asking for "fuel efficiency" when only "fuel type" is present), set "is_valid" to false, provide a user-friendly explanation in "reason", and leave "code" empty.
3. If the question IS valid, set "is_valid" to true, "reason" to empty string, and provide the exact pandas code in "code".

PANDAS CODE RULES (If Valid):
- Use ONLY column names exactly as given in schema (case-sensitive)
- Identify correct column from the question
- For text filtering ALWAYS use this pattern: df['ColumnName'].astype(str).str.strip().str.lower().str.contains("keyword", na=False)
- Extract a meaningful keyword from the question
- NEVER use == for string matching
- Apply filtering BEFORE aggregation
- Assign final output ONLY to: result
- DO NOT use `.to_markdown()` or any external formatting libraries. Use `.to_string()`, `.to_dict()`, or raw output.

-------------------------------------
OUTPUT FORMAT
-------------------------------------

Respond ONLY with a valid JSON object in the following format. No markdown blocks, no explanation.

{{
  "is_valid": true/false,
  "reason": "explanation if invalid",
  "code": "result = ..."
}}
"""
# ---------------------------------------------------------------------------
# PROMPT 2 — Natural language answer prompt (for LLM Call 2)
# Kept here for documentation; the actual prompt is inlined in llm_service.py
# so it stays co-located with the call. This builder is available if callers
# prefer to build the prompt externally.
# ---------------------------------------------------------------------------

def build_answer_prompt(question: str, result) -> str:
    return f"""
You are a professional data analyst.

---

## USER QUESTION

{question}

---

## COMPUTED RESULT

{result}

---

## INSTRUCTIONS

1. Analyze the computed result carefully and answer according to the actual data context.
2. Do NOT simply repeat raw values.
3. Identify trends, majority patterns, comparisons, and meaningful insights from the result.
4. Write the answer like a human data analyst explaining findings.
5. Keep the answer concise, clear, and professional.
6. Do NOT include pandas code, Python code, markdown, JSON, or technical explanation.
7. If the result contains grouped data, summarize the dominant patterns first.
8. Mention important exceptions or unique cases if present.
9. Avoid robotic responses like:
   "The result is..."
   "The output shows..."
10. Answer directly in natural language.

---

## EXAMPLE STYLE

Question:
"Which fuel is mostly sold by brands?"

Good Answer:
"Based on the data, most car brands primarily sell Diesel vehicles. However, brands such as Honda, Hyundai, Maruti, and Datsun have a stronger presence of Petrol vehicles."

---

## OUTPUT

Write only the final natural language answer.
"""
