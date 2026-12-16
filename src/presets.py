"""Built-in recipes, most taken from Joe Lertola's Photoshop actions, plus saving and loading your own
recipes as JSON files in your presets folder (see folders.py)."""
import json

from folders import PRESET_DIR
from operations import make_step as S


def _bs(blur, usm, amount=500):
    return [S("gaussian_blur", radius=blur), S("unsharp_mask", amount=amount, radius=usm)]


def _wsj_by_guide(blur, usm, **shrink):
    """Fill black and white through the photo, then blur and sharpen whose radius follows the photo."""
    return [S("fill_black_through_photo", opacity=60.7), S("fill_white_through_photo", opacity=60.7),
            S("gaussian_blur_by_guide", radius=blur, **shrink),
            S("unsharp_mask_by_guide", amount=500, radius=usm, **shrink)]


# Presets renamed in v4.3, so the names say something to anyone. Files and scripts may have the old ones.
RENAMED = {
    "App v1 classic (fine lines)": "Fine lines",
    "WSJ light (needs photo)": "Photo dots, light areas (needs photo)",
    "WSJ dark + light (needs photo)": "Photo dots, dark and light (needs photo)",
    "WSJ small dots (needs photo)": "Photo dots, small (needs photo)",
    "WSJ tiny dots (needs photo)": "Photo dots, tiny (needs photo)",
    "WSJ small dots 3 / 6 (needs photo)": "Photo dots, large 3 / 6 (needs photo)",
}


def current_name(name):
    """A recipe name from a file, as the preset is called now."""
    return RENAMED.get(name, name)


class _Presets(dict):
    def __missing__(self, name):
        return self[RENAMED[name]]   # an old name


BUILT_IN = _Presets({
    "BlurSharpen (4 / 8)": _bs(4, 8),
    "BlurSharpen Small (3 / 6)": _bs(3, 6),
    "BlurSharpen Tiny (2 / 4)": _bs(2, 4),
    "BlurSharpen Very Tiny (1 / 2)": _bs(1, 2),
    "BlurSharpen Med (6 / 12)": _bs(6, 12),
    "BlurSharpen Bigger (8 / 16)": _bs(8, 16),
    "BlurSharpen Relax (5 / 50)": _bs(5, 50),
    "Blur sharpen relax a little (4 / 20)": _bs(4, 20),
    "Fine lines": [S("gaussian_blur", radius=3), S("unsharp_mask", amount=4000, radius=1)],
    "BlurMedianSharpen": [S("gaussian_blur", radius=2), S("median", radius=4),
                          S("unsharp_mask", amount=500, radius=10)],
    "BlurMedianSharpenSmaller": [S("gaussian_blur", radius=3), S("median", radius=5),
                                 S("unsharp_mask", amount=500, radius=2)],
    "MedianSharpen": [S("median", radius=10), S("unsharp_mask", amount=100, radius=20)],
    "Median Sharpen (small)": [S("median", radius=2), S("unsharp_mask", amount=500, radius=3)],
    "BlurSharpenHiPassLevels": _bs(4, 4) + [S("high_pass", radius=4), S("auto_levels")],
    "BlurSharpenHiPassLevels 12": _bs(12, 24) + [S("high_pass", radius=6), S("auto_levels")],
    "PillowUp": [S("gaussian_blur", radius=12), S("maximum", radius=6),
                 S("high_pass", radius=12), S("auto_levels")],
    "Spagetti": [S("gaussian_blur", radius=3), S("glowing_edges", width=4, brightness=9, smoothness=8),
                 S("median", radius=4), S("unsharp_mask", amount=100, radius=2)],
    "BlurSharpen Pinch twirl": [S("gaussian_blur", radius=3),
                                S("unsharp_mask", amount=500, radius=3.7),
                                S("unsharp_mask", amount=500, radius=3.6),
                                S("pinch", amount=0.5), S("twirl", angle=0.5)],
    "NoiseBlurMedianSharpen": [S("add_noise", amount=30), S("gaussian_blur", radius=5),
                               S("median", radius=10), S("unsharp_mask", amount=500, radius=5)],
    "MaxBlurSharpen": [S("maximum", radius=1), S("gaussian_blur", radius=3),
                       S("unsharp_mask", amount=500, radius=6.1)],
    "ExpandDontTouch": [S("gaussian_blur", radius=1), S("minimum", radius=1),
                        S("unsharp_mask", amount=500, radius=2)],
    "Photo dots, light areas (needs photo)": [S("fill_white_through_photo", opacity=60)] + _bs(2, 4),
    "Photo dots, dark and light (needs photo)": [S("fill_black_through_photo", opacity=30)] + _bs(2, 4)
                                                + [S("fill_white_through_photo", opacity=30)] + _bs(2, 4),
    # The blur and sharpen radius follow the photo (smaller dots in lights and darks)
    "Photo dots, small (needs photo)": _wsj_by_guide(2, 4),
    "Photo dots, tiny (needs photo)": _wsj_by_guide(2, 4, small=35, start=10, full=70),
    "Photo dots, large 3 / 6 (needs photo)": _wsj_by_guide(3, 6),
    # Ghost step (13 Dec): pixels that stay black or white too long get tired, so the pattern never settles
    "Ghost waves (rings and spirals)": _bs(4, 8) + [S("ghost", follow=5, black=50, white=0)],
    "Ghost spirals (small)": _bs(3, 6) + [S("ghost", follow=5, black=50, white=0)],
    "Ghost flow (from a dot: pulsing rings)": _bs(4, 8) + [S("ghost", follow=5, black=25, white=25)],
    "Photo steer (needs photo)": [S("gaussian_blur", radius=2), S("photo_steer", strength=0.4),
                                  S("unsharp_mask", amount=500, radius=4)],
})


def user_presets():
    out = {}
    if PRESET_DIR.exists():
        for f in sorted(PRESET_DIR.glob("*.json")):
            try:
                out[f.stem] = json.loads(f.read_text())["recipe"]
            except (ValueError, KeyError):
                pass
    return out


def save_user_preset(name, recipe, extra=None):
    PRESET_DIR.mkdir(parents=True, exist_ok=True)
    safe = "".join(ch for ch in name if ch.isalnum() or ch in " _-()").strip() or "preset"
    data = {"recipe": recipe, **(extra or {})}
    path = PRESET_DIR / f"{safe}.json"
    path.write_text(json.dumps(data, indent=1))
    return path
