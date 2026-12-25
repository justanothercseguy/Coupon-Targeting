#!/usr/bin/env bash
# Build the website and upload it to S3, then refresh CloudFront.
#
# Usage:  SITE_BUCKET=my-bucket CF_DISTRIBUTION_ID=E123ABC ./deploy/deploy_site.sh
#
# The API is served through the same CloudFront distribution (see docs/DEPLOY.md),
# so the site calls it on its own domain: VITE_API_URL is left empty on purpose.
set -euo pipefail
: "${SITE_BUCKET:?set SITE_BUCKET}"
: "${CF_DISTRIBUTION_ID:?set CF_DISTRIBUTION_ID}"

cd "$(dirname "$0")/.."
python -m uplift.pipeline.export_web          # regenerate site data from results
cd web
npm ci
VITE_API_URL= npm run build

# Hashed assets can be cached for a year; index.html and data must stay fresh.
aws s3 sync dist/assets "s3://$SITE_BUCKET/assets" --delete \
    --cache-control "public,max-age=31536000,immutable"
aws s3 sync dist "s3://$SITE_BUCKET" --delete --exclude "assets/*" \
    --cache-control "public,max-age=300"
aws cloudfront create-invalidation --distribution-id "$CF_DISTRIBUTION_ID" --paths "/*"
