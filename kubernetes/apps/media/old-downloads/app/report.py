"""Posts what is left behind in the download folders to Discord.

It only reports. Nothing is deleted, and the media share is mounted read-only.
"""

import json
import os
import time
import urllib.request

# TODO: rename movies to radarr. Other places use the folder name too, so they
# have to change at the same time.
FOLDERS = {
    "Sonarr": "/Media/sonarr",
    "Radarr": "/Media/movies",
    "Downloads incomplete": "/Media/Downloads/incomplete",
    "Downloads complete": "/Media/Downloads/complete",
}
REVIEW_DAYS = 7
DELETE_DAYS = 30
RED = 0x992D22  # The same red as Alertmanager's alerts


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


def old_items(folder):
    """Age, size and name of everything over the review age, oldest first."""
    now = time.time()
    items = []
    for name in os.listdir(folder):
        try:
            newest, size = age_and_size(os.path.join(folder, name))
        except FileNotFoundError:
            continue  # SABnzbd moved or removed it just now, so it is in use
        days = (now - newest) / 86400
        if days > REVIEW_DAYS:
            items.append((days, size, name))
    return sorted(items, reverse=True)


def summary(title, items):
    if not items:
        return []
    total = human(sum(size for _, size, _ in items))
    days, size, _ = items[0]
    return [
        f"**{title}:** {len(items)} items, {total}",
        f"Oldest: {int(days)} days, {human(size)}",
    ]


def send(fields):
    embed = {
        "title": "Old downloads",
        "color": RED,
        "fields": fields,
        "footer": {"text": "Nothing was deleted. File names are in the job's log."},
    }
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
        if os.path.isdir(folder):
            items = old_items(folder)
            delete = [item for item in items if item[0] > DELETE_DAYS]
            review = [item for item in items if item[0] <= DELETE_DAYS]
            lines = summary(f"WOULD BE DELETED (over {DELETE_DAYS} days)", delete)
            lines += summary(f"TO REVIEW (over {REVIEW_DAYS} days)", review)
        else:
            items = []
            lines = [f"Folder {folder} was not found, so it wasn't checked."]
        if lines:
            fields.append({"name": app, "value": "\n".join(lines)})
        # The full list only goes to the log, to keep the message short
        print(app, *(lines or ["Nothing old found"]), sep="\n")
        for days, size, name in items:
            print(f"  {int(days):>4} days  {human(size):>9}  {name}")
    if fields:
        send(fields)


if __name__ == "__main__":
    main()
