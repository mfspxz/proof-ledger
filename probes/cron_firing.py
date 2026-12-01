#!/usr/bin/env python3
"""Probe: exchange */5 cron is firing. PASS if health_observations has a row
newer than 12 minutes. Used by pl verify (typed command probe)."""
import json, sys, urllib.request, datetime
sys.path.insert(0, "/opt/hatch/skills/skill-creator/bin")
from dynamic_credentials import add_surrogate_to_request, ensure_allowed_url, read_json_response
API = "https://api.cloudflare.com/client/v4"
HOSTS = ["api.cloudflare.com"]

def main():
    url = API + "/accounts/243aabef9144fd3b8dd334cb19319e75/d1/database/0ea89801-9b0a-4efa-9d2f-170d7d285e69/query"
    ensure_allowed_url(url, HOSTS)
    body = {"sql": "SELECT MAX(observed_at) m FROM health_observations", "params": []}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    add_surrogate_to_request(req, "custom.cloudflare", allowed_hosts=HOSTS)
    with urllib.request.urlopen(req, timeout=30) as r:
        res = read_json_response(r)
    mx = (res.get("result") or [{}])[0].get("results", [{}])[0].get("m")
    if not mx:
        print("no observations");
        return 1
    latest = datetime.datetime.strptime(mx, "%Y-%m-%d %H:%M:%S").replace(tzinfo=datetime.timezone.utc)
    age = (datetime.datetime.now(datetime.timezone.utc) - latest).total_seconds()
    print(f"latest={mx} age_s={int(age)}")
    return 0 if age < 720 else 1

sys.exit(main())
