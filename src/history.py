"""Undo and Redo (app v4.1).

Each entry holds how things were just before a change: every setting (start, shape, timeline keys),
the frame and, with the timeline off, the picture itself, so Undo goes back to exactly that moment.
With the timeline on the picture isn't needed: its frames are computed again from the keys.
"""
from operations import OPS

LIMIT = 100              # entries kept
PICTURE_BUDGET = 1.0e9   # bytes of pictures kept; older entries then give back only their settings


class History:
    def __init__(self):
        self.undo, self.redo = [], []

    def clear(self):
        self.undo.clear()
        self.redo.clear()

    def add(self, entry):
        """A change was made: entry is how things were before it."""
        self.undo.append(entry)
        self.redo.clear()
        self.trim()

    def trim(self):
        """Keep within the limits. Entries made without the picture moving on share one picture."""
        del self.undo[:-LIMIT]
        kept, dropped, total = set(), set(), 0
        for e in self.undo[::-1] + self.redo[::-1]:
            p = e["picture"]
            if p is None or id(p) in kept:
                continue
            if id(p) not in dropped and (not kept or total + p["bytes"] <= PICTURE_BUDGET):
                kept.add(id(p))
                total += p["bytes"]
            else:
                dropped.add(id(p))
                e["picture"] = None


# ---------- the name of a change, as the Edit menu shows it: "Undo Circle Size" ----------
START = (("from", "Start From"), ("color", "Color"), ("width", "Size"), ("height", "Size"),
         ("noise_number", "Noise Number"), ("dot_radius", "Dot Radius"), ("dots", "Dot Position"))
SHAPE = (("shape", "Shape"), ("shape_file", "Shape"), ("mask", "Mask"), ("circle_size", "Circle Size"),
         ("outside_black", "Black Outside"))
KEY = (("radius_scale", "Radius Scale"), ("blend_scale", "Blend"), ("step_size", "Step Size"),
       ("steps_per_frame", "Steps per Frame"), ("tileable", "Tileable"))
GUIDE = (("channel", "Guide Channel"), ("black", "Guide Black Point"), ("white", "Guide White Point"),
         ("gamma", "Guide Midtones"), ("blur", "Guide Blur"), ("invert", "Guide Invert"))
FINISH = (("on", "Threshold"), ("plain_on", "Threshold"), ("level", "Threshold Level"),
          ("strength", "Threshold Strength"), ("soften", "Threshold Soften"), ("plain_soften", "Threshold Soften"))


def _first(a, b, names):
    """The name of the first entry that differs."""
    return next((n for k, n in names if a.get(k) != b.get(k)), None)


def recipe_change(a, b):
    """What changed between two recipes."""
    if len(b) != len(a):
        return "Add Step" if len(b) > len(a) else "Remove Step"
    pairs = [(x, y) for x, y in zip(a, b) if x != y]
    if not pairs:
        return None
    if any(x["op"] != y["op"] for x, y in pairs) or (len(pairs) > 1 and all(x in b for x in a)):
        return "Move Step"
    x, y = pairs[0]
    label, _f, params = OPS[x["op"]]
    label = label.split(" (")[0]
    if x.get("on", True) != y.get("on", True):
        return f"Turn {'On' if y.get('on', True) else 'Off'} {label}"
    for k, name, *_rest in params:
        if x["p"].get(k) != y["p"].get(k):
            return f"{label} {name.replace(' %', '').replace(' px', '')}"
    return label


def key_change(a, b):
    """What changed between two keys (recipe, guide and finish), or None."""
    return (recipe_change(a["recipe"], b["recipe"]) or _first(a, b, KEY) or _first(a["guide"], b["guide"], GUIDE)
            or _first(a["finish"], b["finish"], FINISH))


def describe(a, b):
    """The name of the change from state a to state b, or None if they are the same."""
    if a["timeline_on"] != b["timeline_on"]:
        return f"Timeline {'On' if b['timeline_on'] else 'Off'}"
    if a["start"]["photo"] != b["start"]["photo"]:
        return "Load Photo" if b["start"]["photo"] else "Clear Photo"
    name = _first(a["start"], b["start"], START) or _first(a["shape"], b["shape"], SHAPE)
    if name:
        return name
    if a["end"] != b["end"]:
        return "End Frame"
    old, new = a["keys"], b["keys"]
    if old != new:
        added, gone = set(new) - set(old), set(old) - set(new)
        if added and gone:
            return "Move Key"
        if gone:
            return "Delete Key"
        if added:   # made by an edit, or by the Return key (then nothing differs from the key before)
            f = min(added)
            before = old[max(k for k in old if k <= f)]
            # A new key's blend switch starts on, which is not an edit.
            return key_change(before, dict(new[f], blend_scale=before.get("blend_scale"))) or "Add Key"
        f = min(k for k in new if new[k] != old[k])
        return key_change(old[f], new[f]) or "Key"
    if a["free_key"] != b["free_key"]:
        return key_change(a["free_key"], b["free_key"]) or "Recipe"
    return None
