"""Validate the release notes and publish a new stable version from main."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "custom_components/wohnzimmer_adb/manifest.json"


def version_key(tag):
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", tag):
        raise ValueError(f"Expected a stable X.Y.Z version, got {tag!r}")
    return tuple(map(int, tag.split(".")))


def release_notes(version, changelog):
    version_key(version)
    sections = re.split(r"^##[ \t]+(.+?)\s*$", changelog, flags=re.MULTILINE)
    if sections[1::2].count(version) != 1 or sections[1] != version:
        raise ValueError(f"Expected exactly one top entry '## {version}' in CHANGELOG.md")
    notes = sections[2].strip()
    if not notes:
        raise ValueError(f"No release notes for {version}")
    return notes


def api(endpoint):
    repo = os.environ["GITHUB_REPOSITORY"]
    return json.loads(subprocess.check_output(["gh", "api", f"repos/{repo}/{endpoint}"]))


def publish(version, notes):
    sha = os.environ["GITHUB_SHA"]
    if api("commits/main")["sha"] != sha:
        print("A newer commit is on main. Skipping this run.")
        return
    releases = api("releases?per_page=100")
    stable = [r["tag_name"].removeprefix("v") for r in releases
              if not r["draft"] and not r["prerelease"]]
    if stable and version_key(version) <= max(map(version_key, stable)):
        print(f"Version {version} is already published or superseded.")
        return
    if any(r["tag_name"].removeprefix("v") == version for r in releases):
        raise ValueError(f"A draft or prerelease already exists for {version}")
    if any(t["ref"] == f"refs/tags/{version}" for t in api(f"git/matching-refs/tags/{version}")):
        raise ValueError(f"Tag {version} already exists. Review it before publishing.")
    subprocess.run(
        ["gh", "release", "create", version, "--target", sha, "--latest",
         "--title", f"Android TV – MediaSession & Remote {version}", "--notes-file", "-"],
        input=notes + "\n", encoding="utf-8", check=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    version = json.loads(MANIFEST.read_text(encoding="utf-8"))["version"]
    notes = release_notes(version, (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    print(f"Release {version} has matching notes.")
    if args.publish:
        publish(version, notes)
