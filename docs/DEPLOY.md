# Deploying to AWS

Nothing here has been run yet: it needs your AWS account. Everything is scripted
or listed so that the deploy takes about 30 minutes of clicking and two commands.

## Shape

```
browser ──https──> CloudFront ──/            ──> S3 bucket (the static site)
                              └─/score*, /health, /model ──http──> EC2 (Docker: FastAPI)
```

One CloudFront distribution serves both, so the site calls the API on its own
https domain. That avoids mixed-content errors (an https page calling an http
API) and means CORS is not needed in production.

## Cost (rough)

| Piece | Size | Cost |
|---|---|---|
| EC2 | t3.micro (1 GB RAM is enough: the model is 1.8 MB) | about $8/month, paid from free-plan credits on a new account |
| S3 + CloudFront | a few MB, low traffic | cents per month |

AWS accounts opened since 15 July 2025 get a free plan: up to $200 in credits, usable for
6 months or until the credits run out, whichever comes first
([AWS announcement](https://aws.amazon.com/about-aws/whats-new/2025/07/aws-free-tier-credits-month-free-plan)).
That covers this setup for the 6 months; after that it is roughly $8/month. Stop or terminate the
instance when you are not showing the project, and set a billing alert.

## Steps

1. **Model bucket.** Create a private S3 bucket (e.g. `uplift-models-<yourname>`) and upload
   the registry from the machine where the model was trained:
   `aws s3 sync models/registry s3://<model-bucket>/registry`
2. **Site bucket.** Create a second private S3 bucket for the website. Leave
   "Block all public access" on: CloudFront reads it through Origin Access Control.
3. **EC2.** Launch an Amazon Linux 2023 t3.micro with an IAM role allowed
   `s3:GetObject` and `s3:ListBucket` on the model bucket. In its security group, allow
   port 80 only from the CloudFront managed prefix list
   (`com.amazonaws.global.cloudfront.origin-facing`) and SSH only from your IP.
   On the instance:
   ```bash
   git clone <your repo> && cd uplift-coupons
   MODEL_BUCKET=<model-bucket> ./deploy/ec2_api_setup.sh
   ```
4. **CloudFront.** Create a distribution:
   - Default behaviour → the site bucket (Origin Access Control), default root object `index.html`.
   - Add a second origin: the EC2 public DNS name, HTTP only, port 80.
   - Add behaviours `/score*`, `/health` and `/model` → the EC2 origin, caching disabled,
     allowed methods GET/HEAD/OPTIONS/PUT/POST/PATCH/DELETE, origin request policy
     `AllViewerExceptHostHeader`.
5. **Site.** From your machine:
   `SITE_BUCKET=<site-bucket> CF_DISTRIBUTION_ID=<id> ./deploy/deploy_site.sh`
6. **Check.** Open the CloudFront URL, create an account, go to "Plan a campaign", press "Use a sample list"
   and "Make the plan": a plan should appear. `https://<cloudfront-domain>/health` should
   show the model version.

## Without AWS

The Docker image runs anywhere:
`docker build -t uplift-api . && docker run -p 8000:8000 -v $PWD/models/registry:/app/models/registry uplift-api`.
The site is static files (`web/dist`) and can be hosted on any static host.

## Checked before writing this

- The image was built and run in a sandbox: `/health` answers, and `/score` returned the
  same uplift, probabilities and segment as the precomputed scores on the website.
- A site build with an empty `VITE_API_URL` calls `/score` on its own domain.
