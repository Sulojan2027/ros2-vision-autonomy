"""Crop a reference image of the target and make a foreground mask with GrabCut.

Drag a box around the object and press Enter (or Space); press c to cancel.
GrabCut then separates the object from the background inside that box, and a
preview window shows the result: click on it, then press s (or Enter) to save,
or Esc / q / close the window to quit without saving.

Saves:  <out>.png       the crop
        <out>_mask.png  the mask for the crop (white = object, black = background)

Usage:  python scripts/crop_ref.py data/frames/room_near.png data/refs/toolbox_1.png
        python scripts/crop_ref.py ... --no-mask       (crop only, no GrabCut)
Run from a normal Ubuntu terminal (it opens windows).
"""
import argparse
import os
import sys

import cv2
import numpy as np


def mask_path_for(crop_path):
    """data/refs/toolbox_1.png -> data/refs/toolbox_1_mask.png"""
    stem, ext = os.path.splitext(crop_path)
    return f'{stem}_mask{ext or ".png"}'


def grabcut_mask(img, rect, iterations):
    """Run GrabCut on the full image, starting from the box; return a 0/255 mask."""
    mask = np.zeros(img.shape[:2], np.uint8)
    bgd_model = np.zeros((1, 65), np.float64)     # internal colour models, filled by GrabCut
    fgd_model = np.zeros((1, 65), np.float64)
    cv2.grabCut(img, mask, rect, bgd_model, fgd_model, iterations, cv2.GC_INIT_WITH_RECT)
    # GrabCut labels: 0 sure background, 1 sure foreground, 2 probable bg, 3 probable fg
    fg = (mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD)
    return np.where(fg, 255, 0).astype(np.uint8)


def preview(crop, mask_crop):
    """Crop | mask | crop with background darkened, side by side, enlarged."""
    dark = crop.copy()
    dark[mask_crop == 0] = (dark[mask_crop == 0] * 0.25).astype(np.uint8)
    mask_bgr = cv2.cvtColor(mask_crop, cv2.COLOR_GRAY2BGR)
    sheet = np.hstack([crop, mask_bgr, dark])
    scale = max(1, 300 // max(crop.shape[0], 1))
    return cv2.resize(sheet, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)


PREVIEW_WINDOW = 'crop | mask | masked   (s or Enter = save, Esc or q = quit)'


def ask_save(sheet):
    """Show the preview until the user decides. True = save.

    waitKey(0) would wait forever: closing a window with its X button sends no key.
    So poll in short steps and also stop when the window is no longer visible.
    Keys only reach the window when it has focus, so click on it first if needed.
    """
    cv2.namedWindow(PREVIEW_WINDOW, cv2.WINDOW_AUTOSIZE)
    cv2.imshow(PREVIEW_WINDOW, sheet)
    answer = False
    while True:
        key = cv2.waitKey(100) & 0xFF            # some backends add extra high bits
        if key in (ord('s'), 13, 10):            # s, Enter (13 or 10 depending on backend)
            answer = True
            break
        if key in (27, ord('q')):                # Esc, q
            break
        if cv2.getWindowProperty(PREVIEW_WINDOW, cv2.WND_PROP_VISIBLE) < 1:
            print('Preview window closed.')
            break
    cv2.destroyAllWindows()
    cv2.waitKey(1)                               # let the GUI actually close the window
    return answer


def save(path, image):
    """imwrite returns False (no exception) on failure, so check it."""
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    if not cv2.imwrite(path, image):
        sys.exit(f'Could not write {path} (bad folder or file extension?)')
    print(f'Saved {path}')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('image')
    parser.add_argument('out')
    parser.add_argument('--no-mask', action='store_true', help='skip GrabCut')
    parser.add_argument('--iterations', type=int, default=5)
    args = parser.parse_args()

    img = cv2.imread(args.image)
    if img is None:
        sys.exit(f'Could not read {args.image}')

    x, y, w, h = cv2.selectROI('select target, then press Enter', img, showCrosshair=True)
    cv2.destroyAllWindows()
    cv2.waitKey(1)                       # let the GUI actually close the window
    if w == 0 or h == 0:
        sys.exit('No box selected, nothing saved.')

    crop = img[y:y + h, x:x + w]        # rows first

    if args.no_mask:
        save(args.out, crop)
        print(f'Crop was {w} x {h} px (from x={x}, y={y}), no mask')
        return

    mask = grabcut_mask(img, (x, y, w, h), args.iterations)
    mask_crop = mask[y:y + h, x:x + w]
    fg_fraction = (mask_crop > 0).mean()
    print(f'GrabCut: {fg_fraction:.0%} of the box is object')
    if fg_fraction < 0.05:
        print('Warning: almost nothing was kept. Try a slightly larger box.')

    if not ask_save(preview(crop, mask_crop)):
        sys.exit('Not saved.')

    save(args.out, crop)
    save(mask_path_for(args.out), mask_crop)
    print(f'Crop was {w} x {h} px (from x={x}, y={y})')


if __name__ == '__main__':
    main()
