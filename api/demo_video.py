"""Generate the silent, fictional 60-second test source. No real match or reference tracks."""

import math
import random
import sys
from pathlib import Path

import av
from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT, RATE = 960, 540, 20
FORMATION = [(4, 34), (21, 9), (18, 28), (22, 43), (26, 59), (40, 20),
             (35, 36), (42, 51), (56, 9), (59, 31), (61, 55)]


def project(x, y):
    """Perspective from a high midfield camera, in fictional pitch metres."""
    scale = 7.2 / (1 - y * 0.005)
    return round(480 + (x - 52.5) * scale), round(92 + y * scale * 0.57)


def field():
    rng = random.Random(71)
    image = Image.new("RGB", (WIDTH, HEIGHT), "#102638")
    draw = ImageDraw.Draw(image)
    for y in range(0, 60, 5):
        for x in range(0, WIDTH, 5):
            tone = rng.choice(("#1b4959", "#486c77", "#0c1b26", "#394359", "#8c6856"))
            draw.ellipse((x, y, x + 3, y + 4), fill=tone)
    draw.rectangle((0, 58, WIDTH, 77), fill="#092435")
    font = ImageFont.load_default(size=10)
    for x in range(11, WIDTH, 120):
        draw.text((x, 62), "M A T C H L E N S", font=font, fill="#8be1ce")
    draw.rectangle((0, 78, WIDTH, HEIGHT), fill="#12634e")
    for i in range(-3, 17):
        x = 7.5 * i
        draw.polygon([project(x, -3), project(x + 7.5, -3), project(x + 7.5, 78),
                      project(x, 78)], fill=("#21865c" if i % 2 else "#1c7957"))
    # Add fine, static grass texture, keeping compression predictable.
    for _ in range(45000):
        draw.point((rng.randrange(WIDTH), rng.randrange(79, HEIGHT)),
                   fill=rng.choice(("#31885e", "#196f53")))

    def line(points):
        draw.line([project(x, y) for x, y in points], fill="#c7ecd1", width=2)

    line([(0, 0), (105, 0), (105, 68), (0, 68), (0, 0)])
    line([(52.5, 0), (52.5, 68)])
    line([(52.5 + 9.15 * math.sin(i / 25), 34 + 9.15 * math.cos(i / 25))
          for i in range(159)])
    for x, side in [(0, 1), (105, -1)]:
        for depth, radius in [(16.5, 20.16), (5.5, 9.16), (-2, 3.66)]:
            edge = x + depth * side
            line([(x, 34 - radius), (edge, 34 - radius), (edge, 34 + radius),
                  (x, 34 + radius)])
        line([(x + side * (11 + 9.15 * math.cos(i / 25)), 34 + 9.15 * math.sin(i / 25))
              for i in range(-23, 24)])
    for pos in (11, 52.5, 94):
        draw.circle(project(pos, 34), 2, fill="white")
    draw.rounded_rectangle((26, 18, 257, 49), radius=7, fill="#07172a")
    draw.rounded_rectangle((95, 18, 141, 49), radius=4, fill="#78f0cb")
    font = ImageFont.load_default(size=16)
    for x, label in [(45, "NBK"), (101, "0   0"), (151, "HBR")]:
        draw.text((x, 25), label, fill="#07172a" if x == 101 else "white", font=font)
    draw.rounded_rectangle((797, 18, 934, 49), radius=7, fill="#07172a")
    draw.text((812, 27), "SYNTHETIC DEMO", fill="#9af4d5", font=ImageFont.load_default(size=12))
    return image


def player(draw, x, y, kit, stride, skin):
    scale = 0.8 + y / 1150
    draw.ellipse((x - 6, y - 2, x + 12, y + 2), fill="#155b44")
    for sign in (-1, 1):
        dx = sign * (2 + stride * 2)
        draw.line((x + sign * 2, y - 10 * scale, x + dx, y - 1), fill=skin, width=3)
        draw.line((x + dx, y - 5 * scale, x + dx, y - 1), fill=kit, width=2)
        draw.line((x + dx, y, x + dx + sign * 2, y), fill="#101d30", width=2)
        draw.line((x + sign * 3, y - 16 * scale, x + sign * 5, y - (11 + stride) * scale),
                  fill=skin, width=2)
    draw.rectangle((x - 3, y - 11 * scale, x + 3, y - 7 * scale), fill="#102139")
    draw.rounded_rectangle((x - 4, y - 18 * scale, x + 4, y - 10 * scale), radius=2, fill=kit)
    draw.line((x - 2, y - 16 * scale, x - 2, y - 13 * scale), fill="#97b9cb")
    draw.circle((x, y - 20 * scale), 2.8 * scale, fill=skin)
    draw.circle((x, y - 21 * scale), 2.3 * scale, fill="#272126")


def labels(second):
    """Fictional foot points and ball centre for rendering and offline scoring only."""
    positions = []
    for side in (0, 1):
        for i, (x, y) in enumerate(FORMATION):
            if side:
                x, y = 105 - x, 68 - y
            x += (1 if not i else 7) * math.sin(second * 0.35 + i / 8)
            y += 4 * math.cos(second * 0.52 + i + side)
            positions.append(project(x, y))
    route = (6, 5, 8, 9, 7, 10, 7, 6, 3, 2)
    slot = int(second // 3)
    mix = min(1, max(0, second % 3 - 1.6))
    a, b = (positions[route[j % len(route)]] for j in (slot, slot + 1))
    bx, by = (round(u + (v - u) * mix) for u, v in zip(a, b, strict=True))
    return positions, (bx + 7, by)


def render(base, second):
    image = base.copy()
    draw = ImageDraw.Draw(image)
    draw.text((199, 26), f"00:{int(second):02}", fill="#b7dadb",
              font=ImageFont.load_default(size=14))
    positions, (bx, by) = labels(second)
    for i, (x, y) in sorted(enumerate(positions), key=lambda item: item[1][1]):
        kit = "#fffaf0" if i < 11 else "#ff6741"
        if not i % 11:
            kit = "#f4e550"
        player(draw, x, y, kit, math.sin(9 * second + i), "#995949" if i % 3 else "#eab68c")
    draw.circle((bx, by), 4, fill="white", outline="#203042")
    draw.circle((bx, by - 1), 1, fill="#203042")
    return image


def generate(path, seconds=60):
    base = field()
    with av.open(str(path), "w", format="mp4") as video:
        stream = video.add_stream("libx264", rate=RATE, options={"preset": "veryfast", "crf": "20"})
        stream.cctx.width, stream.cctx.height = WIDTH, HEIGHT
        stream.cctx.pix_fmt = "yuv420p"
        stream.cctx.thread_count = 2
        for i in range(seconds * RATE):
            frame = av.VideoFrame.from_image(render(base, i / RATE))
            frame.pts = i
            video.mux(stream.encode(frame))
        video.mux(stream.encode())


if __name__ == "__main__":
    generate(Path(sys.argv[1]) / "source.mp4")
