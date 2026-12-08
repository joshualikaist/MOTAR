"""Gateway defaults equal the simulation caps (D-2026-12-09-2); read with ast, nothing is imported."""
import ast
import math
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
GATEWAY = ROOT / "ros1/motar_vnext_ros/scripts/cmd_gateway.py"
PARAMS = ("~vxy_max", "~vz_max", "~yaw_rate_max_deg")


def number(node):
    if isinstance(node, ast.Call) and getattr(node.func, "attr", None) == "radians":
        return math.radians(number(node.args[0]))
    return float(ast.literal_eval(node))


def class_field(path, cls, name):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ClassDef) and node.name == cls:
            for st in node.body:
                if isinstance(st, ast.AnnAssign) and getattr(st.target, "id", None) == name:
                    return number(st.value)
    raise KeyError(f"{cls}.{name}")


def module_constant(path, name):
    for st in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(st, ast.Assign) and getattr(st.targets[0], "id", None) == name:
            return number(st.value)
    raise KeyError(name)


def gateway_defaults(source):
    core, params = {}, {}
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ClassDef) and node.name == "GatewayCore":
            init = next(st for st in node.body if isinstance(st, ast.FunctionDef) and st.name == "__init__")
            names = [a.arg for a in init.args.args][-len(init.args.defaults):]
            core = {n: number(d) for n, d in zip(names, init.args.defaults)}
        if (isinstance(node, ast.Call) and getattr(node.func, "id", None) == "gp" and len(node.args) == 2
                and isinstance(node.args[0], ast.Constant) and node.args[0].value in PARAMS):
            params[node.args[0].value] = number(node.args[1])
    return core, params


def mismatches(source):
    core, params = gateway_defaults(source)
    vxy = class_field(ROOT / "motar_vnext/pipeline.py", "PipelineConfig", "v_xy_cap_mps")
    vz = module_constant(ROOT / "motar_vnext/obs_builder.py", "VZ_SCALE_MPS")
    yaw = class_field(ROOT / "motar_vnext/planner_a.py", "PlannerConfig", "yaw_rate_max")
    pairs = [("vxy_max", core["vxy_max"], vxy), ("~vxy_max", params["~vxy_max"], vxy),
             ("vz_max", core["vz_max"], vz), ("~vz_max", params["~vz_max"], vz),
             ("yaw_rate_max", core["yaw_rate_max"], yaw),
             ("~yaw_rate_max_deg", math.radians(params["~yaw_rate_max_deg"]), yaw)]
    return [f"{k}: gateway {g} != simulation {s}" for k, g, s in pairs if not math.isclose(g, s, abs_tol=1e-4)]


class GatewayCapsTest(unittest.TestCase):
    def setUp(self):
        self.source = GATEWAY.read_text(encoding="utf-8")

    def test_gateway_defaults_equal_the_simulation_caps(self):
        self.assertEqual(mismatches(self.source), [])

    def test_a_changed_default_is_caught(self):
        for old, new in (("vxy_max=2.0,", "vxy_max=1.5,"), ('gp("~vxy_max", 2.0)', 'gp("~vxy_max", 1.5)'),
                         ("vz_max=0.5,", "vz_max=0.6,"), ('gp("~vz_max", 0.5)', 'gp("~vz_max", 0.6)'),
                         ("yaw_rate_max=math.radians(90.0)", "yaw_rate_max=math.radians(60.0)"),
                         ('gp("~yaw_rate_max_deg", 90.0)', 'gp("~yaw_rate_max_deg", 60.0)')):
            self.assertEqual(self.source.count(old), 1, old)
            self.assertEqual(len(mismatches(self.source.replace(old, new))), 1, new)


if __name__ == "__main__":
    unittest.main()
