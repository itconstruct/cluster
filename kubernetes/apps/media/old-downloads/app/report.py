"""Posts a summary of what is left behind in the Sonarr and Radarr download folders to Discord.

It only reports. Nothing is deleted, and the media share is mounted read-only.
The names of the items are in the job's log.
"""

import json
import os
import time
import urllib.request

# TODO: rename movies to radarr. Other places use the folder name too, so they
# have to change at the same time.
FOLDERS = {"Sonarr": "/Media/sonarr", "Radarr": "/Media/movies"}
REVIEW_DAYS = 7
DELETE_DAYS = 30
RED = 0x992D22  # The same red as a firing Alertmanager alert


def age_and_size(path):
    """Days since anything in the item last changed, and its total size.

    The newest change counts, because unpacked files can keep an old date.
    """
    stat = os.lstat(path)
    newest, size = stat.st_mtime, 0
    if not os.path.isdir(path) or os.path.islink(path):
        size = stat.st_size
    else:
        with os.scandir(path) as entries:
            for entry in entries:
                changed, entry_size = age_and_size(entry.path)
                newest, size = max(newest, changed), size + entry_size
    return newest, size


def human(size):
    return f"{size / 1e9:.1f} GB" if size >= 1e8 else f"{size / 1e6:.1f} MB"


def summary(title, items):
    """The number of items and their total size, then the oldest one."""
    if not items:
        return ""
    print(title)
    for days, size, name in sorted(items, reverse=True):
        print(f"  {int(days):>4} days  {human(size):>9}  {name}")
    days, size, _ = max(items)
    total = human(sum(size for _, size, _ in items))
    return (
        f"{title}: {len(items)} items, {total}\n"
        f"- Oldest: {int(days)} days, {human(size)}"
    )


def check(folder):
    if not os.path.isdir(folder):
        return f"Folder {folder} was not found, so it wasn't checked."
    now = time.time()
    review, delete = [], []
    for name in os.listdir(folder):
        newest, size = age_and_size(os.path.join(folder, name))
        days = (now - newest) / 86400
        if days > DELETE_DAYS:
            delete.append((days, size, name))
        elif days > REVIEW_DAYS:
            review.append((days, size, name))
    lists = [
        summary(f"WOULD BE DELETED (over {DELETE_DAYS} days)", delete),
        summary(f"TO REVIEW (over {REVIEW_DAYS} days)", review),
    ]
    return "\n\n".join(filter(None, lists))


def send(fields):
    embed = {"title": "Old downloads to clean up", "color": RED, "fields": fields}
    request = urllib.request.Request(
        os.environ["DISCORD_WEBHOOK"],
        json.dumps({"embeds": [embed]}).encode(),
        # Discord refuses Python's own user agent
        {"Content-Type": "application/json", "User-Agent": "old-downloads"},
    )
    urllib.request.urlopen(request, timeout=30).close()


def main():
    fields = []
    for app, folder in FOLDERS.items():
        print(f"{app}: {folder}")
        if text := check(folder):
            fields.append({"name": app, "value": text})
    if fields:
        send(fields)
    else:
        print("Nothing old found")


if __name__ == "__main__":
    main()
