# Deploying for free: Render and Neon

**Status:** these files have been checked in a local container limited to 512 MB. They have not yet been deployed to Render.

One free Render web service runs both the API and the email worker. Render's free Key Value store is Redis. Neon holds the database.

## What the free tier means

- The service sleeps after 15 minutes without traffic and takes about a minute to wake. Queued email waits until then.
- Emails are only written to the log. Free Render services block the usual mail ports.
- Render's Key Value store keeps data in memory only. Nothing is lost that matters: emails are queued in the database, and rate-limit counts can reset.
- Published benchmark figures come from local runs, not from this deployment.

Free plan terms change; check [Render](https://render.com/docs/free) and [Neon](https://neon.com/pricing) before relying on them.

## Steps

1. Create a Neon account and a project with PostgreSQL 17. Under **Connect**, turn connection pooling **off** and note the host, database, user and password.
2. Create a Render account. Choose **New > Blueprint** and select this repository. Render reads `render.yaml`.
3. When asked, enter `POSTGRES_HOST`, `POSTGRES_DB`, `POSTGRES_USER` and `POSTGRES_PASSWORD` from Neon. Never commit these.
4. Wait for the deploy. Migrations run on every start.

## Check it

Replace the address with yours.

```powershell
curl.exe -i https://seatlock.onrender.com/healthz
curl.exe -i https://seatlock.onrender.com/readyz
```

Then open `/api/docs`, sign up, log in and register for an event.

### Check the proxy count

Rate limits identify callers by address, and `NUM_PROXIES` says how many proxies sit in front. It is set to 1, which has not been confirmed for Render.

1. From your computer, send 11 wrong logins within a minute. The 11th should return 429.
2. Straight away, try from another network, such as a phone on mobile data. It should return 401. A 429 means everyone shares one limit: raise `NUM_PROXIES` by one and repeat.
3. Repeat step 1 while sending a made-up `X-Forwarded-For` header that changes each time. It must still return 429. If it doesn't, lower `NUM_PROXIES`.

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
