"""Every solve writes a HyperView pair: Nastran .bdf model + Altair ASCII .hwascii results."""

import os
import re
import subprocess
from pathlib import Path

import pytest

from dvp_copilot.dvp import spec_from_clause
from dvp_copilot.frame import load_model
from dvp_copilot.run_clause import run_spec

HW = Path(os.environ.get("ALTAIR_HWDESKTOP", r"C:\Program Files\Altair\2026\hwdesktop"))
HW_BINS = [HW / "hw/bin/win64", HW / "io/model_readers/hw/bin/win64", HW / "io/result_readers/bin/win64"]


@pytest.fixture
def run(ccx, tmp_path):
    _, run, _ = run_spec(spec_from_clause("DVP-FR-01"), tmp_path)
    return run


def test_hwascii_layout(run):
    text = Path(run.hwascii).read_text()
    lines = text.splitlines()
    assert lines[0] == "ALTAIR ASCII FILE"
    types = re.findall(r"^\$RESULT_TYPE = (.+)$", text, re.MULTILINE)
    assert types == ["Displacement(v)", "Rotation(v)", "von Mises Stress(s)", "Axial Force(s)",
                     "Bending Moment(s)", "Torque(s)"]  # fmt: skip
    model = load_model()
    blocks = re.split(r"^\$SUBCASE", text, flags=re.MULTILINE)[1:]
    for block, kind in zip(blocks, types, strict=True):
        rows = [ln.split() for ln in block.splitlines() if ln and not ln.startswith(("$", " "))]
        assert len(rows) == (len(model.nodes) if kind.endswith("(v)") else len(model.elements)), kind
        assert all(len(r) == (4 if kind.endswith("(v)") else 2) for r in rows)
        assert ("$ID_POOL = Beam" in block) == kind.endswith("(s)")
    vm = {int(r.split()[0]): float(r.split()[1]) for r in blocks[2].splitlines()[5:] if r}
    assert max(vm.values()) == pytest.approx(run.max_von_mises, rel=1e-6)


def test_bdf_matches_deck_ids(run):
    bdf = Path(run.bdf).read_text()
    model = load_model()
    assert len(re.findall(r"^GRID,", bdf, re.MULTILINE)) == len(model.nodes)
    assert len(re.findall(r"^CBAR,", bdf, re.MULTILINE)) == len(model.elements)
    assert bdf.rstrip().endswith("ENDDATA")


@pytest.mark.skipif(not (HW_BINS[2] / "hvtrans.exe").exists(), reason="HyperWorks not installed")
def test_altair_translator_reads_the_pair(run, tmp_path):
    """Altair's own hvtrans reads both files; element results must land in the model's Beam pool."""
    # hvtrans loads its model-reader DLLs from PATH
    env = {**os.environ, "PATH": os.pathsep.join(map(str, HW_BINS)) + os.pathsep + os.environ["PATH"]}
    h3d = tmp_path / "check.h3d"
    hvtrans, to_xml = HW_BINS[2] / "hvtrans.exe", HW_BINS[2] / "h3dToXml_public.exe"
    subprocess.run([hvtrans, "-a", run.hwascii, run.bdf, f"-o{h3d}"], env=env, check=True, timeout=120)
    # h3dToXml exits 1 even on success, so only its output is checked
    xml = subprocess.run([to_xml, h3d], env=env, capture_output=True, text=True, check=False).stdout
    beam_pool = re.search(r'StringInfo ID=(\d+) Data="Beam"', xml).group(1)
    assert f"ElementBlock NumEntities={len(load_model().elements)} PoolID={beam_pool} " in xml
    elem_sets = re.findall(r'DataSetBlock NumEntities="(\d+)".*?PoolID="(\d+)" Type="ELEMENT"', xml)
    assert len(elem_sets) == 4 and all(p == beam_pool for _, p in elem_sets)
    assert len(re.findall(r'DataSetBlock NumEntities="182".*?Type="NODE" Format="VECTOR"', xml)) == 2


def test_cantilever_hand_check_writes_the_pair(ccx, tmp_path):
    from dvp_copilot import cantilever

    run = cantilever.solve(cantilever.model(), cantilever.spec(), tmp_path, title="hand check", run_id="c")
    exp = cantilever.expected()
    assert run.max_displacement == pytest.approx(exp["tip_deflection"], rel=0.01)
    # The root integration point sits a quarter-element in, so allow the moment drop over it.
    assert run.max_von_mises == pytest.approx(exp["root_von_mises"], rel=0.05)
    assert Path(run.bdf).exists() and Path(run.hwascii).read_text().startswith("ALTAIR ASCII FILE")


def test_bdf_carries_the_load_case(ccx, tmp_path):
    """The .bdf is a complete SOL 101 deck: SPC1 on every constrained node, FORCE summing to the applied load."""
    import numpy as np

    from dvp_copilot.deck_builder import nodal_forces

    spec = spec_from_clause("DVP-FR-01")
    _, run, _ = run_spec(spec, tmp_path)
    bdf = Path(run.bdf).read_text()
    model = load_model()
    assert re.search(r"^SUBCASE 1$(.|\n)*^\s+SPC = 1$(.|\n)*^\s+LOAD = 1$", bdf, re.MULTILINE)
    spc = re.findall(r"^SPC1,1,(\d+),(\d+)$", bdf, re.MULTILINE)
    assert sorted(int(n) for _, n in spc) == sorted(n for c in spec.constraints for n in model.sets[c.set])
    total = np.zeros(3)
    for mag, *direction in re.findall(
        r"^FORCE,1,\d+,0,([^,\n]+),([^,\n]+),([^,\n]+),([^,\n]+)$", bdf, re.MULTILINE
    ):
        total += float(mag) * np.array([float(v) for v in direction])
    assert np.allclose(total, sum(nodal_forces(model, spec).values()), rtol=1e-5)
