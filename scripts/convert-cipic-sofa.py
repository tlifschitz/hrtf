#!/usr/bin/env python3
"""Download CIPIC SOFA files and convert them to JSON for the web app.

Usage:
    pip install netcdf4 requests
    python3 scripts/convert-cipic-sofa.py

Outputs:
    public/hrir/<subject-id>.json   — one per subject
    public/hrir/subjects.json       — manifest listing all converted subjects
"""

import json
import os
import sys
from slab import HRTF

from pathlib import Path

import requests

try:
    import netCDF4
except ImportError:
    print("ERROR: netCDF4 is required. Install with: pip install netcdf4", file=sys.stderr)
    sys.exit(1)

CIPIC_b = "https://sofacoustics.org/data/database/cipic"
TDT_b = "https://sofacoustics.org/data/database/3d3a"
AACH_b = "https://sofacoustics.org/data/database/aachen"
ARI_b = "https://sofacoustics.org/data/database/ari"

TDT_m=map(lambda x: (x,"3D3A Subject"+x),map(str,[1,2,4]+list(range(10,45)))) 
AACH_m=map(lambda x: (x,"Aachen Subject"+x), [f"{i:02d}" for i in range(1, 49)])
ARI_m=map(lambda x: (x,"ARI Subject"+x), [f"{i}" for i in [2,4,5,8]+list(range(10, 165))])

# Subjects to convert: (id, label)
_CIPIC_m = [
("003","Subject 003"),
	("008","Subject 008"),
	("009","Subject 009"),
	("010","Subject 010"),
	("011","Subject 011"),
	("012","Subject 012"),
	("015","Subject 015"),
	("017","Subject 017"),
	("018","Subject 018"),
	("019","Subject 019"),
	("020","Subject 020"),
	("021","Subject 021"),
	("027","Subject 027"),
	("028","Subject 028"),
	("033","Subject 033"),
	("040","Subject 040"),
	("044","Subject 044"),
	("048","Subject 048"),
	("050","Subject 050"),
	("051","Subject 051"),
	("058","Subject 058"),
	("059","Subject 059"),
	("060","Subject 060"),
	("061","Subject 061"),
	("065","Subject 065"),
	("119","Subject 119"),
	("124","Subject 124"),
	("126","Subject 126"),
	("127","Subject 127"),
	("131","Subject 131"),
	("133","Subject 133"),
	("134","Subject 134"),
	("135","Subject 135"),
	("137","Subject 137"),
	("147","Subject 147"),
	("148","Subject 148"),
	("152","Subject 152"),
	("153","Subject 153"),
	("154","Subject 154"),
	("155","Subject 155"),
	("156","Subject 156"),
	("158","Subject 158"),
	("162","Subject 162"),
	("163","Subject 163"),
	("165","Subject 165")
]


CIPIC_m=map(lambda t: (t[0],"CIPIC "+t[1]), _CIPIC_m)

CACHE_DIR = Path("scripts/.sofa-cache")
OUTPUT_DIR = Path("public/hrir")
DECIMAL_PLACES = 6



def download_subj(subject_id: str, base_url: str, pf: str, sf: str,raw: bool) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{pf}{subject_id}{sf}.sofa"
    cached = CACHE_DIR / filename
    if cached.exists():
        print(f"  Using cached {cached}")
        return cached
    url = f"{base_url}/{filename}"
    print(f"  Downloading {url} ...")
    resp = requests.get(url, timeout=120)
    resp.raise_for_status()
    cached.write_bytes(resp.content)
    # WIP; may throw exception; if raw HRTF provided (non-DTF/diffuse-field EQed, case of Aachen dataset)
    if raw:
        sofa_obj = HRTF(cached)
        ress = sofa_obj.diffuse_field_equalization()
        ress.write_sofa(cached)
    print(f"  Saved to {cached} ({len(resp.content) / 1024:.0f} KB)")
    return cached



def convert_sofa_to_json(sofa_path: Path, subject_id: str, label: str) -> dict:
    """Read a SOFA file and return a JSON-serializable dict."""
    ds = netCDF4.Dataset(str(sofa_path), "r")

    sample_rate = float(ds.variables["Data.SamplingRate"][0])
    ir_data = ds.variables["Data.IR"][:]  # shape: (M, R, N) — measurements × receivers × samples
    positions = ds.variables["SourcePosition"][:]  # shape: (M, 3) — azimuth, elevation, radius

    entries = []
    num_measurements = ir_data.shape[0]
    for i in range(num_measurements):
        azimuth = round(float(positions[i, 0]), 2)
        elevation = round(float(positions[i, 1]), 2)
        left = [round(float(v), DECIMAL_PLACES) for v in ir_data[i, 0, :]]
        right = [round(float(v), DECIMAL_PLACES) for v in ir_data[i, 1, :]]
        entries.append({
            "azimuth": azimuth,
            "elevation": elevation,
            "left": left,
            "right": right,
        })

    ds.close()

    return {
        "sampleRate": int(sample_rate),
        "subjectId": subject_id,
        "entries": entries,
    }


def init(manifest,ds: list[tuple[str,str]],base_url: str, pf: str, sf:str, raw: bool):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for subject_id, label in ds:
        print(f"\nProcessing subject {subject_id} ({label})...")
        try:
            sofa_path = download_subj(subject_id, base_url, pf, sf, raw)
            dataset = convert_sofa_to_json(sofa_path, subject_id, label)

            out_file = OUTPUT_DIR / f"{pf}{subject_id}{sf}.json"
            with open(out_file, "w") as f:
                json.dump(dataset, f, separators=(",", ":"))

            size_mb = out_file.stat().st_size / (1024 * 1024)
            n_entries = len(dataset["entries"])
            print(f"  Wrote {out_file} ({n_entries} entries, {size_mb:.1f} MB)")

            manifest.append({
                "id": subject_id,
                "label": label,
                "file": f"{pf}{subject_id}{sf}.json",
            })
        except Exception as e:
            print(f"  ERROR processing subject {subject_id}: {e}", file=sys.stderr)
            # Write manifest
        


TDT=(TDT_m,TDT_b,"Subject","_HRIRs_dfeq",False)
AACH=(AACH_m,AACH_b,"MRT","",True)
CIPIC=(CIPIC_m,CIPIC_b,"subject_","",False)
ARI=(ARI_m,ARI_b,"dtf_nh","",False)

def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    manifest = []
    # print(f"\nFetching ARI data")
    # init(manifest,*ARI)                   # works, low base impulse amplification (maybe just some SOFA format stuff)
    print(f"\nFetching 3D3A data")
    init(manifest,*TDT)
    print(f"\nFetching CIPIC data")
    init(manifest,*CIPIC)
    # print(f"\nFetching AACH data")
    # init(manifest,*AACH)                  # see comments on download_subj
    manifest_path = OUTPUT_DIR / "subjects.json"
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)
    print(f"\nWrote manifest: {manifest_path} ({len(manifest)} subjects)")
    print("Done!")


if __name__ == "__main__":
    main()
