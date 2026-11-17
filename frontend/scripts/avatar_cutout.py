"""Remove the baked-in checkerboard/white background from the avatar preview.

Flood-fills "background-looking" pixels (light, low-saturation) starting only from the
top/left/right edges and the outer bottom corners, so the white shirt (enclosed by the
jacket) is not eaten. Then feathers the edge for a clean cut-out.
"""

import sys

import cv2
import numpy as np
from scipy import ndimage

src, out = sys.argv[1], sys.argv[2]
img = cv2.imread(src, cv2.IMREAD_COLOR)
h, w = img.shape[:2]
hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
s = hsv[..., 1].astype(int)
v = hsv[..., 2].astype(int)

# checker squares are ~#cccccc and #ffffff; diagonal area is pure white
bgish = (s < 22) & (v > 185)

# The white collar touches the checkerboard along one diagonal edge (same colours on both
# sides), so draw a 2px barrier along that edge before flood-filling. (One-off, measured
# on this 740x740 source image.)
barrier = np.zeros((h, w), np.uint8)
cv2.line(barrier, (301, 421), (261, 464), 1, 2)
bgish &= barrier == 0

labels, n = ndimage.label(bgish)
seeds = set()
seeds |= set(labels[0, :].tolist())
seeds |= set(labels[:, 0].tolist())
seeds |= set(labels[:, -1].tolist())
seeds |= set(labels[-1, : int(w * 0.20)].tolist())
seeds |= set(labels[-1, int(w * 0.87) :].tolist())
seeds.discard(0)
bg = np.isin(labels, list(seeds))

# close tiny holes in the person mask, drop specks
person = ~bg
person = ndimage.binary_opening(person, iterations=1)
person = ndimage.binary_fill_holes(person)
lab, k = ndimage.label(person)
sizes = ndimage.sum(person, lab, range(1, k + 1))
person = lab == (int(np.argmax(sizes)) + 1)

# soft edge: erode 1px, blur
mask = ndimage.binary_erosion(person, iterations=1).astype(np.float32)
mask = cv2.GaussianBlur(mask, (0, 0), 1.1)

# de-fringe: pull edge pixels' colour toward the interior to avoid a light halo
inner = cv2.erode(img, np.ones((3, 3), np.uint8), iterations=1)
edge = (mask > 0.02) & (mask < 0.98)
img2 = img.copy()
img2[edge] = (0.55 * inner[edge] + 0.45 * img[edge]).astype(np.uint8)

rgba = np.dstack([img2, (mask * 255).astype(np.uint8)])
cv2.imwrite(out, rgba)
print("person pixels", int(person.sum()), "of", h * w)
