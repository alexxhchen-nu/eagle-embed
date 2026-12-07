"""Draws the README's section icons as static dot-matrix SVGs (assets/readme/icons/dots/*.svg).

They are drawn by hand in the visual style of Dots Engine (https://dotsengine.dev: lit dots on a dim lattice, soft halo).
They are NOT output of its engine: the engine itself only runs inside the Eagle plugin. Run:  python assets/readme/source/make-dot-icons.py
"""
from __future__ import annotations

import pathlib

OUT = pathlib.Path(__file__).resolve().parent.parent / "icons" / "dots"
LIT, DIM, ACCENT = "#4f6bff", "#8aa0ff", "#14161f"

# 11 columns; '#' is a lit dot, '*' a lit dot in the ink colour (a small accent), '.' is unlit.
ICONS: dict[str, list[str]] = {
    "download": [
        "....###....", "....###....", "....###....", "..#######..", "...#####...", "....###....", ".....#.....",
        "...........", "#.........#", "#.........#", "###########",
    ],
    "search": [
        "...#####...", "..#.....#..", ".#.......#.", ".#.......#.", ".#.......#.", "..#.....#..", "...#####...",
        ".......**..", "........**.", ".........**", "..........*",
    ],
    "shield": [
        "....###....", ".#########.", ".#.......#.", ".#..###..#.", ".#..###..#.", ".#.......#.", "..#.....#..",
        "..#.....#..", "...#...#...", "....#.#....", ".....#.....",
    ],
    "chip": [
        "...#.#.#...", ".#########.", ".#.......#.", "##.......##", ".#..###..#.", "##..###..##", ".#..###..#.",
        "##.......##", ".#.......#.", ".#########.", "...#.#.#...",
    ],
    "database": [
        "..#######..", ".#.......#.", ".#########.", ".#.......#.", ".#.......#.", ".#########.", ".#.......#.",
        ".#.......#.", ".#########.", ".#.......#.", "..#######..",
    ],
    "heart": [
        "...........", ".###...###.", "#####.#####", "###########", "###########", ".#########.", "..#######..",
        "...#####...", "....###....", ".....#.....", "...........",
    ],
    "model": [
        "...........", ".#########.", ".#.......#.", ".#.#...#.#.", ".#..#.#..#.", ".#...#...#.", ".#..#.#..#.",
        ".#.#...#.#.", ".#.......#.", ".#########.", "...........",
    ],
    "doc": [
        ".#######...", ".#.....##..", ".#.....#.#.", ".#.....###.", ".#.......#.", ".#.#####.#.", ".#.......#.",
        ".#.#####.#.", ".#.......#.", ".#.#####.#.", ".#########.",
    ],
}


def render(rows: list[str], cell: int = 12) -> str:
    h, w = len(rows), len(rows[0])
    r = cell * 0.36
    dim, lit, glow, ink = [], [], [], []
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            x, y = i * cell + cell / 2, j * cell + cell / 2
            if ch == ".":
                dim.append(f'<circle cx="{x}" cy="{y}" r="{r * 0.5:.1f}"/>')
            elif ch == "*":
                ink.append(f'<circle cx="{x}" cy="{y}" r="{r:.1f}"/>')
            else:
                glow.append(f'<circle cx="{x}" cy="{y}" r="{r + 2.2:.1f}"/>')
                lit.append(f'<circle cx="{x}" cy="{y}" r="{r:.1f}"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w * cell} {h * cell}" width="{w * cell}" height="{h * cell}" role="img">'
            f'<g fill="{DIM}" fill-opacity=".30">{"".join(dim)}</g>'
            f'<g fill="{LIT}" fill-opacity=".20">{"".join(glow)}</g>'
            f'<g fill="{LIT}">{"".join(lit)}</g>'
            f'<g fill="{ACCENT}">{"".join(ink)}</g></svg>')


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, rows in ICONS.items():
        assert all(len(r) == 11 for r in rows), (name, [len(r) for r in rows])
        (OUT / f"{name}.svg").write_text(render(rows), encoding="utf8")
    print("wrote", len(ICONS), "icons to", OUT)
