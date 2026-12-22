"""Engineer inputs: what a clause needs, and parsing the engineer's answer into a checked number.

Parsing is code, not the LLM: "5", "5 kg", "5kg" and "the rated luggage mass is 5 kg" all give 5.0 kg; an answer
with no number, two different numbers, an unknown unit or a value outside the clause's range is rejected with a
message that says what is expected.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .schemas import InertiaLoad

_UNITS = {"kg": 1.0, "kgs": 1.0, "kilogram": 1.0, "kilograms": 1.0, "kilo": 1.0, "kilos": 1.0,
          "g": 1e-3, "gram": 1e-3, "grams": 1e-3, "t": 1000.0, "tonne": 1000.0, "tonnes": 1000.0, "lb": 0.45359237,
          "lbs": 0.45359237, "pound": 0.45359237, "pounds": 0.45359237}  # fmt: skip
_OTHER_UNITS = {"mm", "cm", "m", "n", "kn", "mpa", "gpa", "s", "deg"}
_NUMBER = re.compile(r"(-?\d+(?:\.\d+)?)[\s-]*([a-zA-Z]+)?")


class InputError(ValueError):
    pass


@dataclass(frozen=True)
class RequiredInput:
    name: str
    unit: str
    meaning: str
    low: float | None
    high: float | None

    @classmethod
    def from_load(cls, load: InertiaLoad) -> RequiredInput:
        low, high = load.param_range or (None, None)
        return cls(load.param or f"mass at {load.set}", load.mass_unit, load.note, low, high)

    def expected(self) -> str:
        rng = f" between {self.low:g} and {self.high:g} {self.unit}" if self.low is not None else ""
        return (f"{self.name} ({self.meaning}): a number in {self.unit}{rng}. "
                f"Type for example '10' or '10 {self.unit}'.")  # fmt: skip

    def as_dict(self) -> dict:
        return {"name": self.name, "unit": self.unit, "meaning": self.meaning, "valid_range": [self.low, self.high],
                "how_to_supply": f"apply_load_case(inputs={{'{self.name}': <value in {self.unit}>}}); use the value "
                "if the request already states it, otherwise ask the engineer, naming the unit and valid range"}  # fmt: skip

    def parse(self, answer: float | str) -> float:
        """The value in ``self.unit``, or InputError explaining what is wrong and what is expected."""
        if isinstance(answer, bool):
            raise InputError(f"'{answer}' is not a number. Expected {self.expected()}")
        if isinstance(answer, int | float):
            value = float(answer)
        else:
            # a word after the number is its unit only if it is a unit; "5 for now" is 5 in the expected unit
            found = {(float(n), u.lower() if u.lower() in _UNITS.keys() | _OTHER_UNITS else "")
                     for n, u in _NUMBER.findall(answer)}  # fmt: skip
            if not found:
                raise InputError(f"I could not find a number in '{answer}'. Expected {self.expected()}")
            if len(found) > 1:
                raise InputError(
                    f"'{answer}' has more than one value. Give one value. Expected {self.expected()}"
                )
            ((value, unit),) = found
            if unit and unit not in _UNITS:
                raise InputError(f"'{unit}' is not a mass unit. Expected {self.expected()}")
            value = value * _UNITS[unit or self.unit] / _UNITS[self.unit]
        if value <= 0:
            raise InputError(f"{value:g} {self.unit} is not a positive mass. Expected {self.expected()}")
        if self.low is not None and not (self.low <= value <= self.high):
            raise InputError(
                f"{value:g} {self.unit} is outside the plausible range. Expected {self.expected()}"
            )
        return value
