import json
from pathlib import Path

from finguard.pii.redaction import anonymize_text

DATASET_PATH = Path(__file__).parent / "data" / "pii_evaluation.jsonl"


def test_synthetic_pii_evaluation_dataset() -> None:
    cases = [json.loads(line) for line in DATASET_PATH.read_text().splitlines() if line.strip()]
    assert len(cases) == 3

    for case in cases:
        result = anonymize_text(case["text"], preserve=case["preserve"])
        detected = set(result.entity_types)
        assert set(case["expected_entities"]) <= detected, case["id"]
        assert all(value not in result.text for value in case["must_redact"]), case["id"]
        assert all(value in result.text for value in case["preserve"]), case["id"]
