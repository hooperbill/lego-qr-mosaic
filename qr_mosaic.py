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


def place_on_plate(matrix, N=32):
    mod = len(matrix)
    if mod > N - 2:
        raise ValueError(f"QR too large ({mod}x{mod}) for {N}x{N} plate")
    off = (N - mod) // 2
    grid = [[0] * N for _ in range(N)]
    for r, row in enumerate(matrix):
        for c, v in enumerate(row):
            if v:
                grid[r + off][c + off] = 1
    return grid, off


def force_center_white(grid, size=4):
    N = len(grid)
    start = (N - size) // 2
    for r in range(size):
        for c in range(size):
            grid[start + r][start + c] = 0
    return start, start


def fits_rect(g, r, c, h, w):
    N = len(g)
    if r + h > N or c + w > N:
        return False
    for rr in range(r, r + h):
        for cc in range(c, c + w):
            if g[rr][cc] != 1:
                return False
    return True


def cover(g, r, c, h, w):
    for rr in range(r, r + h):
        for cc in range(c, c + w):
            g[rr][cc] = 2


def pack_tiles(grid, use_corners=True):
    N = len(grid)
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

    for r in range(N):
        for c in range(N):
            if work[r][c] != 1:
                continue
            for h, w, name, part, dat in CATALOG:
                if fits_rect(work, r, c, h, w):
                    cover(work, r, c, h, w)
                    placements.append({
                        "r": r, "c": c, "h": h, "w": w,
                        "name": name, "part": part, "dat": dat,
                        "kind": "rect", "color": 0
                    })
                    break

    if not use_corners:
        return placements

    owner = [[-1] * N for _ in range(N)]
    for i, p in enumerate(placements):
        for rr in range(p["r"], p["r"] + p["h"]):
            for cc in range(p["c"], p["c"] + p["w"]):
                owner[rr][cc] = i

    removed = set()
    corners = []

    def is_small(i):
        if i < 0 or i in removed:
            return False
        return placements[i]["name"] in SMALL

    for r in range(N - 1):
        for c in range(N - 1):
            cells = [(r, c), (r, c + 1), (r + 1, c), (r + 1, c + 1)]
            black_cells = [(rr, cc) for rr, cc in cells if grid[rr][cc] == 1]
            if len(black_cells) != 3:
                continue
            ids = []
            ok = True
            for rr, cc in black_cells:
                i = owner[rr][cc]
                if not is_small(i):
                    ok = False
                    break
                p = placements[i]
                if (p["r"] < r or p["c"] < c or
                    p["r"] + p["h"] > r + 2 or p["c"] + p["w"] > c + 2):
                    ok = False
                    break
                ids.append(i)
            if not ok:
                continue
            ids = set(ids)
            if not ids:
                continue
            for i in ids:
                removed.add(i)
            miss = None
            for dr, dc in [(0, 0), (0, 1), (1, 0), (1, 1)]:
                if grid[r + dr][c + dc] != 1:
                    miss = (dr, dc)
                    break
            corners.append({
                "r": r, "c": c, "h": 2, "w": 2,
                "name": "Tile 2 x 2 Corner", "part": "14719", "dat": "14719.dat",
                "kind": "corner", "miss": miss, "color": 0
            })
            for rr, cc in black_cells:
                owner[rr][cc] = -2

    final = [p for i, p in enumerate(placements) if i not in removed] + corners
    return final


def write_ldr(placements, url, filename, N=32, center_white=None):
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

    def stud_center(r, c):
        return -310 + c * STUD, -310 + r * STUD

    def tile_origin(r, c, h, w):
        x0, z0 = stud_center(r, c)
        x1, z1 = stud_center(r + h - 1, c + w - 1)
        return (x0 + x1) / 2.0, (z0 + z1) / 2.0

    def default_wh(name):
        if "Corner" in name:
            return 2, 2
        a, b = name.replace("Tile ", "").split(" x ")
        return int(a), int(b)

    def rect_matrix(h, w, name):
        nh, nw = default_wh(name)
        if (h, w) == (nh, nw):
            return "1 0 0 0 1 0 0 0 1"
        if (h, w) == (nw, nh):
            return "0 0 -1 0 1 0 1 0 0"
        raise RuntimeError(f"Cannot rotate {name} to {h}x{w}")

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
        cr, cc, size = center_white
        x, z = tile_origin(cr, cc, size, size)
        lines.append("0 STEP")
        lines.append("0 // Center white tile")
        lines.append(f"1 {WHITE} {x:.1f} {Y_TILE} {z:.1f} 1 0 0 0 1 0 0 0 1 1751.dat")

    band = -1
    for p in sorted(placements, key=lambda p: (p["r"], p["c"])):
        b = p["r"] // 4
        if b != band:
            lines.append("0 STEP")
            lines.append(f"0 // Rows {b*4+1}-{min(N, b*4+4)}")
            band = b
        x, z = tile_origin(p["r"], p["c"], p["h"], p["w"])
        col = p.get("color", 0)
        if p["kind"] == "corner":
            mat = ROT[p["miss"]]
            dx, dz = CORNER_OFFSET[p["miss"]]
            x += dx
            z += dz
        else:
            mat = rect_matrix(p["h"], p["w"], p["name"])
        lines.append(f"1 {col} {x:.1f} {Y_TILE} {z:.1f} {mat} {p['dat']}")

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
    N = len(grid)
    CELL = 20
    margin = 30
    im = Image.new("RGB", (N * CELL + margin * 2, N * CELL + margin * 2 + 40), (232, 232, 228))
    draw = ImageDraw.Draw(im)
    draw.rectangle((margin - 2, margin + 30 - 2, margin + N * CELL + 1, margin + 30 + N * CELL + 1),
                   fill=(196, 198, 196), outline=(120, 120, 120))
    for r in range(N):
        for c in range(N):
            if grid[r][c] == 0:
                x = margin + c * CELL
                y = margin + 30 + (N - 1 - r) * CELL
                draw.ellipse((x + CELL // 2 - 2, y + CELL // 2 - 2,
                              x + CELL // 2 + 2, y + CELL // 2 + 2), outline=(170, 172, 170))
    for p in placements:
        x0 = margin + p["c"] * CELL
        visual_top_row = p["r"] + p["h"] - 1
        y0 = margin + 30 + (N - 1 - visual_top_row) * CELL
        if p.get("kind") == "white4":
            x1 = x0 + p["w"] * CELL - 1
            y1 = y0 + p["h"] * CELL - 1
            draw.rectangle((x0 + 1, y0 + 1, x1 - 1, y1 - 1), fill=(250, 250, 250), outline=(100, 100, 100))
        elif p["kind"] == "corner":
            miss = p["miss"]
            labels = {(0,0):"A", (0,1):"B", (1,0):"C", (1,1):"D"}
            for dr, dc in [(0, 0), (0, 1), (1, 0), (1, 1)]:
                if (dr, dc) == miss:
                    continue
                xx = x0 + dc * CELL
                yy = y0 + (1 - dr) * CELL
                draw.rectangle((xx + 1, yy + 1, xx + CELL - 2, yy + CELL - 2),
                               fill=(18, 18, 18), outline=(140, 90, 40))
            mx = x0 + miss[1] * CELL + 4
            my = y0 + (1 - miss[0]) * CELL + 4
            draw.text((mx, my), labels.get(miss, "?"), fill=(220, 100, 40))
        else:
            x1 = x0 + p["w"] * CELL - 1
            y1 = y0 + p["h"] * CELL - 1
            draw.rounded_rectangle((x0 + 1, y0 + 1, x1 - 1, y1 - 1),
                                   radius=2, fill=(18, 18, 18), outline=(70, 70, 70))
    if title:
        draw.text((margin, 8), title, fill=(30, 30, 30))
    im.save(path)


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
    matrix, version, mod = generate_qr_matrix(url)
    print(f"Version {version}, {mod}x{mod} modules")

    try:
        grid, off = place_on_plate(matrix)
    except ValueError as e:
        print(f"Error: {e}")
        print("Try a shorter URL or use a URL shortener.")
        return
    black = sum(sum(grid, []))
    print(f"Placed on 32x32 with offset {off} ({black} black modules)")

    center_white = None
    if args.center_white:
        cr, cc = force_center_white(grid)
        center_white = (cr, cc, 4)
        print(f"Forced 4x4 white at ({cr},{cc})")

    placements = pack_tiles(grid, use_corners=not args.no_corners)
    if center_white:
        cr, cc, size = center_white
        placements.append({
            "r": cr, "c": cc, "h": size, "w": size,
            "name": "Tile 4 x 4", "part": "1751", "dat": "1751.dat",
            "kind": "white4", "color": 15
        })

    print(f"\nParts: {len(placements)} pieces")
    counts = Counter(p["name"] for p in placements)
    for name, n in sorted(counts.items(), key=lambda x: (-x[1], x[0])):
        print(f"  {n:3d}  {name}")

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
    print("\nOpen the .io in BrickLink Studio (File → Open).")


if __name__ == "__main__":
    main()
