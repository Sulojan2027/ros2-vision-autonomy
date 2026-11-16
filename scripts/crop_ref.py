"""Drag a box around the object, press Enter, and the crop is saved.

Usage: python scripts/crop_ref.py <input image> <output crop>
Run from a normal Ubuntu terminal (it opens a window).
"""
import sys

import cv2


def main():
    if len(sys.argv) != 3:
        print('Usage: python scripts/crop_ref.py <input image> <output crop>')
        sys.exit(1)
    in_path, out_path = sys.argv[1], sys.argv[2]

    img = cv2.imread(in_path)
    if img is None:
        print(f'Could not read {in_path}')
        sys.exit(1)

    # Drag a box, then press Enter or Space. Press c to cancel.
    x, y, w, h = cv2.selectROI('select target, then press Enter', img, showCrosshair=True)
    cv2.destroyAllWindows()

    if w == 0 or h == 0:
        print('No box selected, nothing saved.')
        sys.exit(1)

    crop = img[y:y + h, x:x + w]        # rows first
    cv2.imwrite(out_path, crop)
    print(f'Saved {out_path}: {w} x {h} px (from x={x}, y={y})')


if __name__ == '__main__':
    main()
