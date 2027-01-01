"""Optional pre-package terrain, kept for saves that still reference artwork by checksum."""

from pathlib import Path
from types import SimpleNamespace

root = Path(__file__).resolve().parents[2] / "bundled"
available = all(
    (root / key).is_file()
    for key in (
        "asset_packs/witchlight-v1/manifest.json",
        "asset_packs/witchlight-journey-v1/manifest.json",
        "terrain/witchlight/journey.json",
        "terrain/witchlight/cast.json",
        "terrain/witchlight/bg.json",
    )
)
if available:
    from backend.app import bavlorna, downfall, downfall_lake, witchlight
else:
    bavlorna = SimpleNamespace(KIND=None, PASSAGES={})
    downfall_lake = downfall = SimpleNamespace(KIND=None)
    witchlight = SimpleNamespace(CHARACTERS={}, BG={}, BY_FIGURE={}, load=tuple)
