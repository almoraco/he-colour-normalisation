#!/usr/bin/env python3
"""
H&E colour normalisation for histology images.
Copyright (C) 2026  Alfonso Mora Corral

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU General Public License for more details.

Please have a look at the GNU General Public License
in <https://www.gnu.org/licenses/>.

---

This script harmonises the colour, tone and saturation of H&E-stained histology images
acquired on different microscopes or on different days.

Method: Reinhard et al. (2001) colour transfer in the CIE Lab colour space.
The mean and standard deviation of each Lab channel (L, a, b) are matched to
a common target computed as the batch average. A tissue mask (based on
luminance) excludes background pixels — white areas such as vessels, sinusoids
or empty space — from the statistics, so they do not bias the colour reference.
No spatial resampling is applied; output images are pixel-for-pixel identical
in resolution to their inputs.

Usage:
    python3 normalize_he.py INPUT_FOLDER [OUTPUT_FOLDER]

    INPUT_FOLDER  — folder containing the .tif/.tiff images to normalise.
                    All files with those extensions found directly inside the
                    folder are processed as a batch.
    OUTPUT_FOLDER — optional. If omitted, a 'normalized/' subfolder is created
                    inside INPUT_FOLDER.

Example:
    conda activate HEnormalization
    python3 normalize_he.py ~/histology/june_batch ~/histology/june_batch_normalised
"""

import sys
import numpy as np
import tifffile
from skimage import io, color, img_as_float, img_as_ubyte
from pathlib import Path

# Luminance threshold below which a pixel is considered tissue (not background)
WHITE_THRESH = 0.85  # normalised scale 0–1 (L / 100)

VALID_EXT = {".tif", ".tiff"}


def load_rgb(path):
    img = io.imread(path)
    if img.ndim == 2:
        img = np.stack([img] * 3, axis=-1)
    if img.shape[-1] == 4:
        img = img[..., :3]
    return img


def tissue_mask(rgb_float):
    lab = color.rgb2lab(rgb_float)
    L = lab[..., 0] / 100.0
    return L < WHITE_THRESH, lab


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    input_dir = Path(sys.argv[1]).expanduser()
    if len(sys.argv) >= 3:
        output_dir = Path(sys.argv[2]).expanduser()
    else:
        output_dir = input_dir / "normalized"
    output_dir.mkdir(parents=True, exist_ok=True)

    files = sorted(
        f for f in input_dir.iterdir()
        if f.suffix.lower() in VALID_EXT and f.is_file()
    )
    if not files:
        print(f"⚠️ No .tif/.tiff files found in {input_dir}")
        sys.exit(1)

    print(f"📂 Input folder:    {input_dir}")
    print(f"📂 Output folder:   {output_dir}")
    print(f"🔬Images found:    {len(files)}\n")

    print("💻 Loading images and computing Lab statistics (tissue pixels only)...")
    data = {}
    means, stds = [], []

    for path in files:
        rgb = load_rgb(path)
        rgb_f = img_as_float(rgb)
        mask, lab = tissue_mask(rgb_f)

        tissue_pixels = lab[mask]
        mean = tissue_pixels.mean(axis=0)
        std = tissue_pixels.std(axis=0)

        data[path] = {"lab": lab, "mean": mean, "std": std, "shape": rgb.shape}
        means.append(mean)
        stds.append(std)
        print(f"  {path.name:40s} shape={rgb.shape[:2]}  L,a,b mean={mean.round(2)}  std={std.round(2)}")

    target_mean = np.mean(means, axis=0)
    target_std = np.mean(stds, axis=0)
    print(f"\nBatch target: mean={target_mean.round(2)}  std={target_std.round(2)}")

    print("\n🎨 Applying Reinhard colour transfer (Lab)...")
    for path in files:
        d = data[path]
        lab = d["lab"].copy()
        mean, std = d["mean"], d["std"]

        std_safe = np.where(std < 1e-6, 1e-6, std)
        for c in range(3):
            lab[..., c] = (lab[..., c] - mean[c]) / std_safe[c] * target_std[c] + target_mean[c]

        lab[..., 0] = np.clip(lab[..., 0], 0, 100)

        rgb_norm = color.lab2rgb(lab)
        rgb_norm = np.clip(rgb_norm, 0, 1)
        rgb_out = img_as_ubyte(rgb_norm)

        out_path = output_dir / f"{path.stem}_normalized.tif"
        tifffile.imwrite(out_path, rgb_out, photometric="rgb")
        print(f"  -> {out_path}  shape={rgb_out.shape[:2]}  dtype={rgb_out.dtype}")

    print("\n✅ Done.")


if __name__ == "__main__":
    main()
