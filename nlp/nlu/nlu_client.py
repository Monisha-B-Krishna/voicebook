
"""
NLU client: sends a transcript to an LLM (Claude, Groq, or local Ollama)
and returns a validated NLUResult.
"""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2]))

import os
import re
import json
from datetime import datetime, timedelta

from dotenv import load_dotenv
from pydantic import ValidationError

from shared.schemas.nlu_schema import NLUResult

load_dotenv()

# Change backend using NLU_BACKEND in .env
BACKEND = os.getenv("NLU_BACKEND", "ollama")


# ---------------------------------------------------------
# OPTIMIZED SYSTEM PROMPT
# ---------------------------------------------------------

SYSTEM_PROMPT = """You are VoiceBook's NLU for a Kannada-English tent-house rental business in Bengaluru. Convert code-mixed Kannada, Romanized Kannada and English speech into structured transactions.

INTENTS: BOOKING, PAYMENT, RETURN, QUERY, COMPLETE, CANCEL, INVENTORY_UPDATE, UNKNOWN.

BOOKING AND RETURN:
BOOKING means items are being issued/booked for a customer.
RETURN means items are explicitly coming back. Require a clear return signal such as return, vapas, tirugi, tandidru or waapas kotta.
Words like kotta, kottiddivi and given are ambiguous. Default to BOOKING unless return is explicit.

PAYMENT:
Extract the explicitly mentioned amount in INR and payment_type (advance, balance or full). A quantity of items is not a payment.

QUERY:
Use for questions about bookings, customers, balances, stock or availability. Aggregate questions about multiple customers/items must have customer_name=null. Extract a mentioned item or money threshold into item or amount. Never ask for a customer name for aggregate queries.

COMPLETE:
Use when an existing booking/order is finished or done (e.g. "Raju order complete", "Krishna order mugithu"). COMPLETE is not RETURN or PAYMENT. Only customer_name is needed.

CANCEL:
Use when an existing booking/order is explicitly cancelled or voided (e.g. "order cancelled", "booking cancel maadi", "raddu", "voided", "beda" when expressing cancellation). COMPLETE and CANCEL are opposite outcomes. Never confuse them. Only customer_name is needed.

INVENTORY_UPDATE:
Use only when the owner explicitly changes an item's total owned stock or rental price.
total_stock = NEW TOTAL OWNED STOCK, not available stock.
rental_price = NEW rental price per unit in INR.
Extract only explicitly stated values. Stock-only update: rental_price=null. Price-only update: total_stock=null. If both are stated, extract both. Ordinary stock and availability questions are QUERY. Never invent or silently substitute an item.

CUSTOMER RESOLUTION:
Extract the customer's spoken name or nickname for each transaction. Associate each transaction with the closest relevant name. Do not automatically reuse the first customer's name for other transactions.
Resolve pronouns such as avaru, he, she and they only if exactly one earlier person is identifiable in the utterance. If no usable person or multiple ambiguous people exist, use customer_name=null and needs_clarification="customer_name". This rule does not apply to aggregate QUERY transactions.

DATES:
Extract dates only when supported by speech: month and day, relative days (today, ivattu, ಇವತ್ತು; tomorrow, naale, ನಾಳೆ; yesterday, ninne, ನಿನ್ನೆ), or weekdays. For relative days and weekdays, provide a valid YYYY-MM-DD placeholder; downstream code resolves it. If no date is mentioned, date=null. Never invent a date.

ITEMS AND QUANTITIES:
Extract the spoken item and explicitly mentioned quantity. Keep names and items in consistent Latin/Roman spelling where appropriate. Do not use zero for a missing quantity or amount. Use null for missing values. Never guess.

CATALOGUE MATCHING:
When an active inventory catalogue is supplied, match the spoken item against ALL catalogue records using inventory codes, English names, Kannada names, phonetic spellings, pronunciation differences and common speech-recognition variations. Return the exact canonical English item_name for a confident match. Do not invent, replace or substitute an item. If the match is uncertain, preserve the spoken item and set needs_clarification to identify the unclear item.

MULTIPLE TRANSACTIONS:
Create a separate transaction for each distinct action.
Example: "50 pathre booking, 2000 advance" = BOOKING and PAYMENT, not one transaction.
When one booking or return contains different items with separate quantities, create one transaction per item. Never combine different items into one item string.
Associate every transaction with the correct customer and extract only the values belonging to that transaction.

OUTPUT:
Return ONLY valid JSON. No explanation, markdown or preamble.
Include all fields in every transaction. Use null for every absent value.

Required structure:
{
  "transactions": [
    {
      "intent": "BOOKING",
      "customer_name": null,
      "date": null,
      "item": null,
      "quantity": null,
      "amount": null,
      "payment_type": null,
      "total_stock": null,
      "rental_price": null,
      "needs_clarification": null
    }
  ],
  "is_multi_intent": false,
  "confidence_note": null
}
"""


# ---------------------------------------------------------
# PROMPT BUILDER
# ---------------------------------------------------------

def _build_system_prompt(catalogue=None) -> str:
    """Build the NLU prompt with the complete active inventory catalogue."""

    prompt = SYSTEM_PROMPT

    if catalogue:
        # Retain every active inventory record.
        # Compact representation: [code, English name, Kannada name]
        compact_catalogue = [
            [
                item.get("inventory_code") or "",
                item.get("item_name") or "",
                item.get("item_name_kn") or "",
            ]
            for item in catalogue
        ]

        prompt += (
            "\n\nACTIVE INVENTORY CATALOGUE\n"
            "Each record is [inventory_code, English name, Kannada name]. "
            "Match against every record using codes, English/Kannada names "
            "and phonetic variations. Return the canonical English item_name. "
            "Never invent or silently substitute an item. If uncertain, "
            "preserve the spoken item and request clarification.\n"
        )

        prompt += json.dumps(
            compact_catalogue,
            ensure_ascii=False,
            separators=(",", ":"),
        )

    return prompt


# ---------------------------------------------------------
# LLM BACKENDS
# ---------------------------------------------------------

def _call_claude(transcript: str, system_prompt: str = None) -> str:
    from anthropic import Anthropic

    client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1000,
        system=system_prompt or SYSTEM_PROMPT,
        messages=[
            {"role": "user", "content": transcript}
        ],
    )

    return response.content[0].text.strip()


def _call_groq(transcript: str, system_prompt: str = None) -> str:
    from groq import Groq

    client = Groq(api_key=os.getenv("GROQ_API_KEY"))

    response = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[
            {
                "role": "system",
                "content": system_prompt or SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": transcript,
            },
        ],
        response_format={"type": "json_object"},
        max_tokens=900,
    )

    return response.choices[0].message.content.strip()


def _call_ollama(transcript: str, system_prompt: str = None) -> str:
    import ollama

    response = ollama.chat(
        model="llama3.2:3b",
        messages=[
            {
                "role": "system",
                "content": system_prompt or SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": transcript,
            },
        ],
        format="json",
    )

    return response["message"]["content"].strip()


BACKEND_FUNCS = {
    "claude": _call_claude,
    "groq": _call_groq,
    "ollama": _call_ollama,
}


# ---------------------------------------------------------
# DATE HANDLING
# ---------------------------------------------------------

YEAR_PATTERN = re.compile(r"\b(19|20)\d{2}\b")

DATE_PATTERN = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")

MONTH_PATTERN = re.compile(
    r"\b(jan(uary)?|feb(ruary)?|mar(ch)?|apr(il)?|may|jun(e)?|jul(y)?|"
    r"aug(ust)?|sep(t|tember)?|oct(ober)?|nov(ember)?|dec(ember)?)\b",
    re.IGNORECASE,
)

RELATIVE_DAY_WORDS = {
    "today": 0,
    "ಇವತ್ತು": 0,
    "ivattu": 0,
    "tomorrow": 1,
    "ನಾಳೆ": 1,
    "naale": 1,
    "yesterday": -1,
    "ನಿನ್ನೆ": -1,
    "ninne": -1,
}

RELATIVE_DAY_PATTERN = re.compile(
    "|".join(re.escape(word) for word in RELATIVE_DAY_WORDS),
    re.IGNORECASE,
)

WEEKDAY_NAMES = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}

WEEKDAY_PATTERN = re.compile(
    "|".join(WEEKDAY_NAMES.keys()),
    re.IGNORECASE,
)


def _detect_relative_day_offset(transcript: str):
    """Return day offset if a relative day word is found."""

    match = RELATIVE_DAY_PATTERN.search(transcript.lower())

    if not match:
        return None

    return RELATIVE_DAY_WORDS[match.group(0).lower()]


def _detect_next_weekday_date(transcript: str, entry_dt: datetime):
    """
    Return the date of the next occurrence of a weekday.
    If today is that weekday, resolve to next week's occurrence.
    """

    match = WEEKDAY_PATTERN.search(transcript.lower())

    if not match:
        return None

    target_weekday = WEEKDAY_NAMES[match.group(0).lower()]

    days_ahead = (target_weekday - entry_dt.weekday()) % 7

    if days_ahead == 0:
        days_ahead = 7

    return (
        entry_dt + timedelta(days=days_ahead)
    ).strftime("%Y-%m-%d")


def _transcript_has_explicit_year(transcript: str) -> bool:
    """
    A four-digit number alone is not proof of a year.
    Require a nearby month name.
    """

    month_match = MONTH_PATTERN.search(transcript)

    if not month_match:
        return False

    window_start = max(0, month_match.start() - 15)
    window_end = min(len(transcript), month_match.end() + 15)

    nearby_text = transcript[window_start:window_end]

    return bool(YEAR_PATTERN.search(nearby_text))


def _resolve_dates(data: dict, transcript: str, entry_dt: datetime) -> dict:
    """
    Resolve dates using actual evidence from the transcript.

    1. Relative day words: calculate from entry_dt.
    2. Weekday names: calculate next occurrence.
    3. Month names: use model date and current year unless year was stated.
    4. No date evidence: force date=null.
    """

    relative_offset = _detect_relative_day_offset(transcript)

    weekday_date = (
        _detect_next_weekday_date(transcript, entry_dt)
        if relative_offset is None
        else None
    )

    month_mentioned = MONTH_PATTERN.search(transcript) is not None

    if relative_offset is not None:

        resolved_date = (
            entry_dt + timedelta(days=relative_offset)
        ).strftime("%Y-%m-%d")

        for txn in data.get("transactions", []):
            txn["date"] = resolved_date

    elif weekday_date is not None:

        for txn in data.get("transactions", []):
            txn["date"] = weekday_date

    elif month_mentioned:

        transcript_has_year = _transcript_has_explicit_year(transcript)
        current_year = entry_dt.year

        for txn in data.get("transactions", []):

            date_val = txn.get("date")

            if date_val:
                match = DATE_PATTERN.match(date_val)

                if match and not transcript_has_year:
                    _, month, day = match.groups()

                    txn["date"] = f"{current_year}-{month}-{day}"

    else:

        for txn in data.get("transactions", []):
            txn["date"] = None

    return data


# ---------------------------------------------------------
# MAIN NLU FUNCTION
# ---------------------------------------------------------

def parse_utterance(
    transcript: str,
    backend: str = None,
    catalogue=None,
) -> NLUResult:

    backend = backend or BACKEND

    if backend not in BACKEND_FUNCS:
        raise ValueError(
            f"Unknown backend '{backend}'. "
            f"Choose from: {list(BACKEND_FUNCS)}"
        )

    system_prompt = _build_system_prompt(catalogue)

    raw_text = BACKEND_FUNCS[backend](
        transcript,
        system_prompt,
    )

    raw_text = (
        raw_text
        .replace("```json", "")
        .replace("```", "")
        .strip()
    )

    try:
        data = json.loads(raw_text)

    except json.JSONDecodeError as e:
        raise ValueError(
            f"[{backend}] did not return valid JSON:\n{raw_text}"
        ) from e

    data["raw_transcript"] = transcript

    entry_dt = datetime.now()

    data["entry_timestamp"] = entry_dt.isoformat()

    data = _resolve_dates(
        data,
        transcript,
        entry_dt,
    )

    # Deterministically calculate multi-intent.
    data["is_multi_intent"] = (
        len(data.get("transactions", [])) > 1
    )

    try:
        result = NLUResult(**data)

    except ValidationError as e:
        raise ValueError(
            f"[{backend}] JSON did not match schema:\n"
            f"{raw_text}\n\nError:\n{e}"
        ) from e

    return result


# ---------------------------------------------------------
# LOCAL TEST
# ---------------------------------------------------------

if __name__ == "__main__":

    test_transcript = (
        "Raju ge June 15 ge 50 pathre booking maadidaare, "
        "2000 advance kottidaare"
    )

    print(f"Backend: {BACKEND}")
    print(f"Input: {test_transcript}\n")

    result = parse_utterance(test_transcript)

    print(result.model_dump_json(indent=2))
