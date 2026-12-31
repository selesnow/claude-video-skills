"""Build .cube LUTs from a JSON spec, plus before/after previews.
Usage: python make_luts.py spec.json
spec = {"out": dir, "src": footage_dir,
        "corrections": {name: {black, white, gamma, contrast, sat, temp, tint, knee}},
        "looks": {name: {contrast, shadow_tint:[r,g,b], high_tint:[r,g,b], sat, green, fade, knee}},
        "clips": [[file, time_sec, correction_name], ...]}
black/white are input levels (0-1) mapped near 0/1; gamma>1 lifts midtones.
"""
import sys, os, json, subprocess
import numpy as np

N = 33
LUMA = np.array([0.2126, 0.7152, 0.0722])

def smooth_s(x, k):
    return x + k * (x * x * (3 - 2 * x) - x)

def rolloff(x, knee):
    over = np.maximum(x - knee, 0)
    return np.where(x > knee, knee + (1 - knee) * (1 - np.exp(-over / (1 - knee))), x)

def toe(x, t=0.03):
    # soft shadow clip instead of crushing to zero
    return np.where(x < t, t * np.exp((x - t) / t), x)

def saturate(c, s):
    y = (c @ LUMA)[..., None]
    return y + (c - y) * s

def correction(c, p):
    c = (c - p.get("black", 0)) / (p.get("white", 1) - p.get("black", 0))
    t, g = p.get("temp", 0), p.get("tint", 0)
    c = c * np.array([1 + t, 1 + g, 1 - t])
    c = rolloff(toe(c), p.get("knee", 0.85))
    c = np.clip(c, 0, 1) ** (1 / p.get("gamma", 1))
    c = smooth_s(c, p.get("contrast", 0))
    return np.clip(saturate(c, p.get("sat", 1)), 0, 1)

def look(c, p):
    r, g, b = c[..., 0], c[..., 1], c[..., 2]
    # skin (r > g > b) gets less of the split tone
    skin = np.clip((r - g) * 6, 0, 1) * np.clip((g - b) * 8, 0, 1)
    greenness = np.clip((g - np.maximum(r, b)) * 4, 0, 1)[..., None]
    c = c * (1 - greenness * p.get("green", 0)) + saturate(c, 0.6) * greenness * p.get("green", 0)
    c = smooth_s(c, p.get("contrast", 0))
    y = (c @ LUMA)[..., None]
    w = (1 - 0.7 * skin)[..., None]
    c = c + w * (np.array(p.get("shadow_tint", [0, 0, 0])) * (1 - y) ** 2 * np.clip(y * 6, 0, 1)
                 + np.array(p.get("high_tint", [0, 0, 0])) * y ** 2 * np.clip((1 - y) * 6, 0, 1))
    c = saturate(c, p.get("sat", 1))
    f = p.get("fade", 0)
    return np.clip(rolloff(f + c * (1 - f), p.get("knee", 0.92)), 0, 1)

def write_cube(path, fn, p):
    v = np.linspace(0, 1, N)
    b, g, r = np.meshgrid(v, v, v, indexing="ij")  # red varies fastest
    out = fn(np.stack([r, g, b], -1), p).reshape(-1, 3)
    with open(path, "w", encoding="ascii") as f:
        f.write(f"LUT_3D_SIZE {N}\n")
        f.writelines("%.6f %.6f %.6f\n" % tuple(x) for x in out)

def main(spec_path):
    spec = json.load(open(spec_path, encoding="utf-8"))
    out = spec["out"]
    os.makedirs(out + "/preview", exist_ok=True)
    for n, p in spec["corrections"].items():
        write_cube(f"{out}/{n}.cube", correction, p)
    for n, p in spec["looks"].items():
        write_cube(f"{out}/{n}.cube", look, p)
    # previews: original | correction | correction + each look
    from concurrent.futures import ThreadPoolExecutor
    looks = list(spec["looks"])
    def row(item):
        k, (name, t, corr) = item
        src = os.path.join(spec["src"], name)
        chains = ["null", f"lut3d={corr}.cube"] + [f"lut3d={corr}.cube,lut3d={l}.cube" for l in looks]
        raw = []
        for ch in chains:
            raw.append(subprocess.run(
                ["ffmpeg", "-v", "error", "-ss", str(t), "-i", src, "-frames:v", "1", "-vf",
                 f"scale=320:180:force_original_aspect_ratio=decrease,pad=320:180:-1:-1,format=rgb24,{ch},format=rgb24",
                 "-f", "rawvideo", "-"], cwd=out, capture_output=True, check=True).stdout)
        return np.concatenate([np.frombuffer(x, np.uint8).reshape(180, 320, 3) for x in raw], 1)
    with ThreadPoolExecutor(6) as ex:
        rows = list(ex.map(row, enumerate(spec["clips"])))
    from PIL import Image, ImageDraw
    for page in range(0, len(rows), 8):
        im = Image.fromarray(np.concatenate(rows[page:page + 8]))
        d = ImageDraw.Draw(im)
        for i, (name, t, corr) in enumerate(spec["clips"][page:page + 8]):
            d.rectangle([0, i * 180, 250, i * 180 + 14], fill="black")
            d.text((3, i * 180 + 1), f"{name[9:15] if name[:4] == '2026' else name[:8]} {corr}", fill="yellow")
        im.save(f"{out}/preview/{page // 8 + 1}.jpg", quality=88)
    print("ok", len(spec["corrections"]), "corrections,", len(looks), "looks,", len(rows), "previews")

if __name__ == "__main__":
    main(sys.argv[1])
