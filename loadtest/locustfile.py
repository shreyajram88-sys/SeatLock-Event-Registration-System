"""Browsing load: list, search and open events, with no pause between requests."""

import random

from locust import FastHttpUser, constant, task


class Browser(FastHttpUser):
    wait_time = constant(0)

    def on_start(self):
        page = self.client.get("/api/events?page_size=100", name="list").json()
        self.ids = [event["id"] for event in page["results"]]

    @task(3)
    def list_events(self):
        self.client.get("/api/events", name="list")

    @task(1)
    def search(self):
        self.client.get("/api/events?search=Browse", name="search")

    @task(2)
    def detail(self):
        self.client.get(f"/api/events/{random.choice(self.ids)}", name="detail")
