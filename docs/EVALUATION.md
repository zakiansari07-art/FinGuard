# FinGuard evaluation notes

## PII redaction sample

`tests/data/pii_evaluation.jsonl` contains three synthetic OCR-like snippets: one with multiple Indian PII types, one with vendor contact details, and one containing business identifiers and amounts only. No real person or account data is included.

Run it with:

```sh
pytest -q tests/test_evaluation_dataset.py
```

The test checks that each case's expected entity types are detected, each listed sensitive value is absent from anonymized text, and the invoice/GST/amount fields explicitly marked for preservation remain present. The initial sample result is **3/3 cases passing** (three synthetic cases; a pass requires all three checks per case). Prompt-injection behavior is separately exercised by `test_analysis_persists_grounded_structured_report_and_prompt_injection_stays_data` and invalid evidence is covered by fail-closed report tests.

## Interpretation and limitations

This is a small regression set for known patterns, not a statistically representative benchmark. It does not measure population-level precision or recall, cover all Indian names/address formats, languages, OCR noise, merged fields, or adversarial obfuscation, and cannot establish complete PII removal. Presidio rules can produce false positives and false negatives. Business-field preservation is tested only for the listed synthetic values. Expand the dataset with reviewed, de-identified examples before using these results as an operational quality claim.

LocalStack tests validate the S3/SQS API behavior used by the application, not AWS IAM, Cognito, Textract, production networking, or cloud failure characteristics. The mock OCR provider uses configured text fixtures and does not inspect uploaded bytes.
