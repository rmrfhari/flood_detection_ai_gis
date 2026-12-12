import json
import urllib.request

url = "https://earth-search.aws.element84.com/v1/search"
payload = {
    "collections": ["sentinel-2-l2a"],
    "bbox": [80.52, 16.44, 80.70, 16.56],
    "datetime": "2025-11-01T00:00:00Z/2026-02-28T23:59:59Z",
    "query": {"eo:cloud_cover": {"lt": 10}},
    "limit": 10,
}
req = urllib.request.Request(
    url,
    data=json.dumps(payload).encode("utf-8"),
    headers={"Content-Type": "application/json", "Accept": "application/json"},
    method="POST",
)
with urllib.request.urlopen(req, timeout=20) as resp:
    data = json.loads(resp.read().decode("utf-8"))
    feats = data.get("features", [])
    print("Found scenes:", len(feats))
    for f in feats:
        props = f["properties"]
        print(
            f["id"],
            props.get("datetime"),
            "cloud:",
            props.get("eo:cloud_cover"),
            "assets:",
            [k for k in ("blue", "green", "red", "nir", "scl") if k in f["assets"]],
        )
