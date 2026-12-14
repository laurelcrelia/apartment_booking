import random
from datetime import date, timedelta

import requests
from locust import HttpUser, between, events, task

apartment_ids = []


@events.test_start.add_listener
def create_apartments(environment, **kwargs):
    """Every level uses the same 50 apartments; the first one creates them."""
    url = f"{environment.host}/api/apartments"
    apartment_ids[:] = [a["id"] for a in requests.get(url, timeout=10).json()]
    for n in range(len(apartment_ids), 50):
        res = requests.post(url, timeout=10,
                            json={"name": f"Load test {n}", "address": "Test street", "rooms": 2, "price": 50})
        res.raise_for_status()
        apartment_ids.append(res.json()["id"])


def random_stay():
    check_in = date(2030, 1, 1) + timedelta(days=random.randrange(10_000))
    return check_in.isoformat(), (check_in + timedelta(days=2)).isoformat()


class Guest(HttpUser):
    wait_time = between(1, 3)  # seconds a person pauses between clicks

    @task(3)  # three times as often as booking
    def list_apartments(self):
        self.client.get("/api/apartments", name="apartments: list")

    @task(3)
    def search(self):
        check_in, check_out = random_stay()
        self.client.get("/api/apartments", params={"from": check_in, "to": check_out},
                        name="apartments: search")

    @task(3)
    def list_bookings(self):
        self.client.get("/api/bookings", params={"apartment_id": random.choice(apartment_ids)},
                        name="bookings: list")

    @task(1)
    def book(self):
        check_in, check_out = random_stay()
        with self.client.post("/api/bookings", name="bookings: create", catch_response=True,
                              json={"apartment_id": random.choice(apartment_ids), "guest": "Load test",
                                    "check_in": check_in, "check_out": check_out}) as res:
            if res.status_code == 409:  # already booked: a correct answer, not a failure
                res.success()
