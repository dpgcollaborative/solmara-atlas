"""Pack a completed offline map as a single file for a demonstration laptop."""

import argparse
import json
from pathlib import Path
import re


def inline(program):
    if "</script" in program.lower():
        raise ValueError("Unexpected HTML inside script")
    return f"<script>{program}</script>"


def bundle(folder):
    template = (folder / "Addresses.html").read_text()
    for name in ("market", "details", "elevation", "exercise"):
        marker = f'<script src="{name}.js"></script>'
        if marker in template:
            template = template.replace(
                marker, inline((folder / f"{name}.js").read_text())
            )
    index = (folder / "index.js").read_text()
    inventory = json.loads(index.split("window.addressIndex(")[-1].removesuffix(");\n"))
    start = template.index('<script src="index.js"')
    end = template.index("</script>", start) + len("</script>")
    target = folder / "Solmara-addresses.html"
    with target.open("w", encoding="utf-8") as output:
        output.write(template[:start])
        for place in inventory:
            key = place["id"]
            script = (folder / "places" / f"{key}.js").read_text()
            match = re.fullmatch(
                r'window\.inflatePlace\("([A-Z0-9-]+)","([A-Za-z0-9+/=]+)"\);\n', script
            )
            if not match or match[1] != key:
                raise ValueError(f"Unexpected settlement data in {key}")
            output.write(
                f'<script type="application/octet-stream" id="map-{key}">{match[2]}</script>\n'
            )
        output.write(inline(index) + template[end:])
    print(f"{target} · {len(inventory)} settlements · {target.stat().st_size:,} bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    bundle(parser.parse_args().directory)
