from dataclasses import dataclass


@dataclass(frozen=True)
class Presentation:
    stdout: str = ""
    stderr: str = ""
