#!/usr/bin/env python3
"""Generate the animated GIFs in diagrams/gifs/ with Pillow (no external services).
   python3 scripts/make_gifs.py
"""
import math, pathlib
from PIL import Image, ImageDraw, ImageFont

OUT = pathlib.Path(__file__).resolve().parent.parent / "diagrams" / "gifs"
OUT.mkdir(parents=True, exist_ok=True)
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
def F(s=16, b=False): return ImageFont.truetype(BOLD_PATH if b else FONT_PATH, s)

BG, INK, MUTED = (255, 255, 255), (30, 30, 40), (120, 120, 130)
PAL = {"A": (66, 133, 244), "B": (52, 168, 83), "C": (251, 188, 5), "D": (234, 67, 53), "E": (156, 39, 176)}
GREY = (210, 210, 215)

def save(frames, name, duration):
    frames[0].save(OUT / name, save_all=True, append_images=frames[1:], duration=duration, loop=0, optimize=False)
    print("wrote", OUT / name, len(frames), "frames")

def text(d, xy, s, size=16, fill=INK, bold=False, anchor="la"):
    d.text(xy, s, font=F(size, bold), fill=fill, anchor=anchor)

def hold(frames, n): frames.extend([frames[-1]] * n)

# ---------------------------------------------------------------- 1. consistent hashing
def consistent_hashing():
    W, H = 760, 520; cx, cy, R = 270, 270, 180
    keys = [("user:42", 40), ("user:7", 110), ("order:9", 160), ("cart:3", 215), ("user:99", 300), ("img:5", 340)]
    def owner(angle, nodes):
        cands = sorted(nodes, key=lambda n: n[1])
        for n in cands:
            if n[1] >= angle: return n
        return cands[0]
    def pt(a, r=R): return (cx + r * math.cos(math.radians(a - 90)), cy + r * math.sin(math.radians(a - 90)))
    def frame(nodes, title, sub, highlight=None, moved=()):
        im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
        text(d, (W // 2, 22), title, 20, bold=True, anchor="mm"); text(d, (W // 2, 50), sub, 14, MUTED, anchor="mm")
        d.ellipse((cx - R, cy - R, cx + R, cy + R), outline=GREY, width=3)
        for k, a in keys:
            n = owner(a, nodes); col = PAL[n[0]]
            x, y = pt(a); x2, y2 = pt(n[1])
            d.line((x, y, x2, y2), fill=col if k not in moved else (255, 120, 120), width=2)
            d.ellipse((x - 6, y - 6, x + 6, y + 6), fill=(255, 120, 120) if k in moved else col)
            lx, ly = pt(a, R + 34); text(d, (lx, ly), k, 12, INK, anchor="mm")
        for n in nodes:
            x, y = pt(n[1]); col = PAL[n[0]]; rr = 22 if n[0] == highlight else 16
            d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=col, outline=INK, width=2)
            text(d, (x, y), n[0], 14, BG, True, "mm")
        # legend
        lx, ly = 560, 110
        text(d, (lx, ly), "Nodes on the ring", 15, bold=True)
        for i, n in enumerate(sorted(nodes, key=lambda n: n[1])):
            y = ly + 30 + i * 26; d.ellipse((lx, y, lx + 14, y + 14), fill=PAL[n[0]])
            text(d, (lx + 22, y - 2), f"Node {n[0]}  @ {n[1]}°", 13)
        text(d, (lx, 330), "A key walks clockwise to", 13, MUTED); text(d, (lx, 348), "the first node it meets.", 13, MUTED)
        text(d, (lx, 380), "Red = keys that moved", 13, (200, 60, 60)); text(d, (lx, 398), "when the ring changed.", 13, (200, 60, 60))
        return im
    base = [("A", 0), ("B", 90), ("C", 180), ("D", 270)]
    fr = []
    fr.append(frame(base, "Consistent hashing", "4 nodes, 6 keys. Each key is owned by the next node clockwise.")); hold(fr, 14)
    for k, a in keys:
        fr.append(frame(base, "Consistent hashing", f"{k} → hash {a}° → walks clockwise → Node {owner(a, base)[0]}", highlight=owner(a, base)[0])); hold(fr, 5)
    hold(fr, 6)
    with_e = base + [("E", 135)]
    moved = [k for k, a in keys if owner(a, base) != owner(a, with_e)]
    fr.append(frame(with_e, "Add Node E at 135°", f"Only keys in (90°, 135°] move: {', '.join(moved) or 'none'}. Everything else stays put.", highlight="E", moved=moved)); hold(fr, 22)
    without_b = [n for n in with_e if n[0] != "B"]
    moved2 = [k for k, a in keys if owner(a, with_e) != owner(a, without_b)]
    fr.append(frame(without_b, "Remove Node B", f"Only B's keys move to its successor E: {', '.join(moved2) or 'none'}", highlight="E", moved=moved2)); hold(fr, 22)
    fr.append(frame(without_b, "vs. hash(key) % N", "With modulo hashing, adding or removing ONE node would remap ~80% of all keys.", moved=[k for k, _ in keys])); hold(fr, 22)
    save(fr, "consistent-hashing.gif", 120)

# ---------------------------------------------------------------- 2. token bucket
def token_bucket():
    W, H = 760, 460; cap = 10; rate = 2.0  # tokens / sec
    tokens = float(cap); t = 0.0; dt = 0.1
    # request schedule: (time, count)
    reqs = {0.5: 3, 1.0: 4, 1.5: 5, 2.0: 1, 3.0: 6, 3.2: 2, 5.0: 1, 6.0: 4, 6.1: 4}
    log = []
    fr = []
    def frame(tokens, t, msg, last):
        im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
        text(d, (W // 2, 22), "Token bucket rate limiter", 20, bold=True, anchor="mm")
        text(d, (W // 2, 48), f"capacity b = {cap} tokens, refill r = {rate:.0f} tokens/s   —   t = {t:4.1f}s", 14, MUTED, anchor="mm")
        bx, by, bw, bh = 80, 90, 160, 300
        d.rectangle((bx, by, bx + bw, by + bh), outline=INK, width=3)
        full = int(round(tokens))
        for i in range(full):
            y = by + bh - 28 * (i + 1) + 4; d.rounded_rectangle((bx + 10, y, bx + bw - 10, y + 22), 6, fill=PAL["C"], outline=INK)
            text(d, (bx + bw // 2, y + 11), "token", 11, INK, anchor="mm")
        text(d, (bx + bw // 2, by + bh + 18), f"{tokens:.1f} / {cap} tokens", 14, bold=True, anchor="mm")
        d.polygon([(bx + bw // 2 - 8, by - 30), (bx + bw // 2 + 8, by - 30), (bx + bw // 2, by - 8)], fill=PAL["C"])
        text(d, (bx + bw // 2 + 20, by - 32), f"+{rate:.0f}/s refill (lazy)", 12, MUTED)
        text(d, (300, 100), "Requests", 15, bold=True)
        for i, (lt, n, ok, rej) in enumerate(log[-9:]):
            y = 126 + i * 30; col = PAL["B"] if rej == 0 else (PAL["D"] if ok == 0 else (230, 140, 20))
            d.rounded_rectangle((300, y, 700, y + 24), 6, fill=(245, 245, 247), outline=col, width=2)
            text(d, (310, y + 12), f"t={lt:3.1f}s  burst of {n}  →  {ok} allowed, {rej} rejected (429)", 13, INK, anchor="lm")
        text(d, (300, 400), msg, 14, (200, 60, 60) if "429" in msg else PAL["B"], bold=True)
        text(d, (300, 425), "Bursts up to b are allowed; sustained rate is capped at r.", 13, MUTED)
        return im
    last_t = 0.0
    while t <= 7.0 + 1e-9:
        tokens = min(cap, tokens + rate * dt)
        key = round(t, 1); msg = ""
        if key in reqs:
            n = reqs[key]; ok = min(n, int(tokens)); rej = n - ok; tokens -= ok
            log.append((key, n, ok, rej)); msg = f"{ok} allowed" + (f", {rej} got 429 (Retry-After ≈ {1/rate:.1f}s)" if rej else "")
            fr.append(frame(tokens, t, msg, log[-1])); hold(fr, 8)
        else:
            fr.append(frame(tokens, t, msg, None))
        t += dt
    hold(fr, 15)
    save(fr, "token-bucket.gif", 70)

# ---------------------------------------------------------------- 3. fan-out
def fanout():
    W, H = 800, 520
    followers = [f"u{i}" for i in range(8)]
    def frame(title, sub, stage, celeb=False, lit=()):
        im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
        text(d, (W // 2, 22), title, 20, bold=True, anchor="mm"); text(d, (W // 2, 48), sub, 14, MUTED, anchor="mm")
        # author
        ax, ay = 90, 260; col = PAL["E"] if celeb else PAL["A"]
        d.ellipse((ax - 30, ay - 30, ax + 30, ay + 30), fill=col); text(d, (ax, ay), "star" if celeb else "alice", 13, BG, True, "mm")
        text(d, (ax, ay + 45), "50M followers" if celeb else "200 followers", 12, MUTED, anchor="mm")
        # post
        if stage >= 1:
            d.rounded_rectangle((150, 240, 250, 280), 8, fill=(255, 245, 200), outline=INK); text(d, (200, 260), "post #1", 13, INK, anchor="mm")
        # queue + workers
        d.rectangle((290, 230, 400, 290), outline=INK, width=2); text(d, (345, 250), "Kafka", 13, bold=True, anchor="mm"); text(d, (345, 272), "post_created", 11, MUTED, anchor="mm")
        d.rectangle((430, 215, 540, 305), outline=INK, width=2); text(d, (485, 240), "Fan-out", 13, bold=True, anchor="mm"); text(d, (485, 262), "workers", 13, bold=True, anchor="mm")
        text(d, (485, 288), "get followers", 11, MUTED, anchor="mm")
        if stage >= 2: d.line((250, 260, 290, 260), fill=INK, width=3)
        if stage >= 3: d.line((400, 260, 430, 260), fill=INK, width=3)
        # feed caches
        for i, f in enumerate(followers):
            y = 95 + i * 46; x = 620
            on = f in lit
            d.rounded_rectangle((x, y, x + 150, y + 34), 6, fill=(220, 240, 220) if on else (245, 245, 247), outline=PAL["B"] if on else GREY, width=2)
            text(d, (x + 8, y + 17), f"feed:{f}", 12, INK, anchor="lm")
            if on: text(d, (x + 142, y + 17), "[#1,…]", 11, PAL["B"], anchor="rm")
            if stage >= 4 and on: d.line((540, 260, x, y + 17), fill=PAL["B"], width=2)
        text(d, (695, 470), "Redis feed lists", 12, MUTED, anchor="mm")
        return im
    fr = []
    fr.append(frame("Fan-out on write (push)", "Normal user posts → workers push the post id into every follower's cached feed", 0)); hold(fr, 10)
    fr.append(frame("Fan-out on write (push)", "1. Alice posts; it's written to the posts DB", 1)); hold(fr, 8)
    fr.append(frame("Fan-out on write (push)", "2. Outbox/CDC publishes post_created to Kafka", 2)); hold(fr, 8)
    fr.append(frame("Fan-out on write (push)", "3. A worker consumes it and fetches Alice's 200 followers", 3)); hold(fr, 8)
    for i in range(1, 9):
        fr.append(frame("Fan-out on write (push)", f"4. ZADD into each follower's feed list ({i}/8 shown; 200 total ≈ 20 ms)", 4, lit=followers[:i])); hold(fr, 3)
    fr.append(frame("Fan-out on write (push)", "Read = one LRANGE on my own list → fast feeds. Cost: O(followers) per post.", 4, lit=followers)); hold(fr, 18)
    fr.append(frame("The celebrity problem", "A star with 50M followers posts → 50M cache writes per post. Minutes of lag; 5k posts/s → impossible.", 3, celeb=True)); hold(fr, 20)
    fr.append(frame("Hybrid: don't push celebrity posts", "Celebrity posts are NOT fanned out. Readers merge them in at read time from a small hot cache.", 1, celeb=True)); hold(fr, 20)
    fr.append(frame("Hybrid: don't push celebrity posts", "Read = my precomputed list  ∪  recent posts of the few celebrities I follow  → sort → top N", 1, celeb=True)); hold(fr, 22)
    save(fr, "fanout.gif", 110)

# ---------------------------------------------------------------- 4. seat booking race
def seat_booking():
    W, H = 800, 460
    def frame(sub, seat_state, a_msg, b_msg, step, hl=None):
        im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
        text(d, (W // 2, 22), "No double booking: conditional update", 20, bold=True, anchor="mm")
        text(d, (W // 2, 48), sub, 14, MUTED, anchor="mm")
        for i, (name, x) in enumerate((("Alice", 120), ("Bob", 680))):
            col = PAL["A"] if i == 0 else PAL["D"]
            d.ellipse((x - 28, 110, x + 28, 166), fill=col); text(d, (x, 138), name, 14, BG, True, "mm")
            msg = a_msg if i == 0 else b_msg
            if msg:
                d.rounded_rectangle((x - 105, 185, x + 105, 245), 8, fill=(245, 245, 247), outline=col, width=2)
                for j, line in enumerate(msg.split("\n")): text(d, (x, 200 + j * 18), line, 12, INK, anchor="mm")
        # DB / seat
        d.rectangle((300, 100, 500, 260), outline=INK, width=3); text(d, (400, 118), "Postgres", 14, bold=True, anchor="mm")
        colmap = {"AVAILABLE": PAL["B"], "HELD": (230, 140, 20), "BOOKED": PAL["D"]}
        d.rounded_rectangle((330, 150, 470, 230), 10, fill=colmap[seat_state[0]])
        text(d, (400, 175), "Seat 12A", 15, BG, True, "mm"); text(d, (400, 200), seat_state[0], 13, BG, True, "mm")
        text(d, (400, 245), f"version = {seat_state[1]}   holder = {seat_state[2]}", 11, INK, anchor="mm")
        if hl: d.line(hl, fill=INK, width=3)
        d.rounded_rectangle((60, 290, 740, 420), 10, fill=(250, 250, 252), outline=GREY)
        text(d, (80, 300), "UPDATE seat_status SET status='HELD', holder=$me, version=version+1", 13, INK)
        text(d, (80, 322), "WHERE seat_id='12A' AND status='AVAILABLE';        -- the whole check-and-set is ONE atomic statement", 13, INK)
        text(d, (80, 352), step, 13, (200, 60, 60) if "0 rows" in step else PAL["B"], bold=True)
        text(d, (80, 380), "Row lock inside the DB serializes the two updates. Winner sees 1 row affected; loser sees 0 → 409.", 12, MUTED)
        text(d, (80, 398), "Works the same for flash-sale stock: UPDATE stock SET qty=qty-1 WHERE id=? AND qty>0", 12, MUTED)
        return im
    fr = []
    fr.append(frame("Two users click 'Reserve 12A' within the same millisecond", ("AVAILABLE", 7, "-"), "", "", "")); hold(fr, 12)
    fr.append(frame("Both requests reach different API servers simultaneously", ("AVAILABLE", 7, "-"), "POST /reservations\nseat 12A", "POST /reservations\nseat 12A", "")); hold(fr, 12)
    fr.append(frame("Both API servers issue the conditional UPDATE", ("AVAILABLE", 7, "-"), "UPDATE … WHERE\nstatus='AVAILABLE'", "UPDATE … WHERE\nstatus='AVAILABLE'", "Both statements arrive; Postgres takes the row lock for whichever is first", hl=(225, 215, 300, 190))); hold(fr, 12)
    fr.append(frame("Alice's statement runs first", ("HELD", 8, "alice"), "1 row affected ✓\n→ 201 reservation", "waiting on row lock…", "Alice: 1 row affected → HELD for 10 minutes", hl=(225, 215, 300, 190))); hold(fr, 14)
    fr.append(frame("Bob's statement runs next — the WHERE no longer matches", ("HELD", 8, "alice"), "1 row affected ✓\n→ 201 reservation", "0 rows affected ✗\n→ 409 'seat taken'", "Bob: 0 rows affected → 409. No lock service, no double booking.", hl=(575, 215, 500, 190))); hold(fr, 18)
    fr.append(frame("Alice pays within the hold window", ("BOOKED", 9, "alice"), "confirm + pay\n(idempotency key)", "picks another seat", "Confirm: UPDATE … SET status='BOOKED' WHERE holder=alice AND status='HELD' AND hold_expires_at > now()")); hold(fr, 18)
    fr.append(frame("If Alice never pays: the hold expires lazily", ("AVAILABLE", 10, "-"), "", "", "Expiry: WHERE status='HELD' AND hold_expires_at < now() counts as available again — no timer needed")); hold(fr, 18)
    save(fr, "seat-booking.gif", 110)

if __name__ == "__main__":
    consistent_hashing(); token_bucket(); fanout(); seat_booking()
