# Image2Icon

Give it a painting and a logo. It looks for the quietest place the title can live, argues with itself about
whether that place is good enough, and hands back an icon set with its reasons written down.

> **Work in progress.** The desktop algorithms need more evaluation; the Android icon library is under development.

## Why this exists

Honest answer: far more evenings and far more compute have gone into this concept than anyone needs to put into making
icons. I have desiiged it as a skill, a mini-project but now im commiting a real program. 

The itch is simple to state and stubborn to scratch: 

Can plain geometry and measurement make the choices a designer makes by eye? 
Where does the subject sit? 
What may a title cover? 
When is it better to drop the title and let the art speak? 

Every one of those became a calculator, and the calculators now disagree in interesting ways.

There is no AI inside the core. No model draws, guesses or hallucinates a pixel. An AI agent can drive it from
outside, which turns out to be a pleasant way to use it; It smoothens the unsmoothe state this icon workflow currently exists in.

## What it does today

- **Full-bleed art to icons:** splits framed panels, crops square on the subject, and writes sizes from 1024 to
  16 px, each with its own gamma-correct resize and halo-free sharpening, plus `.ico` and `.svg` output.
  
- **Titles:** keys a logo off a chroma screen, places it centred (within 1%) where it hides the least subject
  and detail, and judges the result, and adjusts accordingly on true placement and fixture.

- If the whole title fails, it tries the title's own lines, without compromising or mangling the name itself.
  
- **Flat graphics to SVG:** sub-pixel contours (the coolest detail developed so far, yet noone will notice), then lines, arcs, symmetry and a small gradient budget, scored
  against the source with an rsvg-based harness.

- Essentially it moves forward as gracefully as possible with math.
  
- **A paper trail:** every decision and its reason goes to `record.json`, and a contact sheet marks compromises in red and recommendations in green.

- Thresholds and pass/fail gating allows objective suggestion and self critique.

- In the SVG icons the painted art is embedded as a raster for feasible scaling and the title is true vector for sharp readability (If a title composition was done)

### Android

The Android app maintains a searchable, tagged icon library. It imports PNG, ICO, SVG and icons from compatible
installed packs, and exports PNG, ICO, SVG and WebP. Appearance can follow the system or use light, dark or AMOLED
black, with Material You colors as a separate setting.

Imported icons can be applied to individual Nova Launcher shortcuts through its gallery picker. Import and shortcut
selection have been exercised with Whicons and Nova on an Android 15 emulator; automatic whole-pack application is
not yet supported. See [the Android README](wip/android/README.md) for the workflow, build instructions and limits.

## Try it

Python 3.10 or newer, from the repository root:

```
pip install -e "desktop[test]"
image2icon analyse IMAGE...                      # how would each image be treated?
image2icon convert LOGO.png                      # flat graphics to SVG
image2icon icon ART... --title LOGO.png          # art to icon sets, with a title
image2icon icon ART... --title LOGO.png --title-pos bottom
```

The checks are opinions, not law. If the title lands somewhere you dislike, say where with `--title-pos top` or
`--title-pos bottom`. Your choice is followed and recommended, and the concerns are still reported.
`--title-lines` does the same for which lines of the title to use when the whole one does not fit.

`rsvg-convert` is needed for SVG scoring.

### As an MCP server

```
pip install -e "desktop[mcp]"
image2icon-mcp
```

Tools: `analyse`, `make_icons`, `convert_to_svg`, `score_svg`, `view`. An agent can look at the contact sheet,
read why something was flagged, and rerun with a title position of its own. `.mcp.json` registers the server for
clients that read that file (it assumes a Unix shell).

## Known rough edges

- Paintings with very calm edges (a dark night scene, a sky) can be mistaken for a subject on a backdrop, and
  `icon` skips them. There is no override yet.
- "Busy" is measured against the image's own average, so in a mostly smooth picture a modest bit of detail can
  look busier than it is.
- On ornate, centred art the automatic compromise may cover the wrong part. Say where the title goes.
- It cannot read. Matching style stands in for "these words belong together".
- SVG export is slow, mostly vectorising the title (`--no-vector` skips it).

## Where it is heading

The goal: drop in art and a title, get back a set you would ship, with no hand tuning, for as many kinds of
input as possible rather than one lucky sample.

- [ ] Rethink the placement maths: absolute legibility (does this backdrop fight these letters?) alongside
      relative attention.
- [ ] Understand centre structure: the thing in the middle, and everything that grows out of it.
- [ ] Decide "painting or subject on a backdrop" by actually separating them, not by guessing from the edges.
- [ ] A scored head to head against the first pipeline across many inputs.
- [ ] Develop whole-pack launcher integration for the Android icon library.
- [ ] Establish a repeatable signed Android release and expand device and launcher testing.

## Layout

| Path | What is there |
| --- | --- |
| `desktop/` | The geometric pipeline, CLI, MCP server and tests |
| `wip/android/` | The Android icon library and launcher shortcut picker |
| `legacy/desktop-v1` branch | The first pipeline (tracing and fitted gradients) |

## Credits and licence

Made by ChilliZ. MIT licence, see `LICENSE`. The KDE Breeze icons under `desktop/samples/reference/breeze/`
are LGPL-3.0 and belong to their authors.
