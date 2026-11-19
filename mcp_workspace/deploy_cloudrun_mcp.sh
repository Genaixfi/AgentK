#!/usr/bin/env bash
set -euo pipefail

SERVICE_NAME="holixtica"
REGION="us-east1"
PROJECT_ID=$(gcloud config get-value project 2>/dev/null || echo "vertex-ai-479205")
IMAGE_TAG="gcr.io/${PROJECT_ID}/${SERVICE_NAME}:latest"

cd "$(dirname "$0")"

echo "=== 1. Building Container Image Locally via Docker ==="
docker build -t "${IMAGE_TAG}" .

echo "=== 2. Authenticating Docker to Google Container Registry ==="
gcloud auth configure-docker --quiet

echo "=== 3. Pushing Container Image to GCR ==="
docker push "${IMAGE_TAG}"

echo "=== 4. Deploying to Cloud Run ==="
gcloud run deploy "${SERVICE_NAME}" \
  --image "${IMAGE_TAG}" \
  --region "${REGION}" \
  --platform managed \
  --allow-unauthenticated \
  --set-env-vars "CONTROLLER_DB_PATH=/app/data/controller.db" \
  --quiet

echo "=== Deployment Complete ==="
