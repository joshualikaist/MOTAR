#!/usr/bin/env python3
"""CPU control of the P1 comparison (tools/vnext_search_train.parity) on real records.

The smoke cannot run P1 (the k24 reference exists only at production scale), so this script checks the comparison
itself: an independent re-run of the k24 validation cell 0 (an earlier OFF cell that reproduced it) must compare
equal, and perturbed copies of the reference and a cell with a different rule set must compare unequal.
Read-only on its inputs; writes one JSON (refuses to overwrite).
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from tools import vnext_search_train as S  # noqa: E402


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def compare(candidate, reference):
    return S.parity(candidate, reference, S.P1_KEYS, S.P1_DIAGNOSTIC_KEYS)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--reference', required=True, help='the k24 validation cell RESULT.json')
    parser.add_argument('--equal', nargs='+', required=True, help='RESULT.json files that must compare equal')
    parser.add_argument('--unequal', nargs='*', default=[], help='RESULT.json files that must compare unequal')
    parser.add_argument('--out', default=str(Path(__file__).with_name('P1_CONTROL.json')))
    args = parser.parse_args(argv)
    reference = json.loads(Path(args.reference).read_text())
    rows, ok = [], True
    for path in args.equal:
        result = compare(json.loads(Path(path).read_text()), reference)
        ok &= result['equal']
        rows.append(dict(kind='must_be_equal', path=path, sha256=sha(path), **result))
    for path in args.unequal:
        result = compare(json.loads(Path(path).read_text()), reference)
        ok &= not result['equal']
        rows.append(dict(kind='must_differ', path=path, sha256=sha(path), **result))
    perturbations = {
        'per_env.outcome[0]': lambda r: r['per_env']['outcome'].__setitem__(0, -2),
        'per_env.t_first_det[0]': lambda r: r['per_env']['t_first_det'].__setitem__(0, 1e9),
        'observation_digest': lambda r: r.__setitem__('observation_digest', r['observation_digest'][::-1]),
        'critic_digest removed': lambda r: r.pop('critic_digest'),
        'native_episode_return[0] + 1e-6': lambda r: r['native_episode_return'].__setitem__(
            0, r['native_episode_return'][0] + 1e-6),
        'reward_diagnostics.per_env_terms.time[0] + 1e-6': lambda r: r['reward_diagnostics']['per_env_terms'][
            'time'].__setitem__(0, r['reward_diagnostics']['per_env_terms']['time'][0] + 1e-6),
    }
    for name, change in perturbations.items():
        perturbed = copy.deepcopy(reference)
        change(perturbed)
        result = compare(perturbed, reference)
        ok &= not result['equal']
        rows.append(dict(kind='perturbed_reference_must_differ', perturbation=name, **result))
    record = dict(verdict='PASS' if ok else 'FAIL', reference=args.reference, reference_sha256=sha(args.reference),
                  keys=list(S.P1_KEYS), diagnostic_keys=list(S.P1_DIAGNOSTIC_KEYS), rows=rows,
                  script_sha256=sha(__file__), driver_sha256=sha(ROOT / 'tools/vnext_search_train.py'),
                  scope='the P1 comparison function on real records; not a run of the driver')
    with Path(args.out).open('x') as stream:
        stream.write(json.dumps(record, indent=1, sort_keys=True) + '\n')
    print(json.dumps(dict(verdict=record['verdict'], rows=[(r['kind'], r.get('path', r.get('perturbation')),
                                                            r['equal'], r['differ'], r['missing']) for r in rows]),
                     indent=1))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
