"""Machine-readable amendment-2 reading of the X1 sealed run (results review r1, P2: the runner's raw labels in
summary.json are superseded by rules fixed before opening; site and EVIDENCE text must come from this record).

Reads only the committed `docs/evidence/vnext_2026-11-30/x1_sealed_61001/summary.json` and writes
`docs/evidence/vnext_2026-11-30/x1_sealed_61001/reading_amendment2.json`.

    python -B tools/x1_reading_amendment2.py          # write
    python -B tools/x1_reading_amendment2.py --check  # exit 1 if the committed reading differs
"""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DIR = ROOT / "docs/evidence/vnext_2026-11-30/x1_sealed_61001"
SUMMARY = DIR / "summary.json"
OUT = DIR / "reading_amendment2.json"

TIE_PP = 1.0                       # amendment 2 §3: differences below 1.0 pp are ties
MAPS = ("Ma", "Mb", "Mc")          # voxel 0.10 / 0.15 / 0.20 m
VOXEL = {"Ma": 0.10, "Mb": 0.15, "Mc": 0.20}
RES = ("d8", "d4")                 # 78x58 (cheaper) / 156x117
PIXELS = {"d8": 78 * 58, "d4": 156 * 117}
LOW_POWER_N = 20                   # amendment 2 §1


def stage_a(cells: dict) -> dict:
    pairs = []
    for m in MAPS:
        for r in RES:
            c = cells["A_%s_tau10_%s" % (m, r)]
            pairs.append({"pair": "%s_%s" % (m, r), "cell": "A_%s_tau10_%s" % (m, r), "map": m, "res": r,
                          "verdict": c["primary_1m"]["verdict"],
                          "conservatism_1m": c["conservatism_1m_mean"],
                          "cspace_false_free_points_1m": c["num_cs_1m"],
                          "cspace_event_episodes_1m": c["cspace_1m"]["event_episodes"]})
    passing = [p for p in pairs if p["verdict"].startswith("PASS")]

    def better(a, b):  # True if a ranks before b
        d = (a["conservatism_1m"] - b["conservatism_1m"]) * 100.0
        if abs(d) >= TIE_PP:
            return d < 0
        if PIXELS[a["res"]] != PIXELS[b["res"]]:
            return PIXELS[a["res"]] < PIXELS[b["res"]]
        return VOXEL[a["map"]] > VOXEL[b["map"]]

    order = []
    for p in passing:                                  # insertion sort with the pairwise rule (small n, exact)
        i = 0
        while i < len(order) and better(order[i], p):
            i += 1
        order.insert(i, p)
    recommended, maps_used = [], set()
    for p in order:
        if p["map"] not in maps_used:
            recommended.append(p["pair"])
            maps_used.add(p["map"])
        if len(recommended) == 2:
            break
    caveats = [p["pair"] for p in pairs if p["pair"] in recommended and p["cspace_false_free_points_1m"] > 0]
    return {"pairs": pairs, "ranking": [p["pair"] for p in order], "recommended": recommended,
            "recommended_with_cspace_caveat": caveats,
            "note": "conservatism and cost only, not risk (amendment 1 §4); ties < 1.0 pp, cheaper first, "
                    "different maps (amendment 2 §3)"}


def stage_b(cells: dict) -> dict:
    arms = {}
    for a in ("B_NONE", "B_STALE", "B_REPOSE_EST", "B_REPOSE_ORACLE"):
        pj = cells[a]["post_jump_1m"]
        arms[a] = {"verdict": pj["verdict"], "n_episodes": pj["n_episodes"], "event_episodes": pj["event_episodes"],
                   "episode_share_upper95": pj.get("episode_share_upper95")}
    n_b = arms["B_NONE"]["n_episodes"]
    if n_b == 0:
        label = "NO_DATA"
    elif not arms["B_NONE"]["verdict"].startswith("FAIL"):
        label = "NOT_INFORMATIVE"
    else:
        label = "INFORMATIVE"
    if n_b and n_b < LOW_POWER_N:
        label += " (LOW_POWER)"
    return {"label": label, "n_B": n_b, "arms": arms,
            "note": "B_NONE did not fail -> NOT_INFORMATIVE, never HANDLING_NOT_NEEDED (amendment 2 §2); "
                    "LOW_POWER below 20 (§1)"}


def reading(summary: dict) -> dict:
    v = summary["verdicts"]
    cells = summary["cells"]
    return {
        "source": "docs/evidence/vnext_2026-11-30/x1_sealed_61001/summary.json",
        "validity": v["x1_validity"],
        "controls": {c: {"verdict": cells[c]["primary_1m"]["verdict"],
                         "event_episodes": cells[c]["primary_1m"]["event_episodes"],
                         "mean": cells[c]["primary_1m"]["mean"]}
                     for c in ("CONTROL_unknown_free", "CONTROL_free_sphere_060")},
        "e0": cells["E0_reference"]["primary_1m"]["verdict"],
        "stage_a": stage_a(cells),
        "stage_b": stage_b(cells),
        "raw_labels_superseded": {"stage_a": v["stage_a_recommended"], "stage_b": v["stage_b_label"]},
    }


def render(summary: dict) -> str:
    return json.dumps(reading(summary), indent=1, sort_keys=True) + "\n"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    text = render(json.loads(SUMMARY.read_text()))
    if "--check" in argv:
        ok = OUT.exists() and OUT.read_text() == text
        print("PASS" if ok else "FAIL: reading_amendment2.json differs from the summary")
        return 0 if ok else 1
    OUT.write_text(text)
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
