"""Fixed limit sentences (contract 1) and size limits. The sentences are copied into every JSON output."""

LIM_NO_PROOF = (
    "A scan that reports no finding is not proof that no problem exists; "
    "it shows only that nothing was found where this scan looked."
)
LIM_NOT_LEGAL = (
    "This output is evidence for a human reviewer; it is not a legal opinion and not a statement of who owns the code."
)
LIM_INDICATOR = "Every hit is a textual or structural indicator and needs a human classification."
LIM_SIMILARITY = (
    "Only the reference trees named on the command line were compared; "
    "text produced from model memory with an unknown source cannot be detected by this tool."
)
LIM_SAMPLE = "Sample lines are chosen by a hash, not by importance."

BASE_LIMITS = (LIM_NO_PROOF, LIM_NOT_LEGAL, LIM_INDICATOR)

# Content scans read at most this many bytes of a file (contract 3.3); similarity uses the smaller limit (contract 7).
MAX_CONTENT_BYTES = 2 * 1024 * 1024
MAX_SIMILARITY_BYTES = 1024 * 1024

_EXTRA = {"similarity": (LIM_SIMILARITY,), "sample": (LIM_SAMPLE,)}


def limits_for(command):
    """The `limits` list of a command: the three fixed sentences, then the command's own sentence if it has one."""
    return list(BASE_LIMITS) + list(_EXTRA.get(command, ()))
