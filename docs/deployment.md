# Deploying for free: Render and Neon

**Status:** deployed on 25 December 2026 at https://seatlock-cdgz.onrender.com.

One free Render web service runs both the API and the email worker. Render's free Key Value store is Redis. Neon holds the database.

## What the free tier means

- Search uses words only (`SEMANTIC_SEARCH=0`): the embedding model [doesn't fit in 512 MB](performance.md#search-and-memory).
- The service sleeps after 15 minutes without traffic and takes about a minute to wake. Queued email waits until then.
- Emails are only written to the log, **including the recipient's address**, so don't invite real users to this demo. Free Render services block the usual mail ports.
- Neon's free plan has a monthly compute allowance, and the email sweep keeps the database awake whenever the service is awake. Don't use an uptime pinger to stop the service sleeping: it could use up the allowance.
- Choose the same region for Neon and Render. Otherwise every query crosses the distance between them.
- Render's Key Value store keeps data in memory only. Nothing is lost that matters: emails are queued in the database, and rate-limit counts can reset.
- Published benchmark figures come from local runs, not from this deployment.

Free plan terms change; check [Render](https://render.com/docs/free) and [Neon](https://neon.com/pricing) before relying on them.

## Steps

1. Create a Neon account and a project with PostgreSQL 17. Under **Connect**, turn connection pooling **off** and note the host, database, user and password.
2. Create a Render account. Choose **New > Blueprint** and select this repository. Render reads `render.yaml`.
3. When asked, enter `POSTGRES_HOST`, `POSTGRES_DB`, `POSTGRES_USER` and `POSTGRES_PASSWORD` from Neon. Never commit these.
4. Wait for the deploy. Migrations run on every start.

If you give Render the repository's public address instead of connecting your GitHub account, pushes don't deploy by themselves. Use **Manual Deploy** on the service.

## Check it

Replace the address with yours.

```powershell
curl.exe -i https://seatlock.onrender.com/healthz
curl.exe -i https://seatlock.onrender.com/readyz
```

Then open `/api/docs`, sign up, log in and register for an event.

### Check the proxy count (required before sharing the address)

Rate limits identify callers by address, and `NUM_PROXIES` says how many proxies add to `X-Forwarded-For` on the way in. On Render it was measured as 3 (on 25 December 2026). Too low, and many users share one limit. Too high, and callers can forge their address. Check it again if Render's network changes.

1. Open `/api/events` in your browser, then find that request's line in Render's **Logs**. Note `forwarded_hops`.
2. Set `NUM_PROXIES` to that number in the service's **Environment** tab, and in `render.yaml` so a later sync doesn't undo it.
3. Check the limit: send 11 wrong logins within a minute. The 11th must return 429.
4. Check it can't be forged: repeat with a made-up `X-Forwarded-For` header that changes each time. The 11th must still return 429.
5. Check it isn't shared (not yet done for this deployment): straight away, try once from another network, such as a phone on mobile data. It should return 401, not 429.

## Make yourself an organizer

Free Render services have no shell, so run the command on your computer against Neon. In a new PowerShell window in the project folder, with your virtual environment active:

```powershell
$env:POSTGRES_HOST = "<neon host>"
$env:POSTGRES_DB = "<neon database>"
$env:POSTGRES_USER = "<neon user>"
$env:POSTGRES_PASSWORD = Read-Host "Neon password"
$env:POSTGRES_SSLMODE = "require"
python manage.py make_organizer you@example.com
```

Close that window afterwards, so later commands don't reach the live database.
