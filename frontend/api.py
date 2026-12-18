import os

import requests

API = os.environ.get("API_URL", "http://localhost:8000")


def get(path: str):
    r = requests.get(f"{API}{path}", timeout=60)
    r.raise_for_status()
    return r.json()


def post(path: str, json=None, data=None, files=None):
    r = requests.post(f"{API}{path}", json=json, data=data, files=files, timeout=180)
    if r.status_code >= 400:
        raise RuntimeError(r.json().get("detail", r.text))
    return r.json()


STATUS_LABEL = {
    "NEW": "New",
    "PLANNED": "Questions planned",
    "CALL_SENT": "Call link sent",
    "IN_CALL": "In call",
    "NO_ANSWER": "No answer",
    "COMPLETED": "Call completed",
    "PROFILE_READY": "Profile ready",
    "HR_DECIDED": "HR decided",
}

REQ_STATUS = {
    "confirmed": ("Confirmed", "green"),
    "clarified": ("Clarified in call", "blue"),
    "differs_from_cv": ("Differs from CV", "orange"),
    "not_discussed": ("Not discussed", "gray"),
}

CV_STATUS = {"confirmed": ("In CV", "green"), "unclear": ("Unclear in CV", "orange"), "missing": ("Not in CV", "red")}
