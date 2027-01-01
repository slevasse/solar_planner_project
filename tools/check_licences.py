"""Check that every installed dependency may be used in a program under AGPL-3.0 (OS-2).

Run it in an environment that holds only the tool: python tools/check_licences.py
"""

import re
import sys
from importlib.metadata import distribution, requires
from importlib.metadata import PackageNotFoundError
from importlib.resources import files

# Compatible with AGPL-3.0, by name or by the words that packages use for it.
ALLOWED = ("mit", "bsd", "apache", "isc", "psf", "python software foundation", "mpl",
           "mozilla public", "unlicense", "zlib", "0bsd", "cc0", "hpnd", "lgpl", "agpl-3.0",
           "gpl-3.0", "historical permission notice", "allowed by hand")
# Packages whose own data does not say it clearly, checked by hand.
BY_HAND = {
    "streamlit-folium": "MIT, by the LICENSE file in its repository",
    # Data, not code. It is used as it is, and credited in the README and in the interface.
    "timezonefinder-data": "ODbL-1.0 for the map data, allowed by hand"}
# Scripts for the browser that are part of the tool, with their version and licence.
SHIPPED = {"leaflet": ("1.9.4", "BSD-2-Clause")}
# docs/_static/mathjax holds MathJax 3.2.2 for the documentation site: Apache-2.0, with its licence.
VENDOR = "app/site_map/vendor"


def needed(name: str, extras: tuple[str, ...], found: dict) -> None:
    """Collect a package and everything it needs."""
    key = re.sub(r"[-_.]+", "-", name).lower()
    if key in found:
        return
    try:
        found[key] = distribution(name)
    except PackageNotFoundError:
        return  # for another system or Python version
    for line in requires(name) or []:
        wanted, _, condition = line.partition(";")
        if "extra" in condition and not any(
                f'"{e}"' in condition or f"'{e}'" in condition for e in extras):
            continue
        needed(re.match(r"[\w.-]+", wanted)[0], (), found)


def licence_of(package) -> str:
    data = package.metadata
    labels = [c.split("::")[-1].strip() for c in data.get_all("Classifier") or []
              if c.startswith("License ::") and c.count("::") > 1]
    stated = (data.get("License-Expression") or "; ".join(labels)
              or (data.get("License") or "").strip().split("\n")[0])
    return stated or "not stated"


def main() -> int:
    found = {}
    needed("pvviability", ("app", "docs"), found)  # what is not installed is left out
    wrong = 0
    for name, package in sorted(found.items()):
        licence = BY_HAND.get(name) or licence_of(package)
        fine = any(word in licence.lower() for word in ALLOWED)
        wrong += not fine
        print(f"{'ok   ' if fine else 'CHECK'} {name:<32}{package.version:<14}{licence[:70]}")
    vendor = files("pvviability") / VENDOR
    for script in sorted(f.name for f in vendor.iterdir() if f.name.endswith(".js")):
        name = script.removesuffix(".js")
        version, licence = SHIPPED.get(name, ("?", "not stated"))
        text = vendor / f"{name}-LICENSE.txt"
        fine = any(word in licence.lower() for word in ALLOWED) and text.is_file()
        wrong += not fine
        print(f"{'ok   ' if fine else 'CHECK'} {name:<32}{version:<14}{licence} (shipped script)")
    print(f"\n{len(found)} packages and {len(SHIPPED)} scripts, {wrong} to check by hand")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
