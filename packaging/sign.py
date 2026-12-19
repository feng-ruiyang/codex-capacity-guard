#!/usr/bin/env python3
"""Build a signed flat APT repository. Sign locally; never put private keys in Git."""
import argparse
from email.utils import formatdate
import gzip
from pathlib import Path
import shutil
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from build import build, sha256, PACKAGE, PORTABLE, EPOCH

KEY = "19F396E946B244D0E44B3C8ED8920E648EC0797A"
URI = "https://raw.githubusercontent.com/feng-ruiyang/codex-capacity-guard/apt/"


def gpg(*args):
    return subprocess.check_output(["gpg","--batch","--no-tty",*args])


def sign(path, target, inline=False):
    style = "--clearsign" if inline else "--detach-sign"
    result = gpg("--local-user",KEY,"--digest-algo","SHA256","--armor","--output","-",style,str(path))
    target.write_bytes(result)


def publish(repo, release):
    repo.mkdir(parents=True, exist_ok=True)
    control = build(release)
    public = gpg("--export-options","export-minimal","--armor","--export",KEY)
    if not public.startswith(b"-----BEGIN PGP PUBLIC KEY BLOCK-----"):
        raise ValueError("Missing signing key")
    deb = (release / PACKAGE).read_bytes()
    pool = repo / "pool"
    pool.mkdir(exist_ok=True)
    dest = pool / PACKAGE
    if dest.exists() and dest.read_bytes() != deb:
        raise ValueError("Refusing to change a published package. Bump VERSION.")
    dest.write_bytes(deb)
    index = (control + f"Filename: pool/{PACKAGE}\nSize: {len(deb)}\nSHA256: {sha256(deb)}\n\n").encode()
    meta = ("Origin: Quota Steer\nLabel: Quota Steer\n"
            f"Date: {formatdate(usegmt=True)}\n"
            "NotAutomatic: yes\nButAutomaticUpgrades: yes\nAcquire-By-Hash: yes\nSHA256:\n")
    hashes = repo / "by-hash" / "SHA256"
    hashes.mkdir(parents=True,exist_ok=True)
    for name, payload in [("Packages", index), ("Packages.gz", gzip.compress(index,mtime=EPOCH))]:
        (repo/name).write_bytes(payload)
        (hashes/sha256(payload)).write_bytes(payload)
        meta += f" {sha256(payload)} {len(payload)} {name}\n"
    (repo/"Release").write_text(meta)
    sign(repo/"Release",repo/"InRelease",inline=True)
    sign(repo/"Release",repo/"Release.gpg")
    key_lines = "".join(" " + (line or ".") + "\n" for line in public.decode().splitlines())
    source = f"Types: deb\nURIs: {URI}\nSuites: ./\nSigned-By:\n" + key_lines
    (repo/"quota-steer.sources").write_text(source)
    (repo/"quota-steer.asc").write_bytes(public)
    for name in ("quota-steer.sources","quota-steer.asc"):
        shutil.copyfile(repo/name,release/name)
    checks = "".join(f"{sha256((release/name).read_bytes())}  {name}\n" for name in
                     [PACKAGE,PORTABLE,"quota-steer.sources","quota-steer.asc"])
    (release/"SHA256SUMS").write_text(checks)
    sign(release/"SHA256SUMS",release/"SHA256SUMS.asc")
    print(checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("apt_directory",type=Path)
    parser.add_argument("release_directory",type=Path)
    args = parser.parse_args()
    publish(args.apt_directory,args.release_directory)
