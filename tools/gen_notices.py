"""Write THIRD_PARTY_NOTICES.md with the license of every package bundled in the app.

Run it with the build environment's Python, after installing requirements.txt:
    python tools/gen_notices.py
"""
import importlib.metadata as md
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Build and dev tools that are not shipped inside the app.
SKIP = {"pip", "setuptools", "wheel", "pyinstaller", "pyinstaller-hooks-contrib", "altgraph", "pefile",
        "pywin32-ctypes", "macholib", "packaging", "pillow"}
LICENSE_FILE = re.compile(r"(^|/)(licen[cs]e|copying|notice|authors)[^/]*$", re.I)


def norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def license_texts(dist):
    texts = []
    for f in dist.files or []:
        if LICENSE_FILE.search(str(f)) and not str(f).endswith((".py", ".pyc")):
            try:
                with open(f.locate(), encoding="utf-8", errors="replace") as fh:
                    texts.append((str(f).split("/")[-1], fh.read().strip()))
            except (OSError, ValueError):
                pass
    return texts


def main():
    dists = {}
    for d in md.distributions():
        name = d.metadata["Name"]
        if name and norm(name) not in SKIP:
            dists[norm(name)] = d
    out = ["# Third-party notices", "",
           "Shin Video Summary bundles the following software. Each is distributed under its own license, "
           "reproduced below.", "",
           "Note on FFmpeg: PyAV (`av`) ships FFmpeg libraries, licensed under the LGPL 2.1 or later. "
           "Their source code is available from https://ffmpeg.org and the PyAV project "
           "(https://github.com/PyAV-Org/PyAV).", "",
           "Python itself and Tcl/Tk are included under the PSF License and the Tcl/Tk license.", ""]
    for key in sorted(dists):
        d = dists[key]
        meta = d.metadata
        lic = meta.get("License-Expression") or (meta.get("License") or "").splitlines()[0:1]
        lic = lic if isinstance(lic, str) else (lic[0] if lic else "")
        classifiers = [c.split(" :: ")[-1] for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
        out += [f"## {meta['Name']} {d.version}", "",
                f"License: {lic or ', '.join(classifiers) or 'see below'}",
                f"Home page: {meta.get('Home-page') or (meta.get_all('Project-URL') or [''])[0]}", ""]
        for fname, text in license_texts(d):
            out += [f"<details><summary>{fname}</summary>", "", "```", text, "```", "", "</details>", ""]
    py_license = os.path.join(sys.base_prefix, "LICENSE.txt")
    if os.path.isfile(py_license):
        with open(py_license, encoding="utf-8", errors="replace") as f:
            out += [f"## Python {sys.version.split()[0]}", "", "<details><summary>LICENSE.txt</summary>", "",
                    "```", f.read().strip(), "```", "", "</details>", ""]
    path = os.path.join(ROOT, "THIRD_PARTY_NOTICES.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(f"Wrote {path} ({len(dists)} packages)")


if __name__ == "__main__":
    main()
