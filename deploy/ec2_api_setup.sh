#!/usr/bin/env bash
# Run ON the EC2 instance (Amazon Linux 2023) to start the scoring API.
#
# Usage:  MODEL_BUCKET=my-bucket ./deploy/ec2_api_setup.sh
#
# The trained model is not in git, so it is uploaded once from the training
# machine to S3 (see docs/DEPLOY.md) and downloaded here. The instance needs an
# IAM role that can read that bucket; no keys are stored on the machine.
set -euo pipefail
: "${MODEL_BUCKET:?set MODEL_BUCKET}"

sudo dnf install -y docker git
sudo systemctl enable --now docker

cd "$(dirname "$0")/.."
aws s3 sync "s3://$MODEL_BUCKET/registry" models/registry

sudo docker build -t uplift-api .
sudo docker rm -f uplift-api 2>/dev/null || true
# --restart: comes back after a reboot or crash. Port 80 so CloudFront can reach it.
sudo docker run -d --name uplift-api --restart unless-stopped -p 80:8000 uplift-api

sleep 5
curl -fsS localhost/health && echo " <- API is up"
