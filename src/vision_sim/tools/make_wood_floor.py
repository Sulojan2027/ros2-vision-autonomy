"""Generate worlds/textures/wood_floor.png: a seamlessly tiling oak plank texture.

1024 x 1024 px covers one 2 m x 2 m floor tile in room_world.sdf.
Run with: python3 src/vision_sim/tools/make_wood_floor.py
"""
import os

import cv2
import numpy as np

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "worlds", "textures", "wood_floor.png")

rng = np.random.default_rng(11)
S = 1024
PX_PER_M = S / 2.0
PLANK_W = int(round(0.2 * PX_PER_M))   # 0.2 m wide rows (rows run along x)
PLANK_L = int(round(1.0 * PX_PER_M))   # 1.0 m long boards

def streaks(h, w, sigma_x, sigma_y):
    """Noise stretched along x (wood grain), wrapping in x."""
    n = rng.normal(0, 1, (h, w)).astype(np.float32)
    pad = int(4 * sigma_x)
    n = np.pad(n, ((0, 0), (pad, pad)), mode='wrap')
    n = cv2.GaussianBlur(n, (0, 0), sigmaX=sigma_x, sigmaY=sigma_y, borderType=cv2.BORDER_REFLECT)
    n = np.ascontiguousarray(n[:, pad:pad + w])
    return n / (n.std() + 1e-6)

base = np.array([0.42, 0.60, 0.74], np.float32)       # BGR light oak
img = np.zeros((S, S, 3), np.float32)
n_rows = int(np.ceil(S / PLANK_W))
for r in range(n_rows):
    y0 = r * PLANK_W
    h = min(PLANK_W, S - y0)
    offset = int(rng.integers(0, PLANK_L))
    row = np.zeros((h, S, 3), np.float32)
    for k in range(S // PLANK_L + 1):
        bright = rng.uniform(0.90, 1.06)
        warm = rng.uniform(-0.02, 0.02)
        tint = base * bright + np.array([-warm, 0, warm], np.float32)
        coarse = streaks(h, S, 60, 2.5)
        fine = streaks(h, S, 12, 0.7)
        knot = np.zeros((h, S), np.float32)
        shade = 1.0 + 0.045 * coarse + 0.03 * fine + knot
        board = tint[None, None, :] * shade[..., None]
        x_start = (offset + k * PLANK_L) % S
        cols = (np.arange(PLANK_L) + x_start) % S
        row[:, cols, :] = board[:, :PLANK_L, :]
        row[:, x_start, :] *= 0.62
    img[y0:y0 + h] = row
    img[y0, :, :] *= 0.60
img = cv2.GaussianBlur(img, (3, 3), 0)
out = np.clip(img * 255, 0, 255).astype(np.uint8)
cv2.imwrite(OUT, out)

print('ok')
