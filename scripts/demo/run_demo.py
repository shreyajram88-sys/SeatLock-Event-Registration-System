"""Play the demo against a local, empty copy of SeatLock and save what it answers.

Needs the two demo containers (seatlock-demo-api on port 8010 and its worker).
Writes results.json next to this file's output folder. Local use only.
"""

import concurrent.futures as futures
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

BASE = "http://127.0.0.1:8010"
PASSWORD = "s3cure-pass-91"  # The test fixtures' password; demo accounts only.
CONTAINER = "seatlock-demo-api"


def call(method, path, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, json.load(error)


def manage(*args):
    command = ["docker", "exec", CONTAINER, "python", "manage.py", *args]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


def account(email, name):
    call("POST", "/api/auth/register", {"email": email, "name": name, "password": PASSWORD})
    status, body = call("POST", "/api/auth/login", {"email": email, "password": PASSWORD})
    assert status == 200, body
    return body["access"]


def main(output):
    results = {}
    organizer = account("organizer@example.com", "Priya (organizer)")
    manage("make_organizer", "organizer@example.com")

    start = datetime.now(timezone.utc) + timedelta(days=20)
    events = [
        ("Python Bootcamp", "Chennai", "Two days of hands-on programming for beginners.", 2),
        ("Jazz Night", "Mumbai", "A quartet plays standards with an open jam.", 80),
        ("Sourdough Bread Class", "Bengaluru", "Knead dough and bake a crusty loaf.", 12),
        ("Sunrise Yoga", "Chennai", "Gentle stretches and breathing on the beach.", 30),
        ("Startup Pitch Evening", "Bengaluru", "Founders present ideas to investors.", 100),
    ]
    ids = {}
    for number, (title, location, description, capacity) in enumerate(events):
        status, body = call(
            "POST",
            "/api/events",
            {
                "title": title,
                "location": location,
                "description": description,
                "capacity": capacity,
                "date_time": (start + timedelta(days=number)).isoformat(),
            },
            organizer,
        )
        assert status == 201, body
        ids[title] = body["id"]

    bootcamp = ids["Python Bootcamp"]
    people = {
        name: account(f"{name.lower()}@example.com", name) for name in ["Asha", "Ben", "Chitra"]
    }
    registrations = {}
    for name, token in people.items():
        status, body = call("POST", f"/api/events/{bootcamp}/register", None, token)
        assert status == 201, body
        registrations[name] = body
    results["registrations"] = {n: r["status"] for n, r in registrations.items()}

    call("POST", f"/api/registrations/{registrations['Asha']['id']}/cancel", None, people["Asha"])
    _, mine = call("GET", "/api/registrations/me", token=people["Chitra"])
    results["after_cancel"] = mine["results"][0]["status"]

    # 50 different people, 5 seats, all at the same moment.
    _, body = call(
        "POST",
        "/api/events",
        {
            "title": "Capture the Flag Night",
            "location": "Chennai",
            "description": "A friendly hacking contest.",
            "capacity": 5,
            "date_time": (start + timedelta(days=9)).isoformat(),
        },
        organizer,
    )
    rush = body["id"]
    tokens = manage(
        "shell",
        "-c",
        "from accounts.models import User\n"
        "from rest_framework_simplejwt.tokens import AccessToken\n"
        "for i in range(50):\n"
        "    u = User.objects.create_user(email=f'rush{i}@example.com', name='Rush', password=None)\n"
        "    print(AccessToken.for_user(u))",
    )
    tokens = [line for line in tokens.splitlines() if line.startswith("eyJ")]
    assert len(tokens) == 50
    with futures.ThreadPoolExecutor(50) as pool:
        answers = list(
            pool.map(lambda t: call("POST", f"/api/events/{rush}/register", None, t), tokens)
        )
    statuses = [body.get("status") for _, body in answers]
    results["rush"] = {
        "people": 50,
        "seats": 5,
        "confirmed": statuses.count("confirmed"),
        "waitlisted": statuses.count("waitlisted"),
        "errors": sum(code >= 400 for code, _ in answers),
    }

    time.sleep(20)  # Lets the worker embed the events and send the emails.
    for key, query, mode in [("meaning", "learn to code", "semantic"), ("words", "learn to code", "keyword")]:
        status, body = call("GET", f"/api/events/search?q={query.replace(' ', '+')}&mode={mode}")
        assert status == 200 and body["mode"] == mode, body
        results[key] = [event["title"] for event in body["results"][:3]]

    logs = subprocess.run(
        ["docker", "logs", "seatlock-demo-worker"], capture_output=True, text=True
    )
    text = logs.stdout + logs.stderr
    # Each printed email is one JSON log line, with its line breaks written as \\n.
    results["emails_to_chitra"] = [
        line.split("Subject: ", 1)[1].split("\\n")[0]
        for line in text.splitlines()
        if "Subject: " in line and "To: chitra@example.com" in line
    ]
    results["ids"] = {"bootcamp": bootcamp, "rush": rush}

    with open(output, "w", encoding="utf-8") as file:
        json.dump(results, file, indent=2)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main(sys.argv[1])
