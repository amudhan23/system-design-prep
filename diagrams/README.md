# Rendered diagrams

Every Mermaid diagram in the repo, pre-rendered. Use these for Anki cards, Notion, printing, or anywhere Mermaid doesn't render.

- `<section>/<page>-<n>.svg` — transparent background, scales cleanly.
- `<section>/<page>-<n>.png` — 2× resolution, white background.
- `gifs/` — animated walkthroughs of the hardest-to-visualize mechanics:

| GIF | Shows |
|---|---|
| [`gifs/consistent-hashing.gif`](gifs/consistent-hashing.gif) | Keys walking the ring; what moves when a node is added/removed vs `hash % N` |
| [`gifs/token-bucket.gif`](gifs/token-bucket.gif) | Bucket refilling, bursts admitted, 429s when empty |
| [`gifs/fanout.gif`](gifs/fanout.gif) | Fan-out on write through Kafka into feed caches; why celebrities break it; the hybrid fix |
| [`gifs/seat-booking.gif`](gifs/seat-booking.gif) | Two users racing for one seat; the conditional UPDATE deciding a single winner |

Regenerate after editing markdown:

```bash
npm i -g @mermaid-js/mermaid-cli     # once
python3 scripts/render_diagrams.py   # SVG + PNG for every ```mermaid block
python3 scripts/make_gifs.py         # the GIFs (needs Pillow)
```
