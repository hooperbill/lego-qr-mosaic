# LEGO QR Mosaic Generator

Generate a scannable QR code as a BrickLink Studio `.io` file using black tiles on a 32×32 baseplate.

## Install

```bash
pip install -r requirements.txt
```

## Usage

```bash
# Basic
python qr_mosaic.py "https://www.redmountainbricks.com"

# With a 4x4 white tile in the center
python qr_mosaic.py "https://go.435locals.com" --center-white

# Custom output name
python qr_mosaic.py "https://example.com" -o my_qr
```

The script creates:
- `*.io` — open in BrickLink Studio (File → Open)
- `*.ldr` — fallback LDraw file
- `*.png` — preview of the tile layout

## Options

- `--center-white` — force a 4×4 white tile in the middle of the QR
- `--no-corners` — disable Tile 2×2 Corner (14719) optimization
- `-o NAME` — base name for output files

## Notes

- Uses Version 2 or 3 QR codes (fits comfortably on 32×32 with quiet zone).
- ECC M is used by default. The center white tile removes a small number of modules; most scanners will still decode it.
- Baseplate is Light Bluish Gray (#3811). Black tiles only (plus optional white 4×4).
- Tile packing prefers larger rectangles, then replaces leftover L-shapes of 1×1/1×2 with corner tiles.

## Requirements

- Python 3.8+
- `segno`
- `Pillow`
