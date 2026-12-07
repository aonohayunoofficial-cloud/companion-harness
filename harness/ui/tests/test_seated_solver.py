"""座位ソルバーの検算。

意図: 「初期ポーズが違っても腿が水平になる」を、宣言ではなく計算で確かめる。
参照: SPEC-UI-100 / harness.ui.pose.solve_seated
"""

import json
import math
import shutil
import subprocess

import pytest

from harness.ui import pose as ps


def _world(local: dict[str, ps.Quat]) -> dict[str, ps.Quat]:
    w = {}
    for name in ps.SEATED_ORDER:
        parent = ps.SEATED_PARENT.get(name)
        w[name] = ps.q_mul(w[parent], local[name]) if parent else local[name]
    return w


def _dir(world: dict[str, ps.Quat], name: str):
    return ps.q_rotate(world[name], (0.0, 1.0, 0.0))


def _rot_x(deg):
    a = math.radians(deg) / 2
    return (math.sin(a), 0.0, 0.0, math.cos(a))


def _rot_z(deg):
    a = math.radians(deg) / 2
    return (0.0, 0.0, math.sin(a), math.cos(a))


def _close(a, b, eps=1e-4):
    return all(abs(x - y) <= eps for x, y in zip(a, b))


REST_POSES = {
    "t_pose": {},
    "a_pose": {  # 腕を下げ、脚を少し前へ出した初期姿勢
        "leftUpperArm": _rot_z(-64), "rightUpperArm": _rot_z(64),
        "leftLowerArm": _rot_z(-10), "rightLowerArm": _rot_z(10),
        "leftUpperLeg": _rot_x(38), "rightUpperLeg": _rot_x(38),
        "leftLowerLeg": _rot_x(-12), "rightLowerLeg": _rot_x(-12),
        "spine": _rot_x(7), "chest": _rot_x(4),
    },
    "sitting_already": {  # 既に椅子に座った初期姿勢
        "leftUpperLeg": _rot_x(85), "rightUpperLeg": _rot_x(85),
        "leftLowerLeg": _rot_x(-82), "rightLowerLeg": _rot_x(-82),
        "leftUpperArm": _rot_z(-40), "rightUpperArm": _rot_z(40),
    },
}


@pytest.mark.parametrize("name", list(REST_POSES))
def test_world_directions_hit_the_targets_in_any_rest_pose(name):
    dirs = ps.seated_dirs()
    local = ps.solve_seated(REST_POSES[name], dirs)
    world = _world(local)
    for bone, target in dirs.items():
        assert _close(_dir(world, bone), ps._norm(target)), f"{name}: {bone} が目標の向きになっていない"


@pytest.mark.parametrize("name", list(REST_POSES))
def test_thighs_end_up_horizontal(name):
    local = ps.solve_seated(REST_POSES[name])
    world = _world(local)
    for side in ("left", "right"):
        d = _dir(world, f"{side}UpperLeg")
        assert abs(d[1]) < 0.25, f"{name}: {side} の腿が水平でない（y={d[1]:.2f}）"


@pytest.mark.parametrize("name", list(REST_POSES))
def test_shins_end_up_vertical(name):
    local = ps.solve_seated(REST_POSES[name])
    world = _world(local)
    for side in ("left", "right"):
        d = _dir(world, f"{side}LowerLeg")
        assert d[1] < -0.9, f"{name}: {side} の脛が下を向いていない（y={d[1]:.2f}）"


def test_result_is_independent_of_rest_pose():
    a = ps.solve_seated(REST_POSES["t_pose"])
    b = ps.solve_seated(REST_POSES["a_pose"])
    wa, wb = _world(a), _world(b)
    for bone in ps.seated_dirs():
        assert _close(_dir(wa, bone), _dir(wb, bone)), f"{bone}: 初期姿勢で結果が変わっている"


def test_hips_stay_at_rest_when_no_target():
    assert ps.solve_seated({"hips": _rot_x(20)})["hips"] == _rot_x(20)


def test_hips_drop_is_physical():
    assert -0.40 < ps.hips_drop_m() < -0.20


def test_spec_json_carries_dirs_order_and_parent():
    raw = ps.seated_vrm_json()
    assert "\n" not in raw
    data = json.loads(raw)
    assert set(data["dirs"]) == set(ps.SEATED_DIRS_KEYS)
    assert data["order"][0] == "hips" and data["parent"]["head"] == "neck"


# ---- JS 側のソルバーが Python と同じ結果を出すか（実物のコードを抜き出して実行） ----

def _solver_source() -> str:
    from harness.scripts import gen_shell_v3
    html = gen_shell_v3.build()
    a = html.index('<script id="seated-solver">') + len('<script id="seated-solver">')
    b = html.index("</script>", a)
    return html[a:b]


@pytest.mark.skipif(shutil.which("node") is None, reason="node が無い")
@pytest.mark.parametrize("name", list(REST_POSES))
def test_js_solver_matches_python(name, tmp_path):
    spec = ps.seated_vrm_json()
    rest = {k: list(v) for k, v in REST_POSES[name].items()}
    expected = ps.solve_seated(REST_POSES[name], ps.seated_dirs())
    (tmp_path / "case.json").write_text(json.dumps({"spec": spec, "rest": rest}))
    (tmp_path / "solver.js").write_text(_solver_source())
    runner = tmp_path / "run.js"
    runner.write_text(
        "const fs=require('fs'),vm=require('vm');\n"
        "const ctx={};vm.createContext(ctx);\n"
        "vm.runInContext(fs.readFileSync(__dirname+'/solver.js','utf8'),ctx);\n"
        "const c=JSON.parse(fs.readFileSync(__dirname+'/case.json','utf8'));\n"
        "const out=ctx.SeatedSolver.solve(JSON.parse(c.spec),c.rest);\n"
        "console.log(JSON.stringify(out));\n"
    )
    r = subprocess.run(["node", str(runner)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    for bone, q in expected.items():
        assert bone in got, f"{bone} がJSの出力に無い"
        assert _close(got[bone], list(q), 1e-3), f"{bone}: JS {got[bone]} != Python {list(q)}"
