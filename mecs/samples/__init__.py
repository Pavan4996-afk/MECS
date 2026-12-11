"""Built-in sample cases, loaded on first launch through the normal pipeline.

Each folder holds plain evidence files. Seeding imports them, extracts entities
and discovers relationships exactly as a user would; nothing is pre-computed,
so the verdict each case reaches is the real engine's verdict.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import NamedTuple

from mecs.application.services import Services
from mecs.domain.entities import Investigation

HERE = Path(__file__).resolve().parent
MARKER = "samples.seeded"            # one line per sample case already loaded
_LEGACY_V2_MARKER = "samples_v2.seeded"  # older installs: the first ten were loaded


class SampleCase(NamedTuple):
    name: str
    folder: str
    description: str
    suspect: str
    low: int   # expected confidence range (%) for the suspect, as displayed
    high: int


CASES: list[SampleCase] = [SampleCase(*c) for c in [
    ("Harbor Mutual claims fraud", "cinder",
     "An insurance claims adjuster approves storm-damage payouts on undamaged houses and "
     "routes the money to a repair company she secretly controls.", "Elena Vasquez", 100, 100),
    ("Kestrel Port tender kickbacks", "tidewater",
     "A port procurement manager rigs a dredging tender for a construction firm in return "
     "for kickbacks paid into his own shell company.", "Victor Hale", 100, 100),
    ("Riverside Trust missing donations", "ledgerline",
     "A children's charity is 180,000 pounds short; its finance director has been paying "
     "donations to an events company she owns.", "Clara Whitmore", 100, 100),
    ("Sunrise Car Wash cash deposits", "northgate",
     "A car wash owner splits drug money into small cash deposits and wires it to a shell "
     "company in Cyprus.", "Rafael Ortiz", 100, 100),
    ("Meridian Clinic billing fraud", "silverline",
     "A clinic's billing manager claims for treatments that never happened and moves the "
     "payouts offshore.", "Gregory Lambert", 100, 100),
    ("Stonebridge Council ghost payroll", "stonebridge",
     "A council payroll supervisor adds eleven ghost employees and collects their "
     "salaries for three years.", "Natalie Brooks", 100, 100),
    ("Bluefin Gallery art forgeries", "bluefin",
     "A London art dealer sells forged paintings with invented histories to private "
     "collectors.", "Julian Mercer", 100, 100),
    ("Ironvale Capital investment scheme", "ironvale",
     "An investment firm promising 4 percent a month turns out to be a Ponzi scheme run "
     "by its founder.", "Simon Archer", 100, 100),
    ("Redwood Logistics warehouse thefts", "redwood",
     "Hundreds of laptops and phones vanish from a warehouse on the nights one shift "
     "manager is in charge.", "Thomas Keller", 100, 100),
    ("Lakeside Housing grant scam", "lakeside",
     "A grants officer approves home-repair grants for repairs that never happen and "
     "pays them to her own company.", "Rebecca Lane", 100, 100),
    # Circumstantial cases: the evidence points to one person, with less of it.
    ("Copperfield Pharmacy missing painkillers", "copperfield",
     "Strong painkillers disappear from a pharmacy's stock; most were signed out by one "
     "pharmacist.", "Marcus Doyle", 90, 95),
    ("Greystone Academy equipment overspend", "greystone",
     "A school pays for laptops that never arrive, all ordered from a supplier owned by "
     "the bursar's friend.", "Sandra Pike", 90, 95),
    ("Silverbrook Hotel missing takings", "silverbrook",
     "A full hotel's takings fall; the missing bookings all fall on one night manager's "
     "shifts.", "Leo Martins", 90, 95),
    ("Elmstead Builders yard fire claim", "elmstead",
     "A builder's yard burns down days after its most valuable machines were moved out, "
     "and the owner claims for all of them.", "Graham Fowler", 90, 95),
    ("Brookline Bank elderly accounts", "brookline",
     "Money drains from elderly customers' savings after a bank officer changes their "
     "contact details.", "Karen Ellison", 90, 95),
]]


def _fingerprint(name: str) -> str:
    """The marker file sits outside the encrypted store, so it records a one-way
    fingerprint of each case name rather than the name itself."""
    return hashlib.sha256(name.encode("utf-8")).hexdigest()[:24]


def _seeded(data_dir: Path) -> set[str]:
    """Fingerprints of the sample cases already loaded. Plain names written by
    older versions are read too (and fingerprinted)."""
    found: set[str] = set()
    marker = data_dir / MARKER
    if marker.exists():
        for line in marker.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                is_print = len(line) == 24 and all(c in "0123456789abcdef" for c in line)
                found.add(line if is_print else _fingerprint(line))
    if (data_dir / _LEGACY_V2_MARKER).exists():
        found.update(_fingerprint(case.name) for case in CASES[:10])
    return found


def write_marker(data_dir: Path, fingerprints: set[str]) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / MARKER).write_text("\n".join(sorted(fingerprints)) + "\n", encoding="utf-8")


def fingerprint_marker(data_dir: Path) -> None:
    """Rewrite an older marker (plain case names) as fingerprints only."""
    if (data_dir / MARKER).exists():
        write_marker(data_dir, _seeded(data_dir))


def pending(data_dir: Path) -> list[SampleCase]:
    """Sample cases this install has never loaded."""
    seeded = _seeded(data_dir)
    return [case for case in CASES if _fingerprint(case.name) not in seeded]


def seed_samples(services: Services, data_dir: Path) -> list[Investigation]:
    """Load each sample case once. New samples added in a later version are
    loaded on the next launch; a sample the user deleted stays deleted."""
    todo = pending(data_dir)
    if not todo:
        return []
    existing = {inv.name for inv in services.list_investigations()}
    created: list[Investigation] = []
    for case in todo:
        if case.name in existing:
            continue
        inv = services.create_investigation(case.name, case.description)
        assert inv.id is not None
        for path in sorted((HERE / case.folder).iterdir()):
            if path.suffix not in (".txt", ".csv", ".json"):
                continue
            evidence = services.import_evidence(inv.id, path)
            assert evidence.id is not None
            services.extract_entities(evidence.id)
        services.discover_relationships(inv.id)
        created.append(inv)
    write_marker(data_dir, _seeded(data_dir) | {_fingerprint(case.name) for case in todo})
    return created
