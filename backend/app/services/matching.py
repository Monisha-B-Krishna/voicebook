"""
Catalogue-aware resolution helpers for VoiceBook.

Supports:
- Inventory codes
- Exact English and Kannada names
- Explicit aliases
- Word-level fuzzy matching
- Conservative phonetic matching for common transliteration variations

Ambiguous matches are rejected.
"""

import difflib
import re
import unicodedata

from sqlalchemy.orm import Session

from app.models.database_models import Customer, CustomerAlias, Inventory
from app.services.item_aliases import (
    ITEM_CODE_ALIASES,
    AMBIGUOUS_ITEM_WORDS,
    QUANTITY_WORDS,
)


ITEM_ALIASES = {
    "chair": "plastic chair",
    "chairs": "plastic chair",
    "cheeru": "plastic chair",
    "plastic chair": "plastic chair",
    "plastic chairs": "plastic chair",

    "steel plate": "steel plate",
    "plates": "steel plate",
    "plate": "steel plate",

    "coffee filter": "coffee filter",
    "coffee flask": "coffee flask",

    "vehicle rent": "vehicle rent",
    "vehicle rental": "vehicle rent",
}

STOP_WORDS = {
    "the", "a", "an", "of", "for", "and",
    "item", "items", "please", "book", "booking",
    " ಬೇಕು",
}

VOWELS = set("aeiou")


def _normalize(value: str) -> str:
    """Normalize text while preserving Kannada and other Unicode marks."""
    value = unicodedata.normalize("NFKC", value or "")
    value = value.casefold().strip()
    value = re.sub(r"[\s\-_]+", " ", value)

    # Keep letters, numbers, whitespace and Unicode combining marks.
    value = "".join(
        char for char in value
        if char.isspace()
        or unicodedata.category(char)[0] in {"L", "N", "M"}
    )

    return re.sub(r"\s+", " ", value).strip()


def _tokens(value: str) -> list[str]:
    """Return meaningful normalized words."""
    return [
        token
        for token in _normalize(value).split()
        if token and token not in STOP_WORDS
    ]


def _phonetic_key(token: str) -> str:
    """
    Lightweight vowel-insensitive key for Latin transliterations.

    Example:
        dabari -> dbr
        dubri  -> dbr

    This is only a candidate-generation aid. Ambiguity checks
    still decide whether an item can be resolved.
    """
    if not token or not token.isascii() or len(token) < 4:
        return ""

    token = token.casefold()
    consonants = "".join(char for char in token if char not in VOWELS)

    # Collapse repeated consonants.
    consonants = re.sub(r"(.)\1+", r"\1", consonants)

    return consonants if len(consonants) >= 2 else ""


def _token_similarity(left: str, right: str) -> float:
    """Compare two words using spelling and phonetic similarity."""
    if left == right:
        return 1.0

    left_phonetic = _phonetic_key(left)
    right_phonetic = _phonetic_key(right)

    if left_phonetic and left_phonetic == right_phonetic:
        return 0.94

    return difflib.SequenceMatcher(
        None, left, right
    ).ratio()


def _name_similarity(query: str, candidate: str) -> float:
    """Compare a spoken item phrase against one catalogue name."""
    query_normalized = _normalize(query)
    candidate_normalized = _normalize(candidate)

    if not query_normalized or not candidate_normalized:
        return 0.0

    if query_normalized == candidate_normalized:
        return 1.0

    if query_normalized in candidate_normalized:
        return 0.91

    query_tokens = _tokens(query_normalized)
    candidate_tokens = _tokens(candidate_normalized)

    if not query_tokens or not candidate_tokens:
        return 0.0

    # Every query word must have a reasonably good counterpart.
    token_scores = []

    for query_token in query_tokens:
        best = max(
            _token_similarity(query_token, candidate_token)
            for candidate_token in candidate_tokens
        )
        token_scores.append(best)

    token_score = sum(token_scores) / len(token_scores)

    whole_phrase_score = difflib.SequenceMatcher(
        None,
        query_normalized,
        candidate_normalized
    ).ratio()

    # Token matching helps with ASR errors in one word of a phrase.
    return max(token_score, whole_phrase_score)


def find_or_create_customer(
    db: Session,
    name: str,
    phone: str = None
) -> Customer:
    """Look up a customer by name or confirmed alias; otherwise create."""
    existing = (
        db.query(Customer)
        .filter(Customer.name.ilike(name.strip()))
        .first()
    )

    if existing:
        return existing

    alias_match = (
        db.query(CustomerAlias)
        .filter(CustomerAlias.alias_name.ilike(name.strip()))
        .first()
    )

    if alias_match:
        return (
            db.query(Customer)
            .filter(
                Customer.customer_id == alias_match.customer_id
            )
            .first()
        )

    new_customer = Customer(
        name=name.strip(),
        phone=phone,
        address=None
    )

    db.add(new_customer)
    db.flush()

    return new_customer


def suggest_similar_customers(
    db: Session,
    name: str,
    cutoff: float = 0.6
):
    """Suggest similar customer names without automatically merging."""
    all_customers = db.query(Customer).all()
    matches = []

    for cust in all_customers:
        score = difflib.SequenceMatcher(
            None,
            name.casefold(),
            cust.name.casefold()
        ).ratio()

        if score >= cutoff and cust.name.casefold() != name.casefold():
            matches.append((cust, score))

    matches.sort(key=lambda x: x[1], reverse=True)
    return matches


def resolve_item_id(
    db: Session,
    item_name: str,
    cutoff: float = 0.78
):
    """
    Resolve spoken items against the active catalogue.

    Uses exact matches first, then aliases, substrings and
    qualifier-aware spelling/phonetic similarity.
    """
    if not item_name or not item_name.strip():
        return None, 0.0

    all_items = (
        db.query(Inventory)
        .filter(Inventory.is_active.is_(True))
        .order_by(Inventory.item_id)
        .all()
    )

    if not all_items:
        return None, 0.0

    query = _normalize(item_name)
    if not query:
        return None, 0.0

    # Resolve complete aliases BEFORE removing quantity words.
    # Words such as one, two and three can distinguish catalogue items.
    if query in AMBIGUOUS_ITEM_WORDS:
        active_items = (
            db.query(Inventory)
            .filter(Inventory.is_active.is_(True))
            .all()
        )
        exact_matches = [
            item for item in active_items
            if _normalize(item.item_name) == query
            or _normalize(item.item_name_kn or "") == query
        ]
        if len(exact_matches) == 1:
            return exact_matches[0], 1.0
        return None, 0.0

    # Exact active catalogue names take priority over spoken code aliases.
    # This prevents an alias such as "steel bucket" from blocking the
    # actual catalogue item when its inventory code is different.
    exact_catalogue_matches = [
        item for item in all_items
        if _normalize(item.item_name) == query
        or _normalize(item.item_name_kn or "") == query
    ]

    if len(exact_catalogue_matches) == 1:
        return exact_catalogue_matches[0], 1.0

    if len(exact_catalogue_matches) > 1:
        return None, 0.0

    alias_code = ITEM_CODE_ALIASES.get(query)
    if alias_code:
        alias_matches = [
            item for item in all_items
            if item.inventory_code
            and str(item.inventory_code) == alias_code
        ]

        if len(alias_matches) == 1:
            return alias_matches[0], 0.98

        return None, 0.0

    # Quantity words are not part of item identity.
    query_parts = [
        token for token in query.split()
        if token not in QUANTITY_WORDS
    ]
    query = " ".join(query_parts)

    if not query:
        return None, 0.0

    query_tokens = set(_tokens(query))

    # A generic ambiguous word must never identify an item alone.
    if query in AMBIGUOUS_ITEM_WORDS:
        return None, 0.0

    # Resolve exact spoken aliases through the real inventory code.
    alias_code = ITEM_CODE_ALIASES.get(query)
    if alias_code:
        alias_matches = [
            item for item in all_items
            if item.inventory_code
            and str(item.inventory_code) == alias_code
        ]

        if len(alias_matches) == 1:
            return alias_matches[0], 0.98

        # Missing or duplicate active inventory codes are not guessed.
        return None, 0.0

    # 1. Exact inventory code.
    code_matches = [
        item for item in all_items
        if item.inventory_code
        and _normalize(item.inventory_code) == query
    ]

    if len(code_matches) == 1:
        return code_matches[0], 1.0
    if len(code_matches) > 1:
        return None, 0.0

    # Build searchable English and Kannada names.
    searchable = []
    for item in all_items:
        names = [item.item_name]
        if item.item_name_kn:
            names.append(item.item_name_kn)

        for name in names:
            normalized = _normalize(name)
            if normalized:
                searchable.append((item, normalized))

    # 2. Exact catalogue name.
    exact_matches = {
        item.item_id: item
        for item, name in searchable
        if name == query
    }

    if len(exact_matches) == 1:
        return next(iter(exact_matches.values())), 1.0
    if len(exact_matches) > 1:
        return None, 0.0

    # 3. Explicit aliases.
    canonical = ITEM_ALIASES.get(query)
    if canonical:
        alias_matches = {
            item.item_id: item
            for item, name in searchable
            if name == _normalize(canonical)
        }
        if len(alias_matches) == 1:
            return next(iter(alias_matches.values())), 0.95
        if len(alias_matches) > 1:
            return None, 0.0

    # 4. Unique substring match.
    substring_matches = {
        item.item_id: item
        for item, name in searchable
        if query in name or name in query
    }

    if len(substring_matches) == 1:
        return next(iter(substring_matches.values())), 0.90
    if len(substring_matches) > 1:
        return None, 0.0

    # 5. Score candidates, rewarding matching spoken qualifiers
    # and penalizing catalogue-only qualifiers.
    best_scores = {}

    for item, candidate_name in searchable:
        score = _name_similarity(query, candidate_name)
        candidate_tokens = set(_tokens(candidate_name))

        if query_tokens and candidate_tokens:
            matched_tokens = sum(
                1 for token in query_tokens
                if any(
                    _token_similarity(token, candidate_token) >= 0.75
                    for candidate_token in candidate_tokens
                )
            )

            coverage = matched_tokens / len(query_tokens)
            extra_ratio = (
                len(candidate_tokens - query_tokens)
                / max(len(candidate_tokens), 1)
            )

            adjusted_score = (
                0.70 * score
                + 0.25 * coverage
                + 0.05 * (1.0 - extra_ratio)
            )
        else:
            adjusted_score = score

        previous = best_scores.get(item.item_id)
        if previous is None or adjusted_score > previous[0]:
            best_scores[item.item_id] = (adjusted_score, item, score)

    if not best_scores:
        return None, 0.0

    ranked = sorted(
        best_scores.values(),
        key=lambda entry: entry[0],
        reverse=True
    )

    best_adjusted, best_item, raw_score = ranked[0]

    if raw_score < cutoff:
        return None, 0.0

    # Prefer the most specific catalogue name that matches all
    # spoken words, without adding unspoken qualifiers.
    if len(ranked) > 1:
        best_tokens = set(_tokens(_normalize(best_item.item_name)))

        best_coverage = sum(
            1 for token in query_tokens
            if any(
                _token_similarity(token, candidate_token) >= 0.75
                for candidate_token in best_tokens
            )
        ) / max(len(query_tokens), 1)

        second_adjusted, second_item, second_raw = ranked[1]
        second_tokens = set(_tokens(_normalize(second_item.item_name)))

        second_coverage = sum(
            1 for token in query_tokens
            if any(
                _token_similarity(token, candidate_token) >= 0.75
                for candidate_token in second_tokens
            )
        ) / max(len(query_tokens), 1)

        best_extras = len(best_tokens - query_tokens)
        second_extras = len(second_tokens - query_tokens)

        if (
            best_coverage == 1.0
            and second_coverage == 1.0
            and best_extras != second_extras
        ):
            if best_extras > second_extras:
                return None, 0.0
        elif best_adjusted - second_adjusted < 0.05:
            return None, 0.0

    return best_item, raw_score

