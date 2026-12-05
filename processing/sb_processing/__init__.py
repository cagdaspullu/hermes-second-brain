"""sb_processing: the optional processing module of the Second Brain (P3.1: fingerprint and pending state).

It keeps a durable, rebuildable record of which notes still need processing, derived from the read-only source
scan of `hermes_second_brain`. Standard library only. Layers: `domain/` (pure), `usecases/` (ports and use cases),
`adapters/` (the only I/O), `composition.py` (the only module that wires adapters).

Not shipped: it is not part of the wheel or of the installer, and it has no CLI and no entry point.
"""
