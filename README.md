# ASTRAL AGE: The Hooded Traveller

[![Astral Age Sprint](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![Rank](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/Bruskots/makefun-astral-age-20261207/rank.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![Reward](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/Bruskots/makefun-astral-age-20261207/reward.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)

Entry for the [Astral Age Sprint: One Minute of Star Magic](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c) bounty on make.fun.

## The video

A 45-second vertical (1080x1920) pilot for an 80s New Age space magic fantasy
series. A hooded traveller crosses a chrome-and-nebula world: a violet sky
with a glowing sigil ring, swirling magenta and teal nebulae, a sigil path
between floating chrome monoliths, a torus portal spilling light, a rune
mandala under a synth-wave sun, a floating chrome orb, a ringed planet over
chrome spires — and at dawn the traveller turns toward the camera, the sigil
ring closing above, remembered from the opening shot.

Everything is original and synthesized by the code in this repo: every frame
is drawn procedurally with PIL + numpy (gradients, stars, glow, polygons —
no stock footage, no borrowed art or music, no real people) and the dreamy
synth-pad soundtrack is synthesized in numpy and encoded to AAC.

## Regenerate

```bash
python3 generate.py
```

This renders the 8 hero frames, assembles `video.mp4` with ffmpeg (slow
Ken Burns drift + crossfades, 24 fps), synthesizes the audio, and builds
`keyframes.jpg` — the 8-still sheet the judge sees — with the exact
commands from the competition kit's RULES.txt.

`main.py` (standard library only) copies `keyframes.jpg` to
`/output/entry.png` and prints that path.
