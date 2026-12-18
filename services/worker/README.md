# Worker process

The worker process will be added with SQS consumption, retries, and idempotency in Milestone 5. Shared worker/domain code belongs in `packages/backend/src/finguard/worker`.
# Document worker

The `worker` Compose service runs `python -m finguard.worker.main`. It polls the configured SQS queue, verifies that the object exists, and atomically transitions a tenant-scoped `queued` document to `stored`. It deletes messages only after successful handling; failures remain visible to SQS retries and its configured DLQ. DLQ messages mark matching queued documents as failed without logging message contents.

The worker uses Boto3 with `S3_ENDPOINT_URL`, `SQS_ENDPOINT_URL`, and the queue URLs from environment configuration. In AWS, omit the endpoint URLs and provide task-role permissions for the private bucket and queues.
