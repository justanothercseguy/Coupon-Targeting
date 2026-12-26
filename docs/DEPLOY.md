# Deploying (free)

## Free: Render (API) + Vercel (site) + Supabase (storage)

```
browser ──https──> Vercel (the static site, web/)
        ──https──> Render free web service (Docker: FastAPI, this repo's Dockerfile)
                        └── copies accounts / added shops / plans to ──> Supabase Storage (private bucket)
```

Everything is on free plans; none of the steps asks for a card. What "free" means here
(checked December 2026):

- **Render free web service** ([docs](https://render.com/docs/free)): 512 MB memory, 0.1 CPU,
  750 hours a month. It **sleeps after 15 minutes without visitors** and takes about a minute
  to wake; the sign-in page says "Waking the server up" meanwhile. Files written on the
  server are **lost on every restart**, which is why the private data is mirrored to Supabase.
  The limits in `render.yaml` keep the app inside 512 MB: measured peak 365 MB while training
  a shop on 100,000 rows and planning 50,000 customers (≈200 MB at rest). With 0.1 CPU, adding
  a shop or a big plan takes longer than on a laptop.
- **Vercel Hobby** ([docs](https://vercel.com/docs/plans/hobby)): free static hosting.
- **Supabase free** ([pricing](https://supabase.com/pricing)): 1 GB file storage, 50 MB per
  file, 2 active projects. A free project is **paused after a week of low activity**; resume it
  from the Supabase dashboard (data is kept). If Supabase isn't reachable, the API still starts,
  with only what's on the server.

What goes where: the built-in example shops and their models are in the repo (in the image).
Accounts (hashed passwords only), shops you add, plans and results go to `models/private` on
the server and to the private Supabase bucket `uplift-private` (created automatically). The
Supabase key is entered only in Render's settings; the website never sees it.

### Steps (about 15 minutes, after you've pushed to GitHub)

**1. Supabase: get the storage key**
1. supabase.com → **New project** → name it `coupon-uplift`, let it generate a database
   password, pick a region near you → **Create new project**. Wait until it's ready.
2. **Project Settings** (gear) → **API Keys**. Copy a **secret key** (`sb_secret_…`; create one
   if there's none) or, under *Legacy API keys*, the **service_role** key. Keep it private.
3. **Project Settings → Data API** (or the project's home page): copy the **Project URL**
   (`https://<id>.supabase.co`).

**2. Render: the API**
1. render.com → **New** → **Blueprint** → connect GitHub if asked → pick this repository →
   **Connect**. Render reads `render.yaml` (one free web service, `coupon-uplift-api`).
2. It asks for the values marked `sync: false`:
   - `UPLIFT_CORS_ORIGINS`: leave as `https://example.com` for now (you'll set the Vercel
     address in step 4).
   - `SUPABASE_URL`: the Project URL. `SUPABASE_SERVICE_KEY`: the key from step 1.
   - `UPLIFT_SIGNUP_CODE`: leave empty for open sign-up, or set a code to make it invite-only.
3. **Apply**. The first build takes a few minutes. When it says *Live*, open
   `https://<your-service>.onrender.com/health`: it should show the model version.
   Copy the `https://<your-service>.onrender.com` address.

**3. Vercel: the site**
1. vercel.com → **Add New… → Project** → import this repository.
2. **Root Directory** → `web` (Vercel detects Vite; `web/vercel.json` sets the build).
3. **Environment Variables** → `VITE_API_URL` = the Render address from step 2 (no slash at the end).
4. **Deploy**. Copy the site address, e.g. `https://coupon-uplift.vercel.app`.

**4. Allow the site to call the API**
Render → the service → **Environment** → set `UPLIFT_CORS_ORIGINS` to the Vercel address
(exactly, no slash at the end; several addresses can be separated by commas) → **Save changes**
(it redeploys).

**5. Check**
Open the Vercel address, wait for the server to wake, create an account, then on **Plan a
campaign** press **Use a sample list** and **Make the plan**. To check that data survives a
restart: Render → the service → **Manual Deploy → Restart service**, then sign in again; your
account and plans should still be there.

Every push to GitHub redeploys both automatically.

## Running the API with Docker anywhere

The Docker image runs anywhere:
`docker build -t uplift-api . && docker run -p 8000:8000 -v $PWD/models/private:/app/models/private uplift-api`
(the mounted folder keeps accounts, added shops and plans between restarts).
The site is static files (`web/dist`) and can be hosted on any static host.

## Checked before writing this

- Memory on the free plan's limits (same settings as `render.yaml`): the API uses about
  200 MB at rest; adding a shop from a 100,000-row campaign and planning 60,000 customers
  (capped to 50,000) peaked at 365 MB, under the 512 MB of Render's free plan.
- The Supabase copy was tested against a fake storage service (`tests/test_shops.py`):
  files written by the API are uploaded, come back after the server's folder is wiped, and
  deleting a shop removes its files. It hasn't been run against a real Supabase project yet.
- Not yet run on Render or Vercel themselves: that needs your accounts.
