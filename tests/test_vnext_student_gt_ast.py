"""N2 (student run plan 2026-12-05, section 1.3 / 12.3): static check that only the packed actor observation reaches the
student. CPU only, no simulation.

Scanned files: imitation/dagger.py, imitation/dagger_batched.py, tools/vnext_student_imitation.py.
(a) Every call whose callee is a student (`self.student`, `student`, `pol`, `policy`) has exactly one argument; that
    argument is a Name (optionally `.detach().clone()`) assigned in the same function from `OB.pack_actor(out.actor)`.
    The set of such call sites is exactly the known set (the driver makes no student call of its own).
(b) No Name / Attribute / Subscript key inside the argument of a student call, or of `deterministic_action` /
    `latent_mu`, is one of the simulation-side names.
(c) student.py, vnext_network.py and navrl_action_models.py import no simulation / teacher module.
Non-vacuous: a synthetic leaky snippet is flagged by (a) and (b); a clean synthetic call passes.
"""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCANNED = ("motar_vnext/imitation/dagger.py", "motar_vnext/imitation/dagger_batched.py",
           "tools/vnext_student_imitation.py")
STUDENT_CALLEES = {"self.student", "student", "pol", "policy"}
MODEL_FNS = {"deterministic_action", "latent_mu"}
FORBIDDEN = {"sim", "gt", "tout", "oracle", "pipe", "target_p", "target_v", "p_true", "scene", "critic"}
KNOWN_SITES = {("motar_vnext/imitation/dagger.py", "__call__"), ("motar_vnext/imitation/dagger_batched.py", "__call__")}
NO_SIM_IMPORT = ("motar_vnext/imitation/student.py", "aerial_gym/rl_training/rl_games/vnext_network.py",
                 "aerial_gym/rl_training/rl_games/navrl_action_models.py")
SIM_MODULES = ("bench", "bench_batched", "scene", "detector_emulator", "moving_target", "privilege", "teacher")


def dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = dotted(node.value)
        return None if base is None else base + "." + node.attr
    return None


def names_in(node):
    out = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Name):
            out.add(n.id)
        elif isinstance(n, ast.Attribute):
            out.add(n.attr)
        elif isinstance(n, ast.Subscript):
            sl = n.slice.value if isinstance(n.slice, ast.Index) else n.slice      # Python 3.8 / 3.9+
            if isinstance(sl, ast.Constant) and isinstance(sl.value, str):
                out.add(sl.value)
    return out


def is_pack_actor_of_out_actor(value):
    return (isinstance(value, ast.Call) and dotted(value.func) in ("OB.pack_actor", "pack_actor")
            and len(value.args) == 1 and dotted(value.args[0]) == "out.actor")


def strip_detach_clone(node):
    while isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("detach", "clone") \
            and not node.args:
        node = node.func.value
    return node


def scan(src, fname):
    """-> (student call sites [(fname, function)], violations [str])."""
    tree = ast.parse(src)
    sites, bad = [], []
    for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        assigns = {}
        for n in ast.walk(fn):
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    if isinstance(t, ast.Name):
                        assigns.setdefault(t.id, []).append(n.value)
        for call in [n for n in ast.walk(fn) if isinstance(n, ast.Call)]:
            callee = dotted(call.func)
            last = callee.split(".")[-1] if callee else None
            if callee in STUDENT_CALLEES:
                sites.append((fname, fn.name))
                if len(call.args) != 1 or call.keywords:
                    bad.append("%s:%d student call must have exactly one positional argument" % (fname, call.lineno))
                    continue
                arg = strip_detach_clone(call.args[0])
                if not isinstance(arg, ast.Name) or not assigns.get(arg.id) \
                        or not all(is_pack_actor_of_out_actor(v) for v in assigns[arg.id]):
                    bad.append("%s:%d student argument is not a Name assigned from OB.pack_actor(out.actor)"
                               % (fname, call.lineno))
                leak = names_in(call.args[0]) & FORBIDDEN
                if leak:
                    bad.append("%s:%d student argument mentions %s" % (fname, call.lineno, sorted(leak)))
            elif last in MODEL_FNS:
                leak = set().union(*[names_in(a) for a in call.args]) & FORBIDDEN if call.args else set()
                if leak:
                    bad.append("%s:%d %s argument mentions %s" % (fname, call.lineno, last, sorted(leak)))
    return sites, bad


class StudentInputAstTest(unittest.TestCase):
    def test_real_files(self):
        all_sites, all_bad = set(), []
        for rel in SCANNED:
            sites, bad = scan((ROOT / rel).read_text(), rel)
            all_sites |= set(sites)
            all_bad += bad
        self.assertEqual(all_bad, [])
        self.assertEqual(all_sites, KNOWN_SITES)
        self.assertGreaterEqual(len(all_sites), 2)

    def test_leaky_snippet_flagged(self):
        leaky = ("def f(self, out, sim):\n"
                 "    obs = OB.pack_actor(out.actor)\n"
                 "    a = self.student(torch.cat([obs, sim['target_p']], -1))\n")
        sites, bad = scan(leaky, "synthetic")
        self.assertEqual(len(sites), 1)
        self.assertTrue(any("not a Name" in b for b in bad))
        self.assertTrue(any("target_p" in b and "sim" in b for b in bad))
        other = ("def f(self, out, gt):\n"
                 "    obs = gt.target_rel()\n"
                 "    a = self.student(obs)\n")
        self.assertTrue(scan(other, "synthetic")[1])
        model = "def f(m, sim):\n    return ST.deterministic_action(m, sim['p_true'])\n"
        self.assertTrue(scan(model, "synthetic")[1])

    def test_clean_snippet_passes(self):
        clean = ("def f(self, out, sim):\n"
                 "    obs = OB.pack_actor(out.actor)\n"
                 "    a = self.student(obs.detach().clone())\n")
        sites, bad = scan(clean, "synthetic")
        self.assertEqual((len(sites), bad), (1, []))

    def test_student_modules_import_no_simulation(self):
        for rel in NO_SIM_IMPORT:
            tree = ast.parse((ROOT / rel).read_text())
            mods = set()
            for n in ast.walk(tree):
                if isinstance(n, ast.Import):
                    mods |= {a.name for a in n.names}
                elif isinstance(n, ast.ImportFrom):
                    mods.add(n.module or "")
                    mods |= {(n.module or "") + "." + a.name for a in n.names}
            hit = [m for m in mods if any(m.split(".")[-1] == s or ("." + s + ".") in ("." + m + ".")
                                          for s in SIM_MODULES)]
            self.assertEqual(hit, [], rel)
            self.assertTrue(mods, rel)                                   # the walk saw imports (non-vacuous)


if __name__ == "__main__":
    unittest.main()
