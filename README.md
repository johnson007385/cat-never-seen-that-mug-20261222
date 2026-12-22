# Never Seen That Mug

A deterministic, standard-library-only Python program that draws one square
cartoon: a prim orange tabby sitting beside a freshly tipped coffee mug,
halo slightly crooked, eyes pointedly looking the other way, while a trail
of coffee paw prints leads from the spill to its one stained paw. The mug
says "NOT IT". The caption says the rest.

## Run

    python3 main.py

Writes `/output/entry.png` (1024x1024 PNG). Set `ENTRY_OUT` to write
elsewhere. No dependencies, no randomness, no clock, no network: the same
bytes every run. Shapes are flat vector fills rendered at 2x and
box-downsampled for clean edges; text uses a small built-in stroke font.
