#!/usr/bin/env python3
"""Build quota-steer_N_all.deb and a portable source zip without root or host tooling."""
import argparse
import gzip
import hashlib
import io
import re
import tarfile
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
APP = BASE / "quota-steer"
VERSION = (APP / "VERSION").read_text().strip()
if not re.fullmatch(r"\d+\.\d+\.\d+", VERSION):
    raise ValueError("Expected MAJOR.MINOR.PATCH")
PACKAGE = f"quota-steer_{VERSION}_all.deb"
PORTABLE = f"quota-steer-{VERSION}.zip"
RUNTIME = [
    ".agents/plugins/marketplace.json", "bin/quota-steer", "VERSION",
    "plugin/.codex-plugin/plugin.json", "plugin/hooks/guard.py", "plugin/hooks/hooks.json",
    "plugin/skills/quota-steer/SKILL.md",
]
EXTRAS = ["README.md", "LICENSE", "install.sh", "tests/test_cli.py", "tests/test_guard.py", "tests/test_setup.py"]
EPOCH = 1767225600


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def archive(entries):
    """Generate a root-owned USTAR tree with explicit paths, modes and timestamps."""
    contents = io.BytesIO()
    with tarfile.open(fileobj=contents, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        parents = {str(parent) for name in entries for parent in Path(name).parents if str(parent) != "."}
        for directory in sorted(parents):
            info = tarfile.TarInfo("./" + directory + "/")
            info.type = tarfile.DIRTYPE
            info.mode, info.mtime = 0o755, EPOCH
            info.uname = info.gname = "root"
            tar.addfile(info)
        for name, (data, mode) in sorted(entries.items()):
            info = tarfile.TarInfo("./" + name)
            info.mode, info.mtime = mode, EPOCH
            info.uname = info.gname = "root"
            if isinstance(data, str):
                info.type = tarfile.SYMTYPE
                info.linkname = data
                tar.addfile(info)
            else:
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
    return gzip.compress(contents.getvalue(), mtime=EPOCH)


def member(name, data):
    header = f"{name:<16}{EPOCH:<12}{0:<6}{0:<6}{'100644':<8}{len(data):<10}" + chr(96) + "\n"
    assert len(header) == 60
    return header.encode("ascii") + data + (b"\n" if len(data) % 2 else b"")


def build(output):
    output.mkdir(parents=True, exist_ok=True)
    files = {}
    for name in RUNTIME:
        data = (APP / name).read_bytes()
        executable = name == "bin/quota-steer"
        if executable:
            data = b"#!/usr/bin/python3 -IB\n" + data.split(b"\n", 1)[1]
        files["usr/share/quota-steer/" + name] = (data, 0o755 if executable else 0o644)
    files["usr/bin/quota-steer"] = ("../share/quota-steer/bin/quota-steer", 0o777)
    files["usr/share/doc/quota-steer/copyright"] = ((APP / "LICENSE").read_bytes(), 0o644)
    files["usr/share/doc/quota-steer/README.md"] = ((APP / "README.md").read_bytes(), 0o644)
    installed = sum((len(data) + 1023) // 1024 for data, _ in files.values())
    control = f"""Package: quota-steer
Version: {VERSION}
Section: utils
Priority: optional
Architecture: all
Maintainer: Quota Steer <229669587+feng-ruiyang@users.noreply.github.com>
Depends: python3 (>= 3.9)
Installed-Size: {installed}
Homepage: https://github.com/feng-ruiyang/codex-capacity-guard
Description: Send a one-shot Codex reminder at a remaining quota threshold
 Set weekly or five-hour quota thresholds for individual local Codex sessions.
 Customise the reminder and simulate a threshold crossing without a model.
 Run quota-steer setup as a regular user after installing Codex CLI.
"""
    checksums = "".join(f"{hashlib.md5(b,usedforsecurity=False).hexdigest()}  {k}\n"
                        for k,(b,_) in sorted(files.items()) if isinstance(b,bytes))
    meta = archive({"control":(control.encode(),0o644),"md5sums":(checksums.encode(),0o644)})
    package = b"!<arch>\n" + member("debian-binary", b"2.0\n") + member("control.tar.gz",meta) + member("data.tar.gz",archive(files))
    (output / PACKAGE).write_bytes(package)
    with zipfile.ZipFile(output / PORTABLE,"w") as z:
        for name in sorted(RUNTIME + EXTRAS):
            info = zipfile.ZipInfo("quota-steer/" + name, (2026,1,1,0,0,0))
            info.create_system = 3
            info.external_attr = (0o100755 if name in ("bin/quota-steer","install.sh") else 0o100644) << 16
            z.writestr(info, (APP / name).read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
    return control


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.output)
    for name in [PACKAGE, PORTABLE]:
        print(sha256((args.output / name).read_bytes()), name)
