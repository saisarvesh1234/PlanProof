"""Rebuild local pilot from CC BY 4.0 YouNiverse v1.1, first 100 MiB."""

import csv
import gzip
import hashlib
import json
import urllib.request
from datetime import date
from pathlib import Path

root = Path("data")
root.mkdir(exist_ok=True)
url = "https://zenodo.org/records/4650046/files/"


def download(filename, key, size=None):
    path = root / key
    if not path.exists():
        req = urllib.request.Request(
            url + filename, headers={"Range": f"bytes=0-{size - 1}"} if size else {}
        )
        with urllib.request.urlopen(req, timeout=180) as response:
            data = response.read(size or 7000000)
        if size and len(data) != size:
            raise RuntimeError("Incomplete range")
        path.write_bytes(data)
    return path


channels = download("df_channels_en.tsv.gz", "channels.gz")
videos = download("yt_metadata_en.jsonl.gz", "videos.gz", 104857600)
assert (
    hashlib.md5(channels.read_bytes()).hexdigest() == "aa4d90892aeaae40089b5825c87607c8"
)
assert videos.stat().st_size == 104857600
with gzip.open(channels, "rt", encoding="utf8") as f:
    followers = {
        row["channel"]: row["subscribers_cc"]
        for row in csv.DictReader(f, delimiter="\t")
    }
rows = []
total = 0
with gzip.open(videos) as f:
    try:
        for line in f:
            a = json.loads(line)
            total += 1
            creator = a["channel_id"]
            if creator not in followers or (a["upload_date"] or "") < "2017-10-01":
                continue
            rows.append(
                [
                    creator,
                    a["display_id"],
                    a["upload_date"][:10],
                    a["title"],
                    a["view_count"],
                    followers[creator],
                    a["crawl_date"][:10],
                ]
            )
    except EOFError:
        pass  # Intentional range ends mid gzip member
last = creator
path = root / "pilot.csv"
with path.open("w", encoding="utf8", newline="") as f:
    out = csv.writer(f)
    out.writerow(
        ["creator", "post", "date", "caption", "views", "followers", "snapshot"]
    )
    out.writerows(r for r in rows if r[0] != last)
meta = {
    "source": url,
    "license": "CC BY 4.0",
    "retrieved": str(date.today()),
    "first_bytes": videos.stat().st_size,
    "sha256": hashlib.sha256(videos.read_bytes()).hexdigest(),
    "complete_lines": total,
    "exported": sum(r[0] != last for r in rows),
    "gaps": "Partial compressed prefix. Last channel excluded. From October 2017. No comments, profile names or descriptions.",
}
(root / "source.json").write_text(json.dumps(meta, indent=2))
print(meta)
