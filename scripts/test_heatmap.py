"""Offline DINOv2 heatmap: reference crop(s) vs one camera frame (outside ROS).

Example:
  python scripts/test_heatmap.py --frame data/frames/moved.png \
      --ref data/refs/chair_1.png --fp16 --out data/heatmap_chair.png
"""
import argparse
import sys
import time

import cv2
import numpy as np
import torch
import torch.nn.functional as F

MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
PATCH = 14


def round14(n):
    """Nearest multiple of 14, at least 14."""
    return max(PATCH, int(round(n / PATCH)) * PATCH)


def load_model(device):
    model = torch.hub.load('facebookresearch/dinov2', 'dinov2_vits14', trust_repo=True)
    return model.to(device).eval()


def preprocess(img_bgr, H, W, device):
    """BGR image -> normalized tensor (1, 3, H, W)."""
    img = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
    img = cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA)   # width first
    img = img.astype(np.float32) / 255.0
    img = (img - MEAN) / STD
    return torch.from_numpy(img).permute(2, 0, 1).unsqueeze(0).to(device)


def patch_features(model, x, use_fp16):
    """Return L2-normalized patch features, shape (N, 384), as float32."""
    with torch.inference_mode(), torch.autocast('cuda', dtype=torch.float16,
                                                enabled=use_fp16):
        out = model.forward_features(x)
    feats = out['x_norm_patchtokens'][0].float()
    return F.normalize(feats, dim=1)


def build_prototype(model, ref_paths, ref_long_side, device, use_fp16):
    """Mean of the normalized patch features of all reference crops, normalized again."""
    all_feats = []
    for path in ref_paths:
        img = cv2.imread(path)
        if img is None:
            sys.exit(f'Could not read reference {path}')
        h, w = img.shape[:2]
        scale = ref_long_side / max(h, w)
        H, W = round14(h * scale), round14(w * scale)
        feats = patch_features(model, preprocess(img, H, W, device), use_fp16)
        all_feats.append(feats)
        print(f'Reference {path}: {w} x {h} px -> {W} x {H} input, '
              f'{H // PATCH} x {W // PATCH} = {feats.shape[0]} patches')
    prototype = torch.cat(all_feats).mean(dim=0)
    return F.normalize(prototype, dim=0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--frame', required=True)
    parser.add_argument('--ref', nargs='+', required=True)
    parser.add_argument('--size', nargs=2, type=int, default=[336, 448], help='H W')
    parser.add_argument('--ref-long-side', type=int, default=224)
    parser.add_argument('--fp16', action='store_true')
    parser.add_argument('--vmin', type=float, default=0.0, help='similarity shown as blue')
    parser.add_argument('--vmax', type=float, default=1.0, help='similarity shown as red')
    parser.add_argument('--out', default='data/heatmap.png')
    args = parser.parse_args()

    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    use_fp16 = args.fp16 and device == 'cuda'
    H, W = args.size
    if H % PATCH or W % PATCH:
        sys.exit(f'--size {H} {W}: both must be multiples of {PATCH}')
    gh, gw = H // PATCH, W // PATCH

    model = load_model(device)
    prototype = build_prototype(model, args.ref, args.ref_long_side, device, use_fp16)

    frame = cv2.imread(args.frame)
    if frame is None:
        sys.exit(f'Could not read frame {args.frame}')
    fh, fw = frame.shape[:2]

    start = time.perf_counter()
    feats = patch_features(model, preprocess(frame, H, W, device), use_fp16)
    heat = (feats @ prototype).reshape(gh, gw).cpu().numpy()
    elapsed_ms = (time.perf_counter() - start) * 1000

    r, c = np.unravel_index(np.argmax(heat), heat.shape)
    print(f'\nFrame {args.frame}: {fw} x {fh} -> {W} x {H} input, grid {gh} x {gw}, '
          f'{"fp16" if use_fp16 else "fp32"}, {elapsed_ms:.1f} ms (first run, not warm)')
    print(f'Similarity  min {heat.min():.3f}  max {heat.max():.3f}  mean {heat.mean():.3f}')
    print(f'Max at grid cell (row {r}, col {c})')
    for t in (0.3, 0.4, 0.5, 0.6):
        print(f'  cells above {t:.1f}: {int((heat > t).sum())} of {heat.size}')

    # Visualize on a fixed scale, so different runs can be compared by color
    scaled = np.clip((heat - args.vmin) / (args.vmax - args.vmin), 0.0, 1.0)
    heat_u8 = (scaled * 255).astype(np.uint8)
    heat_big = cv2.resize(heat_u8, (fw, fh), interpolation=cv2.INTER_NEAREST)  # see patches
    colored = cv2.applyColorMap(heat_big, cv2.COLORMAP_JET)
    overlay = cv2.addWeighted(frame, 0.5, colored, 0.5, 0)

    # Mark the best cell, and write the numbers on the image
    cw, ch = fw / gw, fh / gh
    cv2.rectangle(overlay, (int(c * cw), int(r * ch)), (int((c + 1) * cw), int((r + 1) * ch)),
                  (255, 255, 255), 2)
    label = f'max {heat.max():.2f}  mean {heat.mean():.2f}  scale {args.vmin:.1f}-{args.vmax:.1f}'
    cv2.putText(overlay, label, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 3)
    cv2.putText(overlay, label, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)

    cv2.imwrite(args.out, overlay)
    print(f'Saved {args.out}')


if __name__ == '__main__':
    main()
