"""Generate the SYNTHETIC Sinderhoeve demo files (no real measurements exist yet).

Two partners, one shared key:
  partners/wenr/files/sinderhoeve-ghg-flux.csv     Wageningen Environmental Research — one row per sampling event
  partners/naturalis/files/sinderhoeve-edna.csv     Naturalis eDentity — one row per taxon detected per event

The field station mints the eventID; Naturalis reuses it on its eDNA occurrences (dwc:eventID in both
catalogue records). Ditch D06's flux chamber "failed", so the join shows an event with eDNA but no flux.

    python scripts/synthetic_sinderhoeve.py
"""
import csv
import os
import random

random.seed(20260512)
ROOT = os.path.join(os.path.dirname(__file__), "..")
DATE = "2026-05-12"
# Approximate position of the Sinderhoeve experimental station, Renkum (NL); one point for all ditches.
LAT, LON = 51.992, 5.743
DITCHES = [(f"D0{i}", "control" if i <= 3 else "nutrient-enriched") for i in range(1, 7)]
NO_FLUX = {"D06"}  # chamber failure: eDNA sample exists, no flux measurement


def event_id(ditch):
    return f"SWR-WENR:SH:{DATE}:{ditch}"


# 12S rRNA (MiFish-U) picks up vertebrates: fish, amphibians, some birds/mammals using the ditch.
TAXA = [  # name, rank, chance in control, chance in enriched
    ("Gasterosteus aculeatus", "species", 0.95, 0.9), ("Pungitius pungitius", "species", 0.9, 0.6),
    ("Rutilus rutilus", "species", 0.8, 0.9), ("Scardinius erythrophthalmus", "species", 0.7, 0.4),
    ("Tinca tinca", "species", 0.6, 0.5), ("Esox lucius", "species", 0.4, 0.15),
    ("Perca fluviatilis", "species", 0.5, 0.3), ("Carassius gibelio", "species", 0.1, 0.6),
    ("Misgurnus fossilis", "species", 0.3, 0.0), ("Cobitis taenia", "species", 0.35, 0.05),
    ("Lissotriton vulgaris", "species", 0.7, 0.3), ("Pelophylax", "genus", 0.85, 0.7),
    ("Rana temporaria", "species", 0.5, 0.2), ("Bufo bufo", "species", 0.3, 0.2),
    ("Gallinula chloropus", "species", 0.5, 0.5), ("Anas platyrhynchos", "species", 0.4, 0.6),
]


def edna_rows():
    rows = []
    for ditch, treatment in DITCHES:
        total = random.randint(42000, 88000)
        hits = [t for t in TAXA if random.random() < (t[2] if treatment == "control" else t[3])]
        weights = [random.lognormvariate(0, 1.2) for _ in hits]
        assigned = int(total * random.uniform(0.78, 0.93))  # the rest: unassigned / filtered reads
        for n, ((name, rank, *_), w) in enumerate(zip(hits, weights), 1):
            rows.append({
                "occurrenceID": f"NBC:eDentity:SH:{DATE}:{ditch}:{n:03d}",
                "eventID": event_id(ditch), "eventDate": DATE, "locationID": f"SWR-WENR:SH:{ditch}",
                "decimalLatitude": LAT, "decimalLongitude": LON, "basisOfRecord": "MaterialSample",
                "scientificName": name, "taxonRank": rank,
                "organismQuantity": max(12, round(assigned * w / sum(weights))),
                "organismQuantityType": "DNA sequence reads",
                "sampleSizeValue": total, "sampleSizeUnit": "DNA sequence reads",
                "target_gene": "12S rRNA",
            })
    return rows


def flux_rows():
    rows = []
    for ditch, treatment in DITCHES:
        if ditch in NO_FLUX:
            continue
        enriched = treatment == "nutrient-enriched"
        rows.append({
            "eventID": event_id(ditch), "eventDate": DATE, "locationID": f"SWR-WENR:SH:{ditch}",
            "treatment": treatment,
            "water_temp_c": round(random.uniform(15.8, 17.6), 1),
            "ch4_flux_mg_m2_d": round(random.uniform(90, 240) if enriched else random.uniform(18, 60), 1),
            "n2o_flux_ug_m2_d": round(random.uniform(320, 780) if enriched else random.uniform(40, 150), 0),
        })
    return rows


def write(path, rows):
    path = os.path.join(ROOT, path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows):>3} rows -> {os.path.relpath(path, ROOT)}")


if __name__ == "__main__":
    write("partners/naturalis/files/sinderhoeve-edna.csv", edna_rows())
    write("partners/wenr/files/sinderhoeve-ghg-flux.csv", flux_rows())
