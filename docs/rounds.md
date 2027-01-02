# Make a round

A round is every video and still of a shot, rendered for one review. The file in
[rounds/](../rounds/) lists its parts, and [round.py](../tools/round.py) makes
it:

```sh
export BLENDER=/path/to/blender
python tools/shot/assets.py
python tools/round.py plan rounds/crosswind.toml
python tools/round.py bake rounds/crosswind.toml
python tools/round.py render rounds/crosswind.toml pass-video
python tools/round.py check rounds/crosswind.toml
python tools/round.py cut rounds/crosswind.toml
```

`plan` shows what is done, what is missing and how long a frame takes. `bake`
runs only the simulations whose code changed. `render` makes only the missing
frames of one part, so you can stop it and run it again. It works in two stages:
[take.py](../tools/take.py) renders the light layers of a frame, and
[finish.py](../tools/finish.py) grades them into a picture. `check` fails on a frame
that is missing, flat, repeated or the wrong size, and on a part that mixes
processor and graphics card. `cut` runs the check, then puts the videos and
stills in `dist/rounds/` with `origin.json`, which names the commit and a
checksum for each file. It refuses code that is not committed.

## Names follow the inputs

Layers land in `dist/frames/PART-TAKE/`, and the pictures graded from them in
`dist/frames/PART-TAKE/GRADE/`. [recipe.py](../tools/recipe.py) makes both names.
TAKE comes from everything that shapes the layers:

- every module `take.py` imports, directly or through another
- the scans, pinned in [assets.lock.json](../tools/shot/assets.lock.json)
- the contents of each simulation
- the exact Blender build
- the lens, size and samples of the part

GRADE comes from the modules `finish.py` imports and the Blender build. So a new
grade in [look.py](../tools/shot/look.py) or [comp.py](../tools/shot/comp.py)
takes seconds a frame and renders nothing again.

A change to an input gives a new folder, and the old frames stay valid under
their old name. Code the shot never loads changes nothing. Changing the stills'
samples leaves the videos alone.

A simulation keeps its record in `dist/effects/NAME.json`. When its code changes,
the old one moves to `dist/effects-kept/` and comes back if the code does.

Each frame has a record beside it, `052.json`. The one beside the layers holds
the machine, the device and the time it took. The one beside the picture holds
its size, its brightness and a digest of its pixels. A record is written last, so
a frame that has one is finished.

## Share a round between machines

Run `plan` on one machine and give each of the others a few frames:

```sh
python tools/round.py render rounds/crosswind.toml pass-video \
  --frames 0 2 4 6 --expect 4f0c21d9a7be
```

`render` checks every scan and simulation first. With `--expect`, it stops when
its own inputs would give another name.

`--seats 5` runs five Blenders at once on one machine. Building the scene uses
one processor core and takes most of a small frame's time, so several share a
large graphics card well. Each needs about 7 GB of memory.

## What repeats and what does not

The same name means the same inputs, not the same bytes. Two runs of one frame
on one graphics card differed by 0.02 of 255 brightness steps on average. A
processor and a card differed by 0.24. Neither shows. Grading the same layers
twice on one card gave the same pixels. The digests in the records find a copied
frame, so do not compare them across renders.

## Change the scans

Add a scan to [assets.py](../tools/shot/assets.py), download it, and add its
SHA-256 to the lock file. A scan that changes at its source then fails the check
before it reaches a frame.
