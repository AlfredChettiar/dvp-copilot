"""One place for unit conversion into the model system (N, mm, tonne, s; MPa) and plausibility ranges."""

from __future__ import annotations

import numpy as np

from .schemas import ForceLoad, InertiaLoad

G = 9.81  # m/s^2; kg * m/s^2 = N, so mass in kg times g gives N directly

_FORCE = {"N": 1.0, "kN": 1000.0, "lbf": 4.448222}
_MASS_KG = {"kg": 1.0, "t": 1000.0, "lb": 0.45359237}
_AXIS = {"x": 0, "y": 1, "z": 2}

# Plausible ranges in model units; outside means a likely unit slip (e.g. E in GPa, density in kg/mm^3).
RANGES = {
    "E": (5.0e4, 4.0e5, "MPa"),
    "nu": (0.2, 0.45, ""),
    "density": (1.0e-9, 2.0e-8, "t/mm^3"),
    "yield_strength": (100.0, 2500.0, "MPa"),
    "accel_g": (0.0, 20.0, "g"),
    "force": (0.0, 1.0e5, "N"),
    "mass": (0.0, 500.0, "kg"),
}


def direction_vector(axis: str) -> np.ndarray:
    v = np.zeros(3)
    v[_AXIS[axis[1]]] = 1.0 if axis[0] == "+" else -1.0
    return v


def mass_kg(load: InertiaLoad) -> float:
    if load.mass is None:
        raise ValueError(f"missing mass for {load.set}" + (f" (input '{load.param}')" if load.param else ""))
    return load.mass * _MASS_KG[load.mass_unit] * load.multiplier


def load_newtons(load: ForceLoad | InertiaLoad) -> float:
    """Total load magnitude in N."""
    if isinstance(load, ForceLoad):
        if load.magnitude is None:
            raise ValueError(f"missing force magnitude at {load.set}")
        return load.magnitude * _FORCE[load.unit]
    return mass_kg(load) * load.accel_g * G


def load_vector(load: ForceLoad | InertiaLoad) -> np.ndarray:
    return load_newtons(load) * direction_vector(load.direction)
