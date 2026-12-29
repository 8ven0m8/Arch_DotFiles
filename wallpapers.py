#!/usr/bin/env python3
"""Download the wallpapers from where they were published.

  ./wallpapers.py                  all of them (about 900 MB)
  ./wallpapers.py Ocean Sakura     only these folders
  ./wallpapers.py --list           show the folders

They go to ~/.config/backgrounds. Pictures that are already there are skipped.
"""
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.expanduser("~/.config/backgrounds")


def download(url, path):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"})
    with urllib.request.urlopen(request, timeout=90) as r:
        data = r.read()
        if len(data) != int(r.headers.get("Content-Length") or len(data)):
            raise OSError("incomplete download")
    with open(path + ".part", "wb") as f:
        f.write(data)
    os.replace(path + ".part", path)


def main():
    with open(HERE + "/wallpapers.json", encoding="utf-8") as f:
        folders = json.load(f)
    wanted = sys.argv[1:]
    if wanted == ["--list"]:
        for name, pictures in folders.items():
            print(f"{name:12} {len(pictures)} pictures, {sum(p['size'] for p in pictures) / 1e6:.0f} MB")
        return
    unknown = [n for n in wanted if n not in folders]
    if unknown:
        sys.exit(f"No folder called {', '.join(unknown)}. There are: {', '.join(folders)}")
    failed = []
    for name in wanted or folders:
        os.makedirs(f"{TARGET}/{name}", exist_ok=True)
        for i, picture in enumerate(folders[name], 1):
            path = f"{TARGET}/{name}/{picture['file']}"
            print(f"\r\033[K{name} {i}/{len(folders[name])}  {picture['file']}", end="", flush=True)
            if os.path.exists(path):
                continue
            for attempt in range(3):
                try:
                    download(picture["url"], path)
                    time.sleep(0.4)  # be kind to the server
                    break
                except OSError as e:
                    error = e
                    time.sleep(3 * (attempt + 1))
            else:
                failed.append(f"{picture['file']}: {error}  ({picture['page']})")
        print()
    if failed:
        sys.exit("Could not download:\n  " + "\n  ".join(failed))


if __name__ == "__main__":
    main()
