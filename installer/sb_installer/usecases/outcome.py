"""What one command did: the actions it performed, what it preserved and the warnings it raised."""

from dataclasses import dataclass, field


@dataclass
class Outcome:
    actions: list = field(default_factory=list)
    preserved: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
