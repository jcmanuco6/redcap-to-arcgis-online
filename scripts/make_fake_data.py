"""Write sample/sample_inspections.csv: 300 made-up inspections, 10 with bad coordinates."""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[1] / "sample" / "sample_inspections.csv"
ROWS = 300
COLUMNS = [
    "inspector", "facility_type_code", "inspection_date", "registry_number",
    "facility_name", "address", "lat", "lon", "region", "municipality", "zip", "purpose",
]
# code -> name used inside made-up facility names
FACILITY_KINDS = {
    1: "Clinic", 2: "Imaging Center", 3: "Private Office", 4: "Correctional Unit",
    5: "Dental Office", 6: "School", 7: "Hospital", 8: "Plant", 9: "Forensic Lab", 10: "Port",
    11: "Radiotherapy Center", 12: "Veterinary Clinic",
}
# (municipality, region code, approximate lat, approximate lon)
TOWNS = [
    ("Aguadilla", "01", 18.43, -67.15), ("Arecibo", "02", 18.47, -66.72),
    ("Bayamón", "03", 18.40, -66.16), ("Caguas", "04", 18.23, -66.04),
    ("Fajardo", "05", 18.33, -65.65), ("Mayagüez", "06", 18.20, -67.14),
    ("Ponce", "07", 18.01, -66.61), ("San Juan", "08", 18.43, -66.07),
]
# Inland rectangles as (south, north, west, east): every point in them is on the main island.
AREAS = [
    (18.05, 18.38, -67.10, -65.90),  # west and centre
    (18.22, 18.35, -65.90, -65.68),  # east, towards Fajardo
]
# (lat, lon) values that the pipeline must reject
BAD_COORDINATES = [
    ("", ""), ("", "-66.50000"), ("18.20000", ""), ("N/A", "N/A"), ("18,20000", "-66,50000"),
    ("0", "0"), ("-66.50000", "18.20000"), ("18.20000", "66.50000"),
    ("25.76000", "-80.19000"), ("91.00000", "-66.50000"),
]


def make_rows(seed=42):
    rng = random.Random(seed)
    bad = dict(zip(rng.sample(range(ROWS), len(BAD_COORDINATES)), BAD_COORDINATES))
    rows = []
    for i in range(ROWS):
        # Pick a rectangle in proportion to its size, so points spread evenly.
        south, north, west, east = rng.choices(AREAS, [(n - s) * (e - w) for s, n, w, e in AREAS])[0]
        lat = rng.uniform(south, north)
        lon = rng.uniform(west, east)
        town, region, _, _ = min(TOWNS, key=lambda t: (t[2] - lat) ** 2 + (t[3] - lon) ** 2)
        code = rng.choice(list(FACILITY_KINDS))
        lat_text, lon_text = bad.get(i, (f"{lat:.5f}", f"{lon:.5f}"))
        rows.append({
            "inspector": f"inspector_{rng.randint(1, 8):02d}",
            "facility_type_code": code,
            "inspection_date": date(2025, 1, 1) + timedelta(days=rng.randrange(365)),
            "registry_number": f"FAKE-{i + 1:04d}",
            "facility_name": f"Example {FACILITY_KINDS[code]} {i + 1:03d}",
            "address": f"{rng.randint(1, 999)} Calle Ficticia",
            "lat": lat_text,
            "lon": lon_text,
            "region": region,
            "municipality": town,
            "zip": "00000",
            "purpose": rng.choice(["routine", "follow-up", "new registration"]),
        })
    return rows


def main():
    OUTPUT.parent.mkdir(exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(make_rows())
    print(f"Wrote {ROWS} rows to {OUTPUT}")


if __name__ == "__main__":
    main()
