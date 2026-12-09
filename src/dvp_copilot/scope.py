"""What DVP Copilot can answer. Every clause is a linear static check (stress against yield, stiffness), so a
request for another kind of analysis is refused in code before the LLM sees it: BM25 always returns *some*
clause, and a static PASS must never be offered as a fatigue, modal or buckling answer."""

from __future__ import annotations

import re

# analysis type -> words that ask for it (word-bounded, so "motorcycle" is not "cycle")
UNSUPPORTED = {
    "fatigue life": r"fatigue|endurance|s-n|life|lifetime|cycles?|durability life",
    "modal or vibration analysis": r"modal|natural frequenc\w*|frequenc\w*|resonance|vibration|nvh|mode shapes?",
    "buckling": r"buckl\w*",
    "thermal analysis": r"thermal|temperature",
    "crash or impact dynamics": r"crash|explicit dynamics",
}
_PATTERNS = {kind: re.compile(rf"\b(?:{words})\b", re.IGNORECASE) for kind, words in UNSUPPORTED.items()}

SUPPORTED = (
    "linear static checks of the frame against the six DVP clauses: bump, braking, cornering, pillion and "
    "luggage overload, steering head stiffness and engine mount (stress against yield and displacement limits)"
)


def unsupported(text: str) -> str | None:
    """The unsupported analysis type the text asks for, or None."""
    for kind, pattern in _PATTERNS.items():
        if pattern.search(text):
            return kind
    return None


def refusal(kind: str) -> str:
    return (
        f"DVP Copilot does not do {kind}. It runs {SUPPORTED}. No clause covers {kind}, so I have not run a "
        f"solve or given a verdict: a static PASS says nothing about {kind}. Ask for one of the static checks, "
        "or use a dedicated tool for this."
    )
