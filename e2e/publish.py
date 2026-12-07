"""Copy a browser run's reports plus compressed screenshots into a folder to publish."""
import shutil
import sys
from pathlib import Path

from PIL import Image

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
dst.mkdir(parents=True, exist_ok=True)
for name in ("report.json", "summary.md", "lighthouse.md"):
    if (src / name).exists():
        shutil.copy(src / name, dst / name)
shots = sorted((src / "shots").glob("*.png")) + sorted(src.glob("scenarios-*/*.png"))
keep = [p for p in shots if ("chromium" in p.name and ("-light" in p.name or "-dark" in p.name)) or "scenario" in p.name
        or "webkit" in p.name or "firefox" in p.name]
(dst / "shots").mkdir(exist_ok=True)
for path in keep:
    im = Image.open(path).convert("RGB")
    max_h = 4000
    if im.height > max_h:
        im = im.crop((0, 0, im.width, max_h))
    if im.width > 1440:
        im = im.resize((1440, round(im.height * 1440 / im.width)))
    prefix = path.parent.name + "-" if path.parent.name.startswith("scenarios") else ""
    im.save(dst / "shots" / f"{prefix}{path.stem}.jpg", quality=72, optimize=True)
print(f"published {len(keep)} screenshots to {dst}")
