"""Render the two post images (1200 x 1500 px).

    python docs/images/make_images.py

Numbers come from docs/case-study.md and the demo scan. Status colors carry a
text label every time, never color alone.
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

OUT = Path(__file__).resolve().parent
SURFACE, INK, INK2, MUTED, RULE = "#fcfcfb", "#0b0b0b", "#52514e", "#8a8984", "#e4e3df"
TILE = "#f3f2ee"
GOOD, CRITICAL, SERIOUS, ACCENT = "#0ca30c", "#d03b3b", "#ec835a", "#2a78d6"
plt.rcParams["font.family"] = ["Segoe UI", "DejaVu Sans"]


def canvas():
    fig = plt.figure(figsize=(12, 15), dpi=100, facecolor=SURFACE)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1200)
    ax.set_ylim(1500, 0)
    ax.axis("off")
    return fig, ax


def box(ax, x, y, w, h, color=TILE, edge=None, lw=0):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=18",
                                fc=color, ec=edge or color, lw=lw))


def text(ax, x, y, s, size, color=INK, weight="normal", ha="left", va="top", **kw):
    ax.text(x, y, s, fontsize=size, color=color, fontweight=weight, ha=ha, va=va, **kw)


def rebuild_image():
    fig, ax = canvas()
    text(ax, 70, 70, "I rebuilt an app feature", 44, weight="bold")
    text(ax, 70, 132, "from its installer. No source code.", 44, weight="bold")
    text(ax, 70, 210, "Super Productivity v19.2.0, an open-source (MIT) to-do app.", 21, INK2)
    text(ax, 70, 244, "The feature: its “short syntax” task box.", 21, INK2)

    # what the feature does
    box(ax, 70, 295, 1060, 150)
    text(ax, 100, 318, "You type", 17, MUTED)
    text(ax, 100, 346, "Write report 1h #work +Q4 @friday 3pm", 24, INK, family="Consolas")
    text(ax, 100, 398, "→ a task with an estimate, a tag, a project and a due date", 19, INK2)

    # timeline
    text(ax, 70, 488, "Download to passing the app’s own tests:", 22, INK2)
    text(ax, 1130, 470, "22 min", 54, ACCENT, weight="bold", ha="right")
    steps = [("16:55", "Downloaded the installer (114 MB)"),
             ("17:02", "REA mapped the compiled app (1,390 files)"),
             ("17:05", "Found the feature in one 13.5 KB minified file"),
             ("17:12", "AI agent wrote the rebuild (845 lines)"),
             ("17:17", "All of the project’s own tests pass")]
    y0 = 572
    ax.plot([175, 175], [y0 + 12, y0 + 12 + 4 * 62], color=RULE, lw=3, zorder=1)
    for i, (t, label) in enumerate(steps):
        y = y0 + i * 62
        text(ax, 70, y, t, 20, MUTED, family="Consolas")
        ax.scatter([175], [y + 13], s=150, color=ACCENT if i == 4 else INK2, zorder=2,
                   edgecolors=SURFACE, linewidths=3)
        text(ax, 205, y - 1, label, 21, INK)

    # proof tiles
    text(ax, 70, 900, "Then I checked it against the original", 24, weight="bold")
    tiles = [("100,000", "/ 100,000", "outputs identical to the\noriginal compiled code"),
             ("238", "/ 238", "of the project’s own\ntests pass"),
             ("18", "/ 18", "planted bugs caught,\nso the check can fail")]
    for i, (big, small, label) in enumerate(tiles):
        x = 70 + i * 360
        box(ax, x, 955, 340, 230)
        text(ax, x + 28, 985, big, 46, INK, weight="bold")
        text(ax, x + 30, 1052, small, 20, MUTED)
        text(ax, x + 28, 1100, label, 18, INK2, linespacing=1.35)

    # the security turn
    box(ax, 70, 1225, 1060, 200, color="#fbf1ee")
    text(ax, 100, 1252, "The installer also contained", 21, INK2)
    text(ax, 100, 1285, "1,858 of the app’s original source files", 30, INK, weight="bold")
    text(ax, 100, 1335, "inside its source maps. Harmless here: the app is open source.", 19, INK2)
    text(ax, 100, 1368, "In a closed product, that build setting ships the whole codebase.", 19, INK2)
    text(ax, 70, 1458, "Super Productivity (MIT) · REA (github.com/morluto/rea) · repo: WhatShips", 15, MUTED)
    fig.savefig(OUT / "1-rebuilt-from-the-installer.png", facecolor=SURFACE)
    plt.close(fig)


def scan_image():
    fig, ax = canvas()
    text(ax, 70, 70, "Building got cheap.", 44, weight="bold")
    text(ax, 70, 132, "Check what you ship.", 44, weight="bold", color=ACCENT)
    text(ax, 70, 210, "The same small web shop, built two ways, scanned with WhatShips", 21, INK2)
    text(ax, 70, 244, "before publishing.", 21, INK2)

    cols = [(70, "Before: the common mistakes", CRITICAL, "✕  FAIL", [
                ("CRITICAL", CRITICAL, "Payments secret key inside\nthe JavaScript bundle"),
                ("HIGH", SERIOUS, "Source maps ship the\noriginal source code"),
                ("HIGH", SERIOUS, ".env.production copied\ninto the build"),
                ("LOW", MUTED, "Staging API address\nvisible to everyone")]),
            (620, "After: the fixes", GOOD, "✓  PASS", [
                ("FIXED", GOOD, "Key stays on our server;\nthe browser calls /api"),
                ("FIXED", GOOD, "No source maps in\nthe published build"),
                ("FIXED", GOOD, "Nothing copied in\nbut the page and bundle"),
                ("FIXED", GOOD, "Production endpoints only")])]
    for x, title, color, verdict, rows in cols:
        box(ax, x, 300, 510, 860, color=TILE)
        text(ax, x + 30, 330, title, 22, INK, weight="bold")
        box(ax, x + 30, 385, 200, 64, color=color)
        text(ax, x + 130, 417, verdict, 26, "white", weight="bold", ha="center", va="center")
        for i, (sev, sc, label) in enumerate(rows):
            y = 490 + i * 160
            ax.plot([x + 30, x + 480], [y - 18, y - 18], color=RULE, lw=1.5)
            ax.scatter([x + 38], [y + 9], s=110, color=sc, zorder=3)
            text(ax, x + 56, y, sev, 15, INK2, weight="bold")
            text(ax, x + 30, y + 30, label, 21, INK, linespacing=1.3)
    text(ax, 620 + 255, 1118, "0 findings, even at the strictest setting", 16, INK2, ha="center")

    text(ax, 70, 1200, "WhatShips scans a build folder, .asar, .zip or .deb before you release it.", 20, INK)
    text(ax, 70, 1236, "It flags source code in source maps, keys and tokens, packaged secret files,", 20, INK2)
    text(ax, 70, 1268, "internal endpoints and weak Electron settings, and can fail your CI.", 20, INK2)
    text(ax, 70, 1300, "Python standard library. Nothing to install.", 20, INK2)
    ax.plot([70, 1130], [1360, 1360], color=RULE, lw=1.5)
    text(ax, 70, 1385, "Anything inside a client build is public. Assume someone will read it.", 22, INK, weight="bold")
    text(ax, 70, 1458, "Demo keys are fake and generated per build · repo: WhatShips", 15, MUTED)
    fig.savefig(OUT / "2-check-what-you-ship.png", facecolor=SURFACE)
    plt.close(fig)


if __name__ == "__main__":
    rebuild_image()
    scan_image()
    print("wrote", *sorted(p.name for p in OUT.glob("*.png")))
