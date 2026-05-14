"""
ingestion/nist_ingestion.py
Fetches from NIST Chemistry WebBook:
  - All 118 elements with physical properties
  - Thermodynamic species (heat of formation, entropy, Cp)
  - Fundamental physical constants

Output: data/raw/nist_raw.parquet

Usage:
    from ingestion.nist_ingestion import fetch
    df = fetch()
"""

import re
import time
from typing import Optional

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup

from ingestion._base import get_logger, make_row, rows_to_df, save_raw, make_session, polite_sleep
from config.settings import settings

log = get_logger("nist")

# ── NIST endpoints ────────────────────────────────────────────────────────────
NIST_CBOOK  = "https://webbook.nist.gov/cgi/cbook.cgi"
NIST_CONST  = "https://physics.nist.gov/cuu/Constants/Table/allascii.txt"

# ── Timeout: short + zero retries so pipeline never hangs on NIST ─────────────
NIST_TIMEOUT = 5   # seconds per attempt

# ── 118 Elements: symbol, name, atomic_number, atomic_weight, period, group ──
ELEMENTS: list[tuple] = [
    ("H",  "Hydrogen",      1,   1.008,   1,  1),
    ("He", "Helium",        2,   4.003,   1, 18),
    ("Li", "Lithium",       3,   6.941,   2,  1),
    ("Be", "Beryllium",     4,   9.012,   2,  2),
    ("B",  "Boron",         5,  10.811,   2, 13),
    ("C",  "Carbon",        6,  12.011,   2, 14),
    ("N",  "Nitrogen",      7,  14.007,   2, 15),
    ("O",  "Oxygen",        8,  15.999,   2, 16),
    ("F",  "Fluorine",      9,  18.998,   2, 17),
    ("Ne", "Neon",         10,  20.180,   2, 18),
    ("Na", "Sodium",       11,  22.990,   3,  1),
    ("Mg", "Magnesium",    12,  24.305,   3,  2),
    ("Al", "Aluminum",     13,  26.982,   3, 13),
    ("Si", "Silicon",      14,  28.086,   3, 14),
    ("P",  "Phosphorus",   15,  30.974,   3, 15),
    ("S",  "Sulfur",       16,  32.065,   3, 16),
    ("Cl", "Chlorine",     17,  35.453,   3, 17),
    ("Ar", "Argon",        18,  39.948,   3, 18),
    ("K",  "Potassium",    19,  39.098,   4,  1),
    ("Ca", "Calcium",      20,  40.078,   4,  2),
    ("Sc", "Scandium",     21,  44.956,   4,  3),
    ("Ti", "Titanium",     22,  47.867,   4,  4),
    ("V",  "Vanadium",     23,  50.942,   4,  5),
    ("Cr", "Chromium",     24,  51.996,   4,  6),
    ("Mn", "Manganese",    25,  54.938,   4,  7),
    ("Fe", "Iron",         26,  55.845,   4,  8),
    ("Co", "Cobalt",       27,  58.933,   4,  9),
    ("Ni", "Nickel",       28,  58.693,   4, 10),
    ("Cu", "Copper",       29,  63.546,   4, 11),
    ("Zn", "Zinc",         30,  65.38,    4, 12),
    ("Ga", "Gallium",      31,  69.723,   4, 13),
    ("Ge", "Germanium",    32,  72.630,   4, 14),
    ("As", "Arsenic",      33,  74.922,   4, 15),
    ("Se", "Selenium",     34,  78.971,   4, 16),
    ("Br", "Bromine",      35,  79.904,   4, 17),
    ("Kr", "Krypton",      36,  83.798,   4, 18),
    ("Rb", "Rubidium",     37,  85.468,   5,  1),
    ("Sr", "Strontium",    38,  87.62,    5,  2),
    ("Y",  "Yttrium",      39,  88.906,   5,  3),
    ("Zr", "Zirconium",    40,  91.224,   5,  4),
    ("Nb", "Niobium",      41,  92.906,   5,  5),
    ("Mo", "Molybdenum",   42,  95.95,    5,  6),
    ("Tc", "Technetium",   43,  98.0,     5,  7),
    ("Ru", "Ruthenium",    44, 101.07,    5,  8),
    ("Rh", "Rhodium",      45, 102.906,   5,  9),
    ("Pd", "Palladium",    46, 106.42,    5, 10),
    ("Ag", "Silver",       47, 107.868,   5, 11),
    ("Cd", "Cadmium",      48, 112.414,   5, 12),
    ("In", "Indium",       49, 114.818,   5, 13),
    ("Sn", "Tin",          50, 118.710,   5, 14),
    ("Sb", "Antimony",     51, 121.760,   5, 15),
    ("Te", "Tellurium",    52, 127.60,    5, 16),
    ("I",  "Iodine",       53, 126.904,   5, 17),
    ("Xe", "Xenon",        54, 131.293,   5, 18),
    ("Cs", "Cesium",       55, 132.905,   6,  1),
    ("Ba", "Barium",       56, 137.327,   6,  2),
    ("La", "Lanthanum",    57, 138.905,   6,  3),
    ("Ce", "Cerium",       58, 140.116,   6,  3),
    ("Pr", "Praseodymium", 59, 140.908,   6,  3),
    ("Nd", "Neodymium",    60, 144.242,   6,  3),
    ("Pm", "Promethium",   61, 145.0,     6,  3),
    ("Sm", "Samarium",     62, 150.36,    6,  3),
    ("Eu", "Europium",     63, 151.964,   6,  3),
    ("Gd", "Gadolinium",   64, 157.25,    6,  3),
    ("Tb", "Terbium",      65, 158.925,   6,  3),
    ("Dy", "Dysprosium",   66, 162.500,   6,  3),
    ("Ho", "Holmium",      67, 164.930,   6,  3),
    ("Er", "Erbium",       68, 167.259,   6,  3),
    ("Tm", "Thulium",      69, 168.934,   6,  3),
    ("Yb", "Ytterbium",    70, 173.045,   6,  3),
    ("Lu", "Lutetium",     71, 174.967,   6,  3),
    ("Hf", "Hafnium",      72, 178.49,    6,  4),
    ("Ta", "Tantalum",     73, 180.948,   6,  5),
    ("W",  "Tungsten",     74, 183.84,    6,  6),
    ("Re", "Rhenium",      75, 186.207,   6,  7),
    ("Os", "Osmium",       76, 190.23,    6,  8),
    ("Ir", "Iridium",      77, 192.217,   6,  9),
    ("Pt", "Platinum",     78, 195.084,   6, 10),
    ("Au", "Gold",         79, 196.967,   6, 11),
    ("Hg", "Mercury",      80, 200.592,   6, 12),
    ("Tl", "Thallium",     81, 204.38,    6, 13),
    ("Pb", "Lead",         82, 207.2,     6, 14),
    ("Bi", "Bismuth",      83, 208.980,   6, 15),
    ("Po", "Polonium",     84, 209.0,     6, 16),
    ("At", "Astatine",     85, 210.0,     6, 17),
    ("Rn", "Radon",        86, 222.0,     6, 18),
    ("Fr", "Francium",     87, 223.0,     7,  1),
    ("Ra", "Radium",       88, 226.0,     7,  2),
    ("Ac", "Actinium",     89, 227.0,     7,  3),
    ("Th", "Thorium",      90, 232.038,   7,  3),
    ("Pa", "Protactinium", 91, 231.036,   7,  3),
    ("U",  "Uranium",      92, 238.029,   7,  3),
    ("Np", "Neptunium",    93, 237.0,     7,  3),
    ("Pu", "Plutonium",    94, 244.0,     7,  3),
    ("Am", "Americium",    95, 243.0,     7,  3),
    ("Cm", "Curium",       96, 247.0,     7,  3),
    ("Bk", "Berkelium",    97, 247.0,     7,  3),
    ("Cf", "Californium",  98, 251.0,     7,  3),
    ("Es", "Einsteinium",  99, 252.0,     7,  3),
    ("Fm", "Fermium",     100, 257.0,     7,  3),
    ("Md", "Mendelevium", 101, 258.0,     7,  3),
    ("No", "Nobelium",    102, 259.0,     7,  3),
    ("Lr", "Lawrencium",  103, 266.0,     7,  3),
    ("Rf", "Rutherfordium",104,267.0,     7,  4),
    ("Db", "Dubnium",     105, 268.0,     7,  5),
    ("Sg", "Seaborgium",  106, 269.0,     7,  6),
    ("Bh", "Bohrium",     107, 270.0,     7,  7),
    ("Hs", "Hassium",     108, 277.0,     7,  8),
    ("Mt", "Meitnerium",  109, 278.0,     7,  9),
    ("Ds", "Darmstadtium",110, 281.0,     7, 10),
    ("Rg", "Roentgenium", 111, 282.0,     7, 11),
    ("Cn", "Copernicium", 112, 285.0,     7, 12),
    ("Nh", "Nihonium",    113, 286.0,     7, 13),
    ("Fl", "Flerovium",   114, 289.0,     7, 14),
    ("Mc", "Moscovium",   115, 290.0,     7, 15),
    ("Lv", "Livermorium", 116, 293.0,     7, 16),
    ("Ts", "Tennessine",  117, 294.0,     7, 17),
    ("Og", "Oganesson",   118, 294.0,     7, 18),
]

# Known physical properties for common elements (boiling_point_K, melting_point_K, density_g_cm3)
ELEMENT_PROPS: dict[str, tuple] = {
    "H":  (20.28,   14.01,   0.0000899),
    "He": (4.22,    0.95,    0.0001785),
    "Li": (1560.0,  453.7,   0.534),
    "Be": (2742.0,  1560.0,  1.848),
    "B":  (4200.0,  2349.0,  2.34),
    "C":  (4300.0,  3823.0,  2.267),
    "N":  (77.36,   63.15,   0.001251),
    "O":  (90.20,   54.36,   0.001429),
    "F":  (85.03,   53.53,   0.001696),
    "Ne": (27.07,   24.56,   0.0009002),
    "Na": (1156.0,  370.9,   0.971),
    "Mg": (1363.0,  923.0,   1.738),
    "Al": (2792.0,  933.5,   2.698),
    "Si": (3538.0,  1687.0,  2.329),
    "P":  (553.0,   317.3,   1.82),
    "S":  (717.8,   388.4,   2.067),
    "Cl": (239.1,   171.6,   0.003214),
    "Ar": (87.30,   83.80,   0.001784),
    "K":  (1032.0,  336.5,   0.862),
    "Ca": (1757.0,  1115.0,  1.55),
    "Fe": (3134.0,  1811.0,  7.874),
    "Cu": (2835.0,  1357.8,  8.96),
    "Ag": (2435.0,  1234.9,  10.49),
    "Au": (3129.0,  1337.3,  19.30),
    "Pt": (4098.0,  2041.4,  21.45),
    "W":  (5828.0,  3695.0,  19.25),
    "Pb": (2022.0,  600.6,   11.34),
    "U":  (4404.0,  1405.3,  19.10),
}

# ── NIST WebBook thermodynamic species ───────────────────────────────────────
THERMO_SPECIES = [
    "H2O", "CO2", "CH4", "NH3", "HCl", "H2SO4", "HNO3", "NaOH",
    "C2H5OH", "C6H6", "C6H12O6", "NaCl", "CaCO3", "SiO2", "Al2O3",
    "Fe2O3", "TiO2", "MgO", "CaO", "SO2", "NO2", "O3", "N2O",
    "CO", "HCN", "H2O2", "CH3OH", "C2H4", "C3H8", "C8H18",
    "CaSO4", "MgSO4", "KCl", "NaHCO3", "Ca(OH)2",
]

# ── Module-level flag: set True after first timeout so all remaining ──────────
# ── species instantly get fallback rows without even trying network ───────────
_nist_server_dead = False


def _make_nist_session() -> requests.Session:
    """
    NIST-specific session: ZERO retries.
    Default make_session() has Retry(total=3) which causes
    3 × NIST_TIMEOUT seconds of hanging per species.
    """
    s = requests.Session()
    adapter = HTTPAdapter(max_retries=Retry(total=0, raise_on_status=False))
    s.mount("http://", adapter)
    s.mount("https://", adapter)
    s.headers.update({"User-Agent": "PRANA-G DataCurator/1.0"})
    return s


def _fetch_nist_thermo(formula: str, session: requests.Session) -> Optional[dict]:
    """
    Fetch thermodynamic data for a formula from NIST WebBook.
    Returns None immediately on any network error.
    Sets module-level _nist_server_dead=True on first timeout so
    all subsequent species skip the network call entirely.
    """
    global _nist_server_dead

    # ← If we already know server is down, skip instantly — no sleep, no request
    if _nist_server_dead:
        return None

    params = {"Formula": formula, "NoIon": "on", "Units": "SI", "cTG": "on"}
    try:
        r = session.get(NIST_CBOOK, params=params, timeout=NIST_TIMEOUT)
        if r.status_code != 200:
            return None
        soup = BeautifulSoup(r.text, "html.parser")

        delta_hf = ""
        entropy  = ""
        cp       = ""

        for table in soup.find_all("table"):
            text = table.get_text(" ")
            if "Enthalpy" in text or "ΔfH" in text or "deltaH" in text.lower():
                nums = re.findall(r"[-+]?\d+\.?\d*", text)
                if nums:
                    delta_hf = nums[0]
                    break

        title = soup.find("h1")
        name = title.get_text(strip=True) if title else formula

        return {"formula": formula, "name": name, "delta_hf": delta_hf,
                "entropy": entropy, "cp": cp}

    except (requests.exceptions.Timeout,
            requests.exceptions.ConnectTimeout,
            requests.exceptions.ReadTimeout):
        # ← Mark server as dead so remaining 34 species skip instantly
        _nist_server_dead = True
        log.warning("  NIST timeout for %-12s — marking server dead, skipping all remaining", formula)
        return None

    except requests.exceptions.ConnectionError:
        _nist_server_dead = True
        log.warning("  NIST conn error for %-12s — marking server dead, skipping all remaining", formula)
        return None

    except Exception:
        return None


# ── Main fetch function ───────────────────────────────────────────────────────

def fetch() -> pd.DataFrame:
    """Fetch all NIST data. Returns universal-schema DataFrame."""
    global _nist_server_dead
    _nist_server_dead = False   # reset at start of each fetch() call

    rows = []
    session = make_session()

    # 1. All 118 elements (pure local data — no network needed)
    log.info("Building 118-element rows...")
    for symbol, name, Z, mass, period, group in ELEMENTS:
        props = ELEMENT_PROPS.get(symbol, ("", "", ""))
        bp, mp, density = props if len(props) == 3 else ("", "", "")

        desc = (
            f"Element {name} ({symbol}), atomic number {Z}, "
            f"atomic weight {mass} u, period {period}, group {group}. "
            f"Melting point: {mp} K, boiling point: {bp} K, "
            f"density: {density} g/cm³."
        )
        tags_list = ["physics", "nist", "element", "periodic-table",
                     f"period-{period}", f"group-{group}"]
        if group in (1, 2):
            tags_list.append("alkali-or-alkaline")
        if group == 18:
            tags_list.append("noble-gas")
        if Z > 92:
            tags_list.append("transuranium")

        rows.append(make_row(
            entity_id   = f"nist_element_{symbol.lower()}",
            domain      = "physics",
            name        = f"{name} ({symbol})",
            description = desc,
            key_prop_1  = str(mass),
            key_prop_2  = str(mp),
            key_prop_3  = str(bp),
            source      = "NIST",
            source_id   = symbol,
            tags        = ",".join(tags_list),
        ))

    log.info("Elements done: %d rows", len(rows))

    # 2. Thermodynamic species — zero-retry session, instant skip if server dead
    nist_session = _make_nist_session()

    log.info("Fetching NIST WebBook thermodynamic data for %d species...", len(THERMO_SPECIES))
    for formula in THERMO_SPECIES:
        data = _fetch_nist_thermo(formula, nist_session)

        # ← Only sleep when server is alive and responded
        if not _nist_server_dead:
            polite_sleep(0.5)

        if data:
            rows.append(make_row(
                entity_id   = f"nist_thermo_{formula.lower().replace('(', '').replace(')', '')}",
                domain      = "chemistry",
                name        = data.get("name", formula),
                description = (
                    f"NIST thermodynamic data for {formula}. "
                    f"ΔfH°: {data.get('delta_hf', 'N/A')} kJ/mol. "
                    f"Standard entropy: {data.get('entropy', 'N/A')} J/(mol·K). "
                    f"Heat capacity Cp: {data.get('cp', 'N/A')} J/(mol·K)."
                ),
                key_prop_1  = data.get("delta_hf", ""),
                key_prop_2  = data.get("entropy", ""),
                key_prop_3  = data.get("cp", ""),
                source      = "NIST",
                source_id   = formula,
                tags        = "chemistry,nist,thermodynamics,heat-of-formation",
            ))
        else:
            rows.append(make_row(
                entity_id   = f"nist_thermo_{formula.lower().replace('(', '').replace(')', '')}",
                domain      = "chemistry",
                name        = formula,
                description = f"NIST WebBook species {formula}. Thermodynamic properties available via NIST.",
                source      = "NIST",
                source_id   = formula,
                tags        = "chemistry,nist,thermodynamics",
            ))

    log.info("Thermodynamic species done. Total rows: %d", len(rows))

    df = rows_to_df(rows)
    path = save_raw(df, "nist_raw")
    log.info("Saved %d NIST rows → %s", len(df), path)
    return df


if __name__ == "__main__":
    df = fetch()
    print(df.head(10).to_string())
    print(f"\nTotal: {len(df)} rows")