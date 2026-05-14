"""
ingestion package
Each module exposes fetch() -> pd.DataFrame with universal 10-field schema.
"""

from . import (
    nist_ingestion,
    nasa_power_ingestion,
    uniprot_ingestion,
    pubchem_ingestion,
    chembl_ingestion,
    materials_ingestion,
    pdb_ingestion,
    ncbi_gene_ingestion,
    agristack_ingestion,
    bhuvan_ingestion,
    soilgrids_ingestion,
)

ALL_MODULES = [
    ("NIST",               nist_ingestion),
    ("NASA POWER",         nasa_power_ingestion),
    ("UniProt",            uniprot_ingestion),
    ("PubChem",            pubchem_ingestion),
    ("ChEMBL",             chembl_ingestion),
    ("Materials Project",  materials_ingestion),
    ("PDB",                pdb_ingestion),
    ("NCBI Gene",          ncbi_gene_ingestion),
    ("AgriStack",          agristack_ingestion),
    ("Bhuvan/SoilGrids",   bhuvan_ingestion),
    ("SoilGrids",          soilgrids_ingestion),
]
