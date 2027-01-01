"""Posts what is left behind in the Sonarr and Radarr download folders to Discord.

It only reports. Nothing is deleted, and the media share is mounted read-only.
"""

import json
import os
import time
import urllib.request

# TODO: rename movies to radarr. Other places use the folder name too, so they
# have to change at the same time.
FOLDERS = ["/Media/sonarr", "/Media/movies"]
REVIEW_DAYS = 7
DELETE_DAYS = 30
MESSAGE_LIMIT = 1900  # Discord allows 2000 characters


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


def section(title, items):
    if not items:
        return []
    total = human(sum(size for _, size, _ in items))
    lines = [f"{title}: {len(items)} items, {total}"]
    for days, size, name in sorted(items, reverse=True):
        lines.append(f"  {int(days):>4} days  {human(size):>9}  {name[:150]}")
    return lines + [""]


def send(lines):
    """Split the report over as many messages as it needs."""
    message = ""
    for line in lines + [None]:
        if line is None or len(message) + len(line) > MESSAGE_LIMIT:
            request = urllib.request.Request(
                os.environ["DISCORD_WEBHOOK"],
                json.dumps({"content": f"```\n{message}```"}).encode(),
                # Discord refuses Python's own user agent
                {"Content-Type": "application/json", "User-Agent": "old-downloads"},
            )
            urllib.request.urlopen(request, timeout=30).close()
            time.sleep(1)  # Stay under Discord's rate limit
            message = ""
        if line is not None:
            message += line.replace("`", "'") + "\n"


def main():
    now = time.time()
    review, delete, missing = [], [], []
    for folder in FOLDERS:
        if not os.path.isdir(folder):
            missing.append(f"Folder {folder} was not found, so it wasn't checked.")
            continue
        for name in os.listdir(folder):
            path = os.path.join(folder, name)
            newest, size = age_and_size(path)
            days = (now - newest) / 86400
            item = (days, size, os.path.relpath(path, "/Media"))
            if days > DELETE_DAYS:
                delete.append(item)
            elif days > REVIEW_DAYS:
                review.append(item)

    report = missing + section(f"WOULD BE DELETED (over {DELETE_DAYS} days)", delete)
    report += section(f"TO REVIEW (over {REVIEW_DAYS} days)", review)
    print("\n".join(report) or "Nothing old found")
    if report:
        send(["Old Sonarr and Radarr downloads. Nothing has been deleted.", ""] + report)


if __name__ == "__main__":
    main()
