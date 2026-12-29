import time
import requests

URL = "https://api.placefinder.example/v2/geocode"


def locate(address, tries=3):
    for _ in range(tries):
        r = requests.get(URL, params={"q": address}, timeout=5)
        if r.status_code == 200:
            return r.json()["point"]
        time.sleep(0.5)
    return None
