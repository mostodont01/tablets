"""Make an image Ventoy's default entry with a short timeout, keeping the rest of ventoy.json.
   ventoy_json.py <stick>/ventoy/ventoy.json </image.iso> [timeout s]"""
import json
import os
import sys


OURS = {"VTOY_DEFAULT_IMAGE", "VTOY_MENU_TIMEOUT", "VTOY_SECONDARY_TIMEOUT"}


def set_default(cfg, image, timeout=5):
    control = [c for c in cfg.get("control", []) if not (OURS & c.keys())]
    # Without the secondary timeout Ventoy waits for Enter on "Boot in normal mode" after the default image is chosen
    control += [{"VTOY_DEFAULT_IMAGE": image}, {"VTOY_MENU_TIMEOUT": str(timeout)}, {"VTOY_SECONDARY_TIMEOUT": "3"}]
    cfg["control"] = control
    alias = "Tablet auto-installer (ERASES a VisionBook's eMMC)"
    cfg["menu_alias"] = [a for a in cfg.get("menu_alias", []) if a.get("image") != image] + [{"image": image, "alias": alias}]
    return cfg


if __name__ == "__main__":
    path, image = sys.argv[1], sys.argv[2]
    cfg = json.load(open(path)) if os.path.exists(path) else {}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(set_default(cfg, image, int(sys.argv[3]) if len(sys.argv) > 3 else 5), f, indent=4)
