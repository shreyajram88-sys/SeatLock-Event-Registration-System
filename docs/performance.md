# Performance

Measured on 2026-12-24, on one laptop: Intel Core i7-14650HX, 23.6 GB RAM, Windows 11, with Docker Desktop (24 CPUs, 11.5 GB). The load generator ran on the same machine, so it competed with the server for CPU. These are local figures, not the speed of a hosted deployment.

Rate limiting and debug mode were off.

## Before and after

"Before" is Django's development server (`runserver`), a new database connection per request. "After" is gunicorn with 2 processes of 8 threads and reused connections.

### Registration burst: many users, one event with 100 seats

Every user sends one request at the same moment.

| Users | Server | Errors | Confirmed | Waitlisted | p50 | p95 | p99 |
|---|---|---|---|---|---|---|---|
| 100 | before | 0 | 100 | 0 | 2.5 s | 3.7 s | 3.8 s |
| 100 | after | 0 | 100 | 0 | 0.8 s | 1.3 s | 1.3 s |
| 500 | before | **148** | 100 | 252 | 3.9 s | 15.8 s | 29.0 s |
| 500 | after | 0 | 100 | 400 | 2.5 s | 4.2 s | 4.6 s |
| 1,000 | before | **708** | 100 | 192 | 5.7 s | 7.0 s | 15.5 s |
| 1,000 | after, run 1 | 0 | 100 | 900 | 4.0 s | 7.0 s | 7.3 s |
| 1,000 | after, run 2 | 0 | 100 | 900 | 3.4 s | 6.7 s | 7.0 s |
| 1,000 | after, run 3 | 0 | 100 | 900 | 7.7 s | 14.0 s | 14.4 s |

No run oversold: confirmed registrations never passed 100.

Runs vary: the slowest 1,000-user run took about twice as long as the others. Latency percentiles include failed requests, so the "before" rows at 500 and 1,000 users mix in errors. "Before" was run once per size.

The "before" errors were HTTP 500s. The development server starts a thread for every request, and each opens its own database connection, so it ran past PostgreSQL's limit of 100. Gunicorn has a fixed number of threads, so extra requests wait instead. All registrations for one event take turns on its row lock, which is why latency grows with the size of the burst.

### Browsing: 50 users for 60 seconds, no pause between requests

About 200 events: half list requests, a third event details, a sixth searches.

| Server | Requests/s | Errors | p50 | p95 | p99 |
|---|---|---|---|---|---|
| before | 181 | 0 | 270 ms | 380 ms | 470 ms |
| after | 406 | 0 | 120 ms | 210 ms | 240 ms |

## Search and memory

Measured on 24 December 2026, running the free-tier start script (API and worker together) in a local container limited to 512 MB, with 211 events.

| Setting | Peak memory | Result |
|---|---|---|
| Semantic search on, 2 web processes | 512 MB (the limit) | a web process was killed for running out of memory |
| Semantic search on, 1 web process | 512 MB (the limit) | a web process and a worker process were killed |
| Semantic search off | 302 MB | no processes killed |

So `render.yaml` sets `SEMANTIC_SEARCH=0`: the free deployment searches by words only.

With the model on and one web process, one search at a time took 19 ms (median) and 16 at once took 106 ms. This is on a laptop (i7-14650HX), not on free hosting.

## Run it yourself

In Windows PowerShell, with the requirements from `requirements-dev.txt` installed:

```powershell
$env:RATE_LIMITS_ENABLED = "0"
docker compose up -d --build --wait
docker compose exec -T api python manage.py seed_loadtest --events 200 | Out-Null
locust -f loadtest/locustfile.py --headless -u 50 -r 50 -t 60s --host http://127.0.0.1:8000
docker compose exec -T api python manage.py seed_loadtest --users 1000 --capacity 100 | Set-Content -Encoding ascii seed.json
python loadtest/burst.py seed.json
```

`seed.json` holds access tokens for the test users. It is ignored by git; delete it afterwards.

## Query plans

`loadtest/explain.py` loads 10,000 events, 100,000 registrations, 20,000 users and 105,000 queued emails (5,000 unsent), then runs `EXPLAIN (ANALYZE, BUFFERS)` on the main queries. Times are execution times on the laptop above.

| Query | Before | After | Plan and change |
|---|---|---|---|
| Event list, first page | 0.04 ms | 0.04 ms | Already uses the `(date_time, id)` index. No change. |
| Event search | 5.2 ms | 0.13 ms | Read every upcoming event. Added trigram (`pg_trgm`) indexes on title, description and location. |
| My registrations | 0.05 ms | 0.07 ms | Already uses the `(user_id, status)` index. No change. |
| Next on the waitlist | 0.03 ms | 0.03 ms | Already uses the queue index. No change. |
| Next email to send | 9.7 ms | 0.03 ms | Read past all 100,000 sent rows, and would slow as they pile up. Replaced the index with one on unsent rows in send order. |

These are the page queries only. The event list also counts all matches for pagination, which costs more: about 1 ms for the plain list and 2 to 4 ms for a search matching many events. The search figure above is for a rare word.

Limits: trigram indexes make writing events a little slower, do nothing for searches shorter than three characters, and freshly added events are only searched this fast once PostgreSQL has vacuumed the table.
