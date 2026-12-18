#!/bin/sh
set -eu

AWS_CLI=${AWS_CLI:-awslocal}
ENDPOINT=${LOCALSTACK_ENDPOINT_URL:-http://localhost:4566}
REGION=${AWS_DEFAULT_REGION:-ap-south-1}
BUCKET=${S3_BUCKET:-finguard-documents}
MAIN_QUEUE=finguard-document-jobs
DLQ=finguard-document-jobs-dlq

aws_cmd() {
  if [ "$AWS_CLI" = "aws" ]; then
    "$AWS_CLI" --endpoint-url "$ENDPOINT" "$@"
  else
    "$AWS_CLI" "$@"
  fi
}

if ! aws_cmd s3api head-bucket --bucket "$BUCKET" >/dev/null 2>&1; then
  if [ "$REGION" = "us-east-1" ]; then
    aws_cmd s3api create-bucket --bucket "$BUCKET" >/dev/null
  else
    aws_cmd s3api create-bucket --bucket "$BUCKET" \
      --create-bucket-configuration "LocationConstraint=$REGION" >/dev/null
  fi
fi
aws_cmd s3api put-public-access-block --bucket "$BUCKET" \
  --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws_cmd s3api put-bucket-cors --bucket "$BUCKET" --cors-configuration \
  '{"CORSRules":[{"AllowedOrigins":["http://localhost:3000","http://localhost:8000"],"AllowedMethods":["PUT","GET"],"AllowedHeaders":["content-type","x-amz-*"],"ExposeHeaders":["ETag"],"MaxAgeSeconds":3000}]}'

DLQ_URL=$(aws_cmd sqs create-queue --queue-name "$DLQ" --query QueueUrl --output text)
DLQ_ARN=$(aws_cmd sqs get-queue-attributes --queue-url "$DLQ_URL" \
  --attribute-names QueueArn --query Attributes.QueueArn --output text)
REDRIVE=$(printf '{"deadLetterTargetArn":"%s","maxReceiveCount":"3"}' "$DLQ_ARN")
ESCAPED_REDRIVE=$(printf '%s' "$REDRIVE" | sed 's/"/\\"/g')
ATTRIBUTES=$(printf '{"RedrivePolicy":"%s","VisibilityTimeout":"300","ReceiveMessageWaitTimeSeconds":"10"}' "$ESCAPED_REDRIVE")
MAIN_QUEUE_URL=$(aws_cmd sqs create-queue --queue-name "$MAIN_QUEUE" --query QueueUrl --output text)
aws_cmd sqs set-queue-attributes --queue-url "$MAIN_QUEUE_URL" --attributes "$ATTRIBUTES"
