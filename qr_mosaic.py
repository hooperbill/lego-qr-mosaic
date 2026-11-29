#!/usr/bin/env python3
"""
LEGO QR Mosaic Generator
Generates a scannable QR code as a BrickLink Studio .io file
using black tiles on a 32x32 baseplate.
"""

import argparse
from urllib.parse import urlparse
import os
import zipfile
from collections import Counter

try:
    import segno
except ImportError:
    print("Missing dependency: pip install segno")
    raise

try:
    from PIL import Image, ImageDraw
except ImportError:
    print("Missing dependency: pip install Pillow")
    raise


def generate_qr_matrix(url: str, error: str = "M"):
    qr = segno.make(url, error=error)
    matrix = [list(row) for row in qr.matrix]
    return matrix, qr.version, len(matrix)


def place_on_plate(matrix, plate_size=32):
    module_size = len(matrix)
    if module_size > plate_size - 2:
        raise ValueError(f"QR too large ({module_size}x{module_size}) for {plate_size}x{plate_size} plate")
    offset = (plate_size - module_size) // 2
    grid = [[0] * plate_size for _ in range(plate_size)]
    for row_index, row in enumerate(matrix):
        for col_index, value in enumerate(row):
            if value:
                grid[row_index + offset][col_index + offset] = 1
    return grid, offset


def force_center_white(grid, size=4):
    plate_size = len(grid)
    start = (plate_size - size) // 2
    for row_offset in range(size):
        for col_offset in range(size):
            grid[start + row_offset][start + col_offset] = 0
    return start, start


def fits_rect(grid, row, col, height, width):
    plate_size = len(grid)
    if row + height > plate_size or col + width > plate_size:
        return False
    for sub_row in range(row, row + height):
        for sub_col in range(col, col + width):
            if grid[sub_row][sub_col] != 1:
                return False
    return True


def cover(grid, row, col, height, width):
    for sub_row in range(row, row + height):
        for sub_col in range(col, col + width):
            grid[sub_row][sub_col] = 2


def pack_tiles(grid, use_corners=True):
    plate_size = len(grid)
    work = [row[:] for row in grid]
    placements = []

    CATALOG = [
        (2, 6, "Tile 2 x 6", "69729", "69729.dat"),
        (6, 2, "Tile 2 x 6", "69729", "69729.dat"),
        (2, 4, "Tile 2 x 4", "87079", "87079.dat"),
        (4, 2, "Tile 2 x 4", "87079", "87079.dat"),
        (2, 3, "Tile 2 x 3", "26603", "26603.dat"),
        (3, 2, "Tile 2 x 3", "26603", "26603.dat"),
        (2, 2, "Tile 2 x 2", "3068", "3068b.dat"),
        (1, 8, "Tile 1 x 8", "4162", "4162.dat"),
        (8, 1, "Tile 1 x 8", "4162", "4162.dat"),
        (1, 6, "Tile 1 x 6", "6636", "6636.dat"),
        (6, 1, "Tile 1 x 6", "6636", "6636.dat"),
        (1, 4, "Tile 1 x 4", "2431", "2431.dat"),
        (4, 1, "Tile 1 x 4", "2431", "2431.dat"),
        (1, 3, "Tile 1 x 3", "63864", "63864.dat"),
        (3, 1, "Tile 1 x 3", "63864", "63864.dat"),
        (1, 2, "Tile 1 x 2", "3069", "3069b.dat"),
        (2, 1, "Tile 1 x 2", "3069", "3069b.dat"),
        (1, 1, "Tile 1 x 1", "3070", "3070b.dat"),
    ]
    SMALL = {"Tile 1 x 1", "Tile 1 x 2"}

    for row in range(plate_size):
        for col in range(plate_size):
            if work[row][col] != 1:
                continue
            for height, width, name, part, dat in CATALOG:
                if fits_rect(work, row, col, height, width):
                    cover(work, row, col, height, width)
                    placements.append({
                        "row": row, "col": col, "height": height, "width": width,
                        "name": name, "part": part, "dat": dat,
                        "kind": "rect", "color": 0
                    })
                    break

    if not use_corners:
        return placements

    owner = [[-1] * plate_size for _ in range(plate_size)]
    for index, placement in enumerate(placements):
        for sub_row in range(placement["row"], placement["row"] + placement["height"]):
            for sub_col in range(placement["col"], placement["col"] + placement["width"]):
                owner[sub_row][sub_col] = index

    removed = set()
    corners = []

    def is_small(placement_index):
        if placement_index < 0 or placement_index in removed:
            return False
        return placements[placement_index]["name"] in SMALL

    for row in range(plate_size - 1):
        for col in range(plate_size - 1):
            cells = [(row, col), (row, col + 1), (row + 1, col), (row + 1, col + 1)]
            black_cells = [(cell_row, cell_col) for cell_row, cell_col in cells if grid[cell_row][cell_col] == 1]
            if len(black_cells) != 3:
                continue
            ids = []
            ok = True
            for cell_row, cell_col in black_cells:
                index = owner[cell_row][cell_col]
                if not is_small(index):
                    ok = False
                    break
                placement = placements[index]
                if (placement["row"] < row or placement["col"] < col or
                    placement["row"] + placement["height"] > row + 2 or
                    placement["col"] + placement["width"] > col + 2):
                    ok = False
                    break
                ids.append(index)
            if not ok:
                continue
            ids = set(ids)
            if not ids:
                continue
            for index in ids:
                removed.add(index)
            miss = None
            for delta_row, delta_col in [(0, 0), (0, 1), (1, 0), (1, 1)]:
                if grid[row + delta_row][col + delta_col] != 1:
                    miss = (delta_row, delta_col)
                    break
            corners.append({
                "row": row, "col": col, "height": 2, "width": 2,
                "name": "Tile 2 x 2 Corner", "part": "14719", "dat": "14719.dat",
                "kind": "corner", "miss": miss, "color": 0
            })
            for cell_row, cell_col in black_cells:
                owner[cell_row][cell_col] = -2

    final = [placement for index, placement in enumerate(placements) if index not in removed] + corners
    return final


def write_ldr(placements, url, filename, plate_size=32, center_white=None):
    ROT = {
        (0, 0): "-1 0 0 0 1 0 0 0 -1",
        (0, 1): "0 0 1 0 1 0 -1 0 0",
        (1, 1): "1 0 0 0 1 0 0 0 1",
        (1, 0): "0 0 -1 0 1 0 1 0 0",
    }
    CORNER_OFFSET = {
        (0, 0): ( 10,  10),
        (0, 1): (-10,  10),
        (1, 0): ( 10, -10),
        (1, 1): (-10, -10),
    }
    STUD = 20
    Y_TILE = -8
    BLACK, WHITE, LBG = 0, 15, 71

    def stud_center(row, col):
        return -310 + col * STUD, -310 + row * STUD

    def tile_origin(row, col, height, width):
        x0, z0 = stud_center(row, col)
        x1, z1 = stud_center(row + height - 1, col + width - 1)
        return (x0 + x1) / 2.0, (z0 + z1) / 2.0

    def default_wh(name):
        if "Corner" in name:
            return 2, 2
        a, b = name.replace("Tile ", "").split(" x ")
        return int(a), int(b)

    def rect_matrix(height, width, name):
        natural_height, natural_width = default_wh(name)
        if (height, width) == (natural_height, natural_width):
            return "1 0 0 0 1 0 0 0 1"
        if (height, width) == (natural_width, natural_height):
            return "0 0 -1 0 1 0 1 0 0"
        raise RuntimeError(f"Cannot rotate {name} to {height}x{width}")

    lines = [
        "0 LEGO QR Mosaic",
        f"0 Name: {os.path.basename(filename)}",
        "0 Author: LEGO QR Mosaic Generator",
        "0 !LICENSE Redistributable under CC BY 4.0",
        f"0 // Encodes {url}",
        "",
        "0 STEP",
        "0 // Baseplate",
        f"1 {LBG} 0 0 0 1 0 0 0 1 0 0 0 1 3811.dat",
    ]

    if center_white:
        center_row, center_col, size = center_white
        x, z = tile_origin(center_row, center_col, size, size)
        lines.append("0 STEP")
        lines.append("0 // Center white tile")
        lines.append(f"1 {WHITE} {x:.1f} {Y_TILE} {z:.1f} 1 0 0 0 1 0 0 0 1 1751.dat")

    band = -1
    for placement in sorted(placements, key=lambda p: (p["row"], p["col"])):
        band_index = placement["row"] // 4
        if band_index != band:
            lines.append("0 STEP")
            lines.append(f"0 // Rows {band_index*4+1}-{min(plate_size, band_index*4+4)}")
            band = band_index
        x, z = tile_origin(placement["row"], placement["col"], placement["height"], placement["width"])
        color = placement.get("color", 0)
        if placement["kind"] == "corner":
            matrix = ROT[placement["miss"]]
            dx, dz = CORNER_OFFSET[placement["miss"]]
            x += dx
            z += dz
        else:
            matrix = rect_matrix(placement["height"], placement["width"], placement["name"])
        lines.append(f"1 {color} {x:.1f} {Y_TILE} {z:.1f} {matrix} {placement['dat']}")

    with open(filename, "w", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def write_io(ldr_path, io_path, part_count):
    with open(ldr_path) as f:
        ldr_text = f.read()
    info = f"StudioVersion=2.0\nUnit=LDU\nPartCount={part_count}\n"
    with zipfile.ZipFile(io_path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("model.ldr", ldr_text)
        z.writestr("model2.ldr", ldr_text)
        z.writestr("modelv1.ldr", ldr_text)
        z.writestr(".INFO", info)


def save_preview(grid, placements, path, title=""):
    plate_size = len(grid)
    CELL = 20
    margin = 30
    image = Image.new("RGB", (plate_size * CELL + margin * 2, plate_size * CELL + margin * 2 + 40), (232, 232, 228))
    draw = ImageDraw.Draw(image)
    draw.rectangle((margin - 2, margin + 30 - 2, margin + plate_size * CELL + 1, margin + 30 + plate_size * CELL + 1),
                   fill=(196, 198, 196), outline=(120, 120, 120))
    for row in range(plate_size):
        for col in range(plate_size):
            if grid[row][col] == 0:
                x = margin + col * CELL
                y = margin + 30 + (plate_size - 1 - row) * CELL
                draw.ellipse((x + CELL // 2 - 2, y + CELL // 2 - 2,
                              x + CELL // 2 + 2, y + CELL // 2 + 2), outline=(170, 172, 170))
    for placement in placements:
        x0 = margin + placement["col"] * CELL
        visual_top_row = placement["row"] + placement["height"] - 1
        y0 = margin + 30 + (plate_size - 1 - visual_top_row) * CELL
        if placement.get("kind") == "white4":
            x1 = x0 + placement["width"] * CELL - 1
            y1 = y0 + placement["height"] * CELL - 1
            draw.rectangle((x0 + 1, y0 + 1, x1 - 1, y1 - 1), fill=(250, 250, 250), outline=(100, 100, 100))
        elif placement["kind"] == "corner":
            miss = placement["miss"]
            labels = {(0,0):"A", (0,1):"B", (1,0):"C", (1,1):"D"}
            for delta_row, delta_col in [(0, 0), (0, 1), (1, 0), (1, 1)]:
                if (delta_row, delta_col) == miss:
                    continue
                xx = x0 + delta_col * CELL
                yy = y0 + (1 - delta_row) * CELL
                draw.rectangle((xx + 1, yy + 1, xx + CELL - 2, yy + CELL - 2),
                               fill=(18, 18, 18), outline=(140, 90, 40))
            mx = x0 + miss[1] * CELL + 4
            my = y0 + (1 - miss[0]) * CELL + 4
            draw.text((mx, my), labels.get(miss, "?"), fill=(220, 100, 40))
        else:
            x1 = x0 + placement["width"] * CELL - 1
            y1 = y0 + placement["height"] * CELL - 1
            draw.rounded_rectangle((x0 + 1, y0 + 1, x1 - 1, y1 - 1),
                                   radius=2, fill=(18, 18, 18), outline=(70, 70, 70))
    if title:
        draw.text((margin, 8), title, fill=(30, 30, 30))
    image.save(path)


def main():
    parser = argparse.ArgumentParser(description="Generate a LEGO QR mosaic as a Studio .io file")
    parser.add_argument("url", nargs="?", help="URL to encode (if omitted, you will be prompted)")
    parser.add_argument("--center-white", action="store_true", help="Place a 4x4 white tile in the center")
    parser.add_argument("--no-corners", action="store_true", help="Disable 2x2 corner tiles")
    parser.add_argument("--output", "-o", default="qr_mosaic", help="Base name for output files")
    args = parser.parse_args()

    url = args.url
    if not url:
        url = input("Enter URL to encode: ").strip()
    if not url:
        print("No URL provided.")
        return

    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        print(f"Error: '{url}' is not a valid URL.")
        print("URLs must start with http:// or https://")
        return

    print(f"Generating QR for: {url}")
    matrix, version, module_size = generate_qr_matrix(url)
    print(f"Version {version}, {module_size}x{module_size} modules")

    try:
        grid, offset = place_on_plate(matrix)
    except ValueError as error:
        print(f"Error: {error}")
        print("Try a shorter URL or use a URL shortener.")
        return
    black_count = sum(sum(grid, []))
    print(f"Placed on 32x32 with offset {offset} ({black_count} black modules)")

    center_white = None
    if args.center_white:
        center_row, center_col = force_center_white(grid)
        center_white = (center_row, center_col, 4)
        print(f"Forced 4x4 white at ({center_row},{center_col})")

    placements = pack_tiles(grid, use_corners=not args.no_corners)
    if center_white:
        center_row, center_col, size = center_white
        placements.append({
            "row": center_row, "col": center_col, "height": size, "width": size,
            "name": "Tile 4 x 4", "part": "1751", "dat": "1751.dat",
            "kind": "white4", "color": 15
        })

    print(f"\nParts: {len(placements)} pieces")
    counts = Counter(placement["name"] for placement in placements)
    for name, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        print(f"  {count:3d}  {name}")

    base = args.output
    ldr_path = f"{base}.ldr"
    io_path = f"{base}.io"
    png_path = f"{base}.png"

    write_ldr(placements, url, ldr_path, center_white=center_white)
    write_io(ldr_path, io_path, 1 + len(placements))
    save_preview(grid, placements, png_path, title=url)

    print(f"\nWrote:")
    print(f"  {io_path}")
    print(f"  {ldr_path}")
    print(f"  {png_path}")
    print("\nOpen the .io in BrickLink Studio (File \u2192 Open).")


if __name__ == "__main__":
    main()
