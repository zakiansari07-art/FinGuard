"""Presidio based text anonymization with explicitly preserved business values."""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from typing import Any, cast

from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer, RecognizerRegistry
from presidio_analyzer.nlp_engine import NoOpNlpEngine
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig


class PiiRedactionError(RuntimeError):
    """Raised when the document cannot be safely redacted."""

    def __init__(self, failure_code: str) -> None:
        super().__init__(failure_code)
        self.failure_code = failure_code


@dataclass(frozen=True)
class RedactionResult:
    text: str
    entity_types: tuple[str, ...]


@lru_cache(maxsize=1)
def _engines() -> tuple[AnalyzerEngine, Any]:
    registry = RecognizerRegistry(supported_languages=["en"])
    patterns = {
        "IN_PAN": (
            r"(?<![A-Z0-9])[A-Z]{5}[0-9]{4}[A-Z](?![A-Z0-9])",
            0.85,
            ["PAN", "permanent account"],
        ),
        "IN_AADHAAR": (r"(?<!\d)(?:\d{4}[ -]?){2}\d{4}(?!\d)", 0.7, ["aadhaar", "aadhar", "uid"]),
        "IN_BANK_ACCOUNT": (r"(?<!\d)\d{9,18}(?!\d)", 0.55, ["account", "a/c", "bank account"]),
        "IN_PHONE": (
            r"(?<!\d)(?:\+91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)",
            0.7,
            ["phone", "mobile", "contact"],
        ),
        "IN_ADDRESS": (
            r"\b\d{1,5}[, ]+[A-Za-z0-9 .'-]{2,50}\b"
            r"(?:Road|Rd|Street|St|Nagar|Colony|Layout|Marg|Lane|Sector)\b",
            0.45,
            ["address", "resides", "home"],
        ),
    }
    for entity, (regex, score, context) in patterns.items():
        registry.add_recognizer(
            PatternRecognizer(
                supported_entity=entity,
                patterns=[Pattern(name=entity.lower(), regex=regex, score=score)],
                context=context,
                supported_language="en",
            )
        )
    registry.add_recognizer(
        PatternRecognizer(
            supported_entity="EMAIL_ADDRESS",
            patterns=[
                Pattern(
                    name="email", regex=r"(?i)(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+", score=0.8
                )
            ],
            supported_language="en",
        )
    )
    analyzer = AnalyzerEngine(
        registry=registry,
        nlp_engine=NoOpNlpEngine(models=[{"lang_code": "en", "model_name": "no_op"}]),
        supported_languages=["en"],
        log_decision_process=False,
    )
    return analyzer, cast(Any, AnonymizerEngine())  # type: ignore[no-untyped-call]


def anonymize_text(text: str, *, preserve: list[str] | None = None) -> RedactionResult:
    analyzer, anonymizer = _engines()
    preserved_values = [value for value in preserve or [] if value]
    results = analyzer.analyze(text=text, language="en", allow_list=preserved_values)
    protected_spans: list[tuple[int, int]] = []
    for value in preserved_values:
        protected_spans.extend(
            (match.start(), match.end())
            for match in re.finditer(re.escape(value), text, flags=re.IGNORECASE)
        )
    protected_amounts: set[Decimal] = set()
    for value in preserved_values:
        try:
            protected_amounts.add(
                Decimal(value.replace(",", "").replace("₹", "").replace("INR", "").strip())
            )
        except InvalidOperation:
            continue
    for match in re.finditer(
        r"(?i)(?:(?:INR|₹)\s*|(?:subtotal|total|amount|cgst|sgst|igst|cess)\s*[:=-]\s*)[\d,]+(?:\.\d{1,2})?",
        text,
    ):
        token = re.sub(
            r"(?i)^(INR\s*|₹\s*|(?:subtotal|total|amount|cgst|sgst|igst|cess)\s*[:=-]\s*)",
            "",
            match.group(),
        ).replace(",", "")
        try:
            amount = Decimal(token)
        except InvalidOperation:
            continue
        if amount in protected_amounts:
            protected_spans.append((match.start(), match.end()))
    results = [
        result
        for result in results
        if not any(result.start < end and result.end > start for start, end in protected_spans)
    ]
    if not results:
        return RedactionResult(text=text, entity_types=())
    redacted = anonymizer.anonymize(
        text=text,
        analyzer_results=cast(Any, results),
        operators={"DEFAULT": OperatorConfig("replace", {"new_value": "[REDACTED]"})},
    )
    return RedactionResult(
        text=redacted.text,
        entity_types=tuple(sorted({result.entity_type for result in results})),
    )
