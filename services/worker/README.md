# Worker process

The worker process will be added with SQS consumption, retries, and idempotency in Milestone 5. Shared worker/domain code belongs in `packages/backend/src/finguard/worker`.
# Document worker

The `worker` Compose service runs `python -m finguard.worker.main`. It polls the configured SQS queue, verifies the object, transitions the tenant-scoped document to `stored`, runs OCR, and persists raw OCR blocks separately from normalized fields and confidence scores. Repeated jobs reuse an active run or no-op after a successful run. It deletes messages only after success; failures remain visible to SQS retries and its configured DLQ.

`OCR_PROVIDER=mock` selects deterministic invoice, PO, GRN, incomplete, or failure fixtures. `OCR_PROVIDER=textract` selects asynchronous Amazon Textract text detection with bounded polling and an idempotency token tied to the extraction run. The worker uses Boto3 with `S3_ENDPOINT_URL`, `SQS_ENDPOINT_URL`, and the queue URLs from environment configuration. In AWS, omit the endpoint URLs and provide task-role permissions for the private bucket and queues plus Textract start/get permissions.
