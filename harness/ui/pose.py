"""pose — 「作業する様」を1箇所で定義し、機械で検算する

目的:
    キャラクターが机に向かって座り、手を作業面に置いている状態を、数値の仕様として持つ。
    シェルはこの値を受け取って関節を置くだけで、姿勢をJS側で決めない。

意図:
    「作業して見えるか」を目視だけで判定すると、毎回基準がぶれる。ここでは
    座面接地・足接地・手の到達・肘の高さ・視線の高さを**数値の条件**にして、
    満たさなければテストで落ちるようにする。動きは姿勢に**加算**する層として定義し、
    状態（待機/作業/完了/失敗/あたふた）ごとに層を差し替える。姿勢そのものは1つ。
    これで「動きの検討を重ねる」＝層を足す作業になり、土台が動かない。

前提:
    - 座標は three.js と同じ（Y上、Z手前）。部屋の机天板は room_layout.DESK_TOP_Y
    - 単位はメートル、角度はラジアン
    - 体の原点は足元（y=0）。椅子は body の位置に含めない
    - 描画は行わない。関節位置の計算と検算だけ

参照:
    SPEC-CHAR-004 v1.22 / SPEC-UI-087（寸法基準）/ SPEC-UI-096（作業姿勢）/ IMPL-UI-096
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from typing import Any

SEAT_Y = 0.45
"""座面の高さ。SPEC-UI-087 の寸法基準。"""

DESK_TOP_Y = 0.748
"""机天板の高さ。room_layout.DESK_TOP_Y と一致させる。"""

BODY_Z = -0.86
"""体の奥行き位置。机の手前側（z>0）に手が届く範囲に座る。"""

TORSO_LEN = 0.50
"""骨盤中心から肩の付け根までの長さ。"""

NECK_LEN = 0.09
HEAD_R = 0.105
"""頭の半径。目線は頭中心からわずかに上・手前。"""

UPPER_ARM = 0.285
FORE_ARM = 0.245
HAND_R = 0.052

LEAN = math.radians(16)
"""上体の前傾。0だと背もたれに寄った「休憩」に見える。作業は前傾。"""

LATERAL = 0.185
"""肩の付け根の左右オフセット。"""

WORK_HAND = {"x": 0.30, "y": DESK_TOP_Y + 0.055, "z": -0.30}
"""作業中の手の中心（キーボード上）。机の天板から指の厚みぶん上。"""

IDLE_HAND = {"x": 0.26, "y": DESK_TOP_Y + 0.045, "z": -0.16}
"""待機中に置く手（マグの手前）。片手だけ机に残す。"""


@dataclass
class Pose:
    """姿勢1つ。関節のワールド座標と、検算の材料をまとめる。

    意図: シェルへは座標で渡す。角度の符号規則をJSと共有すると必ずズレる。
    See: build() / checks()
    """

    joints: dict[str, tuple[float, float, float]] = field(default_factory=dict)
    reach: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """描画側へ渡す形。関節名はそのままメッシュの対応に使う。

        意図: 追加の関節を増やしても、JSは知っている名前だけ拾えばよい。
        See: shell_v3.template.html の buildBody()
        """
        return {
            "seatY": SEAT_Y,
            "deskTopY": DESK_TOP_Y,
            "bodyZ": BODY_Z,
            "headR": HEAD_R,
            "handR": HAND_R,
            "joints": {k: [round(v, 4) for v in p] for k, p in self.joints.items()},
            "reach": {k: round(v, 4) for k, v in self.reach.items()},
        }


def _rot_x(v: tuple[float, float, float], a: float) -> tuple[float, float, float]:
    """YZ平面で回す（前傾・腕の俯仰に使う）。

    意図: 左右対称の姿勢を1回の回転で作る。左右で別々に書くと必ず非対称になる。
    See: build()
    """
    y, z = v[1], v[2]
    c, s = math.cos(a), math.sin(a)
    return (v[0], y * c - z * s, y * s + z * c)


def build(lean: float = LEAN, hand: dict[str, float] | None = None) -> Pose:
    """座位の作業姿勢を組み立てる。手の目標位置から肘を逆算する（2リンクIK）。

    意図: 手を先に決める。肘から先を決めると、机の上のキーボードに手が届かない姿勢が平気で出る。
    See: checks()
    """
    hand = dict(hand or WORK_HAND)
    pelvis = (0.0, SEAT_Y + 0.02, BODY_Z)
    torso = _rot_x((0.0, TORSO_LEN, 0.0), lean)
    chest = (pelvis[0] + torso[0], pelvis[1] + torso[1], pelvis[2] + torso[2])
    neck_top = _rot_x((0.0, NECK_LEN, 0.0), lean)
    head = (chest[0] + neck_top[0], chest[1] + neck_top[1], chest[2] + neck_top[2])

    joints: dict[str, tuple[float, float, float]] = {
        "pelvis": pelvis,
        "chest": chest,
        "head": head,
    }
    reach: dict[str, float] = {}
    for side, sx in (("L", -1.0), ("R", 1.0)):
        shoulder = (chest[0] + sx * LATERAL, chest[1] - 0.02, chest[2] + 0.01)
        target = (hand["x"] + sx * 0.055, hand["y"], hand["z"])
        elbow, dist = _solve_elbow(shoulder, target)
        joints[f"shoulder{side}"] = shoulder
        joints[f"elbow{side}"] = elbow
        joints[f"hand{side}"] = target
        reach[side] = dist
    # 膝と足（椅子の座面から床へ）。足は机の下に引く
    for side, sx in (("L", -1.0), ("R", 1.0)):
        knee = (sx * 0.10, SEAT_Y - 0.02, BODY_Z + 0.34)
        foot = (sx * 0.11, 0.015, BODY_Z + 0.10)
        joints[f"hip{side}"] = (sx * 0.10, SEAT_Y + 0.02, BODY_Z + 0.02)
        joints[f"knee{side}"] = knee
        joints[f"foot{side}"] = foot
    return Pose(joints=joints, reach=reach)


def _solve_elbow(shoulder: tuple[float, float, float],
                 target: tuple[float, float, float]) -> tuple[tuple[float, float, float], float]:
    """肩と手の位置から肘を決める（2リンク・肘は下向きに曲げる）。

    意図: 肘が上を向くと「万歳」に見える。下に落ちる解を選ぶ。
    See: build()
    """
    dy = target[1] - shoulder[1]
    dz = target[2] - shoulder[2]
    d = math.hypot(dy, dz)
    reach_max = (UPPER_ARM + FORE_ARM) * 0.995
    d = min(d, reach_max)
    # 余弦定理で肩の内角を出し、そこから上腕の向きを決める
    cos_a = (UPPER_ARM ** 2 + d ** 2 - FORE_ARM ** 2) / (2 * UPPER_ARM * d)
    cos_a = max(-1.0, min(1.0, cos_a))
    a = math.acos(cos_a)
    base = math.atan2(dz, -dy)  # 真下を0とした前傾角
    ang = base - a
    ex = shoulder[0]
    ey = shoulder[1] - UPPER_ARM * math.cos(ang)
    ez = shoulder[2] + UPPER_ARM * math.sin(ang)
    dist = math.hypot(target[1] - shoulder[1], target[2] - shoulder[2])
    return (ex, ey, ez), dist


def checks(pose: Pose | None = None) -> list[str]:
    """「作業する様」の条件を全部返す。空なら可。

    意図: 目視の前に、機械で落とせるものは落とす。座面に浮いた姿勢は数値で即わかる。
    See: build()
    """
    p = pose or build()
    j = p.joints
    out: list[str] = []

    if abs(j["pelvis"][1] - (SEAT_Y + 0.02)) > 0.02:
        out.append("pelvis: 座面に接地していない")
    if j["footL"][1] > 0.03 or j["footR"][1] > 0.03:
        out.append("foot: 足が床に接地していない")
    if j["head"][1] - DESK_TOP_Y < 0.20:
        out.append("head: 頭が机に近すぎる（埋まって見える）")
    for side in ("L", "R"):
        h = j[f"hand{side}"]
        if not (DESK_TOP_Y - 0.02 <= h[1] <= DESK_TOP_Y + 0.12):
            out.append(f"hand{side}: 手が作業面の高さに無い（{h[1]:.3f}）")
        if abs(h[0]) > 1.20 or not (-0.48 <= h[2] <= 0.42):
            out.append(f"hand{side}: 手が机の範囲外")
        if p.reach[side] > UPPER_ARM + FORE_ARM:
            out.append(f"hand{side}: 腕が届いていない（{p.reach[side]:.3f}）")
        if j[f"elbow{side}"][1] < DESK_TOP_Y - 0.18:
            out.append(f"elbow{side}: 肘が下がりすぎている")
        if j[f"elbow{side}"][1] > DESK_TOP_Y + 0.16:
            out.append(f"elbow{side}: 肘が上がりすぎている（万歳に見える）")
    eye = j["head"][1] + 0.03
    if not (1.05 <= eye <= 1.38):
        out.append(f"eye: 目線の高さが不自然（{eye:.3f}）")
    return out


# 動きの層。姿勢は固定したまま、関節に加算する揺れだけを持つ。
# 「重ねる」単位をここに揃える（新状態は行を足すだけで済む）
MOTIONS: dict[str, list[dict[str, Any]]] = {
    "idle": [
        {"joint": "body", "axis": "y", "amp": 0.006, "freq": 0.28, "phase": 0.0},
        {"joint": "head", "axis": "z", "amp": 0.030, "freq": 0.09, "phase": 0.7},
        {"joint": "head", "axis": "x", "amp": 0.012, "freq": 0.05, "phase": 1.9},
    ],
    "work": [
        {"joint": "body", "axis": "y", "amp": 0.004, "freq": 0.33, "phase": 0.0},
        {"joint": "head", "axis": "z", "amp": 0.020, "freq": 0.12, "phase": 0.4},
        {"joint": "handL", "axis": "y", "amp": 0.009, "freq": 4.1, "phase": 0.0},
        {"joint": "handR", "axis": "y", "amp": 0.009, "freq": 3.7, "phase": 1.1},
        {"joint": "elbowL", "axis": "y", "amp": 0.004, "freq": 4.1, "phase": 0.2},
        {"joint": "elbowR", "axis": "y", "amp": 0.004, "freq": 3.7, "phase": 1.3},
    ],
    "done": [
        {"joint": "body", "axis": "y", "amp": 0.010, "freq": 0.45, "phase": 0.0},
        {"joint": "head", "axis": "z", "amp": 0.010, "freq": 0.20, "phase": 0.0},
        {"joint": "head", "axis": "x", "amp": 0.030, "freq": 0.18, "phase": 0.0},
    ],
    "fail": [
        {"joint": "body", "axis": "z", "amp": 0.020, "freq": 2.6, "phase": 0.0},
        {"joint": "head", "axis": "z", "amp": 0.045, "freq": 2.2, "phase": 0.6},
    ],
}
"""状態ごとの追加揺れ。amp はメートル、freq は Hz、phase はラジアン。

意図: 姿勢（build）は1つ。状態で変わるのは「重ねる層」だけ。
    新しい状態はここへ1行足し、姿勢は触らない。
See: SPEC-UI-011（状態→モーション表）
"""


REFERENCE_HEIGHT = 1.62
"""VRMの基準身長。SPEC-UI-087 の頭頂基準。"""

HIPS_RATIO = 0.53
"""立位での股関節の高さ / 身長。座位の目標高さを出すのに使う。"""

FACING_Z = -1.0
"""VRM1（rotateVRM0 後）の正面方向。

意図: 目標の向きは「モデルの正面」基準で書く。シーン側の回転で+Zへ向ける。
    正面が逆のモデルは window.SYSdata.vrm_forward_z で反転できる。
See: SEATED_DIRS
"""

_SEATED_DIRS_RAW: dict[str, tuple[float, float, float]] = {
    # 体幹: ほぼ上、わずかに前へ（前傾16度に相当する配分）
    "spine": (0.0, 1.0, 0.16),
    "chest": (0.0, 1.0, 0.11),
    "neck": (0.0, 1.0, 0.07),
    "head": (0.0, 1.0, 0.02),
    # 脚: 腿は水平（わずかに開く）、脛は下、足は前
    "leftUpperLeg": (0.14, -0.10, 0.98),
    "rightUpperLeg": (-0.14, -0.10, 0.98),
    "leftLowerLeg": (0.02, -1.00, 0.16),
    "rightLowerLeg": (-0.02, -1.00, 0.16),
    "leftFoot": (0.02, -0.30, 0.95),
    "rightFoot": (-0.02, -0.30, 0.95),
    # 腕: 前下へ落とし、前腕は机へ向ける
    "leftUpperArm": (0.22, -0.72, 0.66),
    "rightUpperArm": (-0.22, -0.72, 0.66),
    "leftLowerArm": (0.10, -0.62, 0.78),
    "rightLowerArm": (-0.10, -0.62, 0.78),
    "leftHand": (0.06, -0.55, 0.83),
    "rightHand": (-0.06, -0.55, 0.83),
}
"""骨の「向き」だけを持つ表。角度ではなく方向なのが要点。

意図: 角度の加算は初期ポーズがTポーズでないと破綻する（腿が水平にならない）。
    向きを絶対で指定し、初期姿勢からの差分で当てれば、Aポーズでも腕下げでも同じ座位になる。
    値はモデル正面基準（X=右, Y=上, Z=正面）の方向ベクトル。正規化は読み込み時。
See: SEATED_ORDER / SEATED_PARENT / solve_seated()
"""

SEATED_ORDER: tuple[str, ...] = (
    "hips", "spine", "chest", "neck", "head",
    "leftUpperLeg", "leftLowerLeg", "leftFoot",
    "rightUpperLeg", "rightLowerLeg", "rightFoot",
    "leftUpperArm", "leftLowerArm", "leftHand",
    "rightUpperArm", "rightLowerArm", "rightHand",
)
"""親から子への順。世界の向きを先に決めるので、順序を守らないと子が親に引き戻される。"""

SEATED_PARENT: dict[str, str] = {
    "spine": "hips", "chest": "spine", "neck": "chest", "head": "neck",
    "leftUpperLeg": "hips", "leftLowerLeg": "leftUpperLeg", "leftFoot": "leftLowerLeg",
    "rightUpperLeg": "hips", "rightLowerLeg": "rightUpperLeg", "rightFoot": "rightLowerLeg",
    "leftUpperArm": "chest", "leftLowerArm": "leftUpperArm", "leftHand": "leftLowerArm",
    "rightUpperArm": "chest", "rightLowerArm": "rightUpperArm", "rightHand": "rightLowerArm",
}
"""骨の親子。hips だけ根。"""


def _norm(v: tuple[float, float, float]) -> tuple[float, float, float]:
    """方向ベクトルを単位長にする。

    意図: 表は手書きなので長さが揃っていない。ここで1回だけ揃える。
    See: SEATED_DIRS
    """
    L = (v[0] ** 2 + v[1] ** 2 + v[2] ** 2) ** 0.5 or 1.0
    return (v[0] / L, v[1] / L, v[2] / L)


def seated_dirs() -> dict[str, tuple[float, float, float]]:
    """正面方向を反映した単位方向の表を返す。

    意図: FACING_Z の反転を1箇所で効かせる。
    See: FACING_Z
    """
    return {k: _norm((v[0], v[1], v[2] * FACING_Z)) for k, v in _SEATED_DIRS_RAW.items()}


SEATED_DIRS_KEYS: tuple[str, ...] = tuple(_SEATED_DIRS_RAW)
"""向きを持つ骨の一覧（テストと仕様の突き合わせ用）。"""


def hips_drop_m() -> float:
    """立位の股関節から座位の股関節までの下げ幅（メートル）。

    意図: 身長差で変わるので、比率から出す。固定値を書くと背の高い子で足が浮く。
    See: REFERENCE_HEIGHT / HIPS_RATIO
    """
    return round((SEAT_Y + 0.10) - REFERENCE_HEIGHT * HIPS_RATIO, 4)


# ---- クォータニオン（JSと同じ式。式を共有しないと検算できない） ----

Quat = tuple[float, float, float, float]


def q_mul(a: Quat, b: Quat) -> Quat:
    """ハミルトン積。

    意図: 回転の合成順を1箇所に閉じ込める。
    See: solve_seated()
    """
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def q_conj(q: Quat) -> Quat:
    """共役（単位クォータニオンの逆回転）。

    意図: 親の世界回転を外してローカルへ戻すのに使う。
    See: solve_seated()
    """
    return (-q[0], -q[1], -q[2], q[3])


def q_rotate(q: Quat, v: tuple[float, float, float]) -> tuple[float, float, float]:
    """ベクトルを回す（q * v * q^-1 を展開した形）。

    意図: 骨の「向き」はボーカルの+Yを回したもの。行列を作らずに済ませる。
    See: solve_seated()
    """
    x, y, z, w = q
    vx, vy, vz = v
    tx = 2 * (y * vz - z * vy)
    ty = 2 * (z * vx - x * vz)
    tz = 2 * (x * vy - y * vx)
    return (
        vx + w * tx + (y * tz - z * ty),
        vy + w * ty + (z * tx - x * tz),
        vz + w * tz + (x * ty - y * tx),
    )


def q_from_unit_vectors(u: tuple[float, float, float], v: tuple[float, float, float]) -> Quat:
    """u を v へ写す最短回転。

    意図: 「初期の向き→目標の向き」の差分をここで作る。ねじれを増やさない。
    See: solve_seated()
    """
    d = u[0] * v[0] + u[1] * v[1] + u[2] * v[2]
    if d < -0.999999:
        # 真逆: 任意の直交軸で180度
        ax = (1.0, 0.0, 0.0) if abs(u[0]) < 0.9 else (0.0, 1.0, 0.0)
        cx = (u[1] * ax[2] - u[2] * ax[1], u[2] * ax[0] - u[0] * ax[2], u[0] * ax[1] - u[1] * ax[0])
        L = (cx[0] ** 2 + cx[1] ** 2 + cx[2] ** 2) ** 0.5 or 1.0
        return (cx[0] / L, cx[1] / L, cx[2] / L, 0.0)
    cx = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    w = 1.0 + d
    L = (cx[0] ** 2 + cx[1] ** 2 + cx[2] ** 2 + w * w) ** 0.5 or 1.0
    return (cx[0] / L, cx[1] / L, cx[2] / L, w / L)


def solve_seated(rest_local: dict[str, Quat],
                 dirs: dict[str, tuple[float, float, float]] | None = None) -> dict[str, Quat]:
    """初期ポーズに依存せず、骨の向きを目標へ合わせるローカル回転を返す。

    意図: 加算だとAポーズのVRMで腿が水平にならない。ここでは
        1) 初期の世界回転から「今の向き」を出し
        2) 目標の向きへの差分を世界で掛け
        3) 親の新しい世界回転で割ってローカルへ戻す
    とする。初期姿勢が何であっても、仕上がりの向きは同じになる。
    See: SEATED_DIRS / SEATED_ORDER
    """
    dirs = dirs or seated_dirs()
    rest_world: dict[str, Quat] = {}
    for name in SEATED_ORDER:
        local = rest_local.get(name, (0.0, 0.0, 0.0, 1.0))
        parent = SEATED_PARENT.get(name)
        rest_world[name] = q_mul(rest_world[parent], local) if parent else local
    out: dict[str, Quat] = {}
    new_world: dict[str, Quat] = {}
    for name in SEATED_ORDER:
        parent = SEATED_PARENT.get(name)
        parent_world = new_world[parent] if parent else (0.0, 0.0, 0.0, 1.0)
        target = dirs.get(name)
        if target is None:
            local = rest_local.get(name, (0.0, 0.0, 0.0, 1.0))
            out[name] = local
            new_world[name] = q_mul(parent_world, local)
            continue
        rw = rest_world[name]
        cur = q_rotate(rw, (0.0, 1.0, 0.0))
        delta = q_from_unit_vectors(cur, _norm(target))
        want_world = q_mul(delta, rw)
        out[name] = q_mul(q_conj(parent_world), want_world)
        new_world[name] = want_world
    return out


def seated_vrm_json() -> str:
    """向きの表・順序・親子・下げ幅を1行JSONで返す（HTMLへ差し込む）。

    意図: JSは数値を持たない。当て方（式）だけを持つ。
    See: solve_seated()
    """
    data = {
        "referenceHeight": REFERENCE_HEIGHT,
        "seatY": SEAT_Y,
        "hipAboveSeat": 0.10,
        "facingZ": FACING_Z,
        "order": list(SEATED_ORDER),
        "parent": dict(SEATED_PARENT),
        "dirs": {k: [round(c, 5) for c in v] for k, v in seated_dirs().items()},
        "hipsDropM": hips_drop_m(),
    }
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False)


def motion_json() -> str:
    """層の定義を1行JSONで返す。

    意図: 状態YAMLと同じく、振り付けをHTMLへ埋め込む。JSに数値を書かせない。
    See: MOTIONS
    """
    return json.dumps(MOTIONS, separators=(",", ":"), ensure_ascii=False)


def pose_json(hand: dict[str, float] | None = None) -> str:
    """姿勢と層をまとめて1行JSONで返す（HTMLへ差し込む用）。

    意図: ビルド時に文字列置換1回で済ませる。
    See: Pose.to_dict()
    """
    p = build(hand=hand)
    return json.dumps({"pose": p.to_dict(), "motions": MOTIONS},
                      separators=(",", ":"), ensure_ascii=False)


# ---- 骨長からの逆算（座面高を出すか、体の倍率を出すか） ----

MAX_SCALE = 0.04
"""体の倍率の許容。±4%を超えると身長正規化（1.62m）と矛盾して見える。"""

MAX_SEAT = 0.03
"""座面を動かす許容。椅子は部屋の備品なので±3cmまで。"""

MAX_SLIDE = 0.06
"""体を机へ寄せる許容。椅子の位置調整の範囲。"""

REF_BONES: dict[str, float] = {
    "thigh": 0.400,
    "shin": 0.429,
    "ankle": 0.076,
    "hipsToHip": 0.055,
    "torso": TORSO_LEN,
    "upperArm": UPPER_ARM,
    "foreArm": FORE_ARM,
}
"""基準体（1.62m）の骨長。足側は shin+ankle-hipsToHip = 0.45 = SEAT_Y に揃えてある。

意図: 骨長はモデルごとに違うので、実測値との比だけを見る。ここは「比の1.0」の定義。
See: fit_body()
"""


@dataclass
class FitResult:
    """骨長から出した「どう合わせるか」の答え。

    意図: 座面を動かすのか、体を拡大するのか、寄るのかを1つの結論に畳む。
        複数の対処を同時に出すと、現場で好き勝手に混ぜられる。
    See: fit_body()
    """

    scale: float
    seat_y: float
    body_z: float
    foot: float
    hand: float
    verdict: str
    scale_required: float
    seat_required: float
    reach_required: float
    reach_allowed: float


def fit_body(bones: dict[str, float] | None = None,
             seat_y: float = SEAT_Y,
             allow_seat: bool = True,
             hand: dict[str, float] | None = None) -> FitResult:
    """骨長から、足が床に着き手が天板に届く合わせ方を逆算する。

    意図: 座面0.45と天板0.748は焼いた部屋の寸法で、キャラごとに動かすと部屋が嘘になる。
        だから自由変数は「体の倍率」1つに絞り、脚の連鎖から要求値を出す。
        座面を動かせる場合だけ、倍率を基準に保ったまま座面を骨長へ寄せる。
    See: REF_BONES / checks()
    """
    b = {**REF_BONES, **(bones or {})}
    h = dict(hand or WORK_HAND)

    # 脚: 腿が水平なら股関節の高さ = 脛 + 足首。座面 + 股関節の座面からの高さ と一致させたい
    leg = b["shin"] + b["ankle"] - b["hipsToHip"]
    s_leg = seat_y / leg if leg > 1e-6 else 1.0
    s = min(1.0 + MAX_SCALE, max(1.0 - MAX_SCALE, s_leg))

    seat = seat_y
    seat_moved = False
    if abs(s_leg - 1.0) > MAX_SCALE and allow_seat:
        seat = min(seat_y + MAX_SEAT, max(seat_y - MAX_SEAT, leg * s))
        seat_moved = abs(seat - seat_y) > 1e-6

    foot = seat + s * (b["hipsToHip"] - b["shin"] - b["ankle"])

    # 腕: 肩の位置は座面から積む。手は天板の上で固定
    shoulder_y = seat + s * b["hipsToHip"] + s * b["torso"] * math.cos(LEAN) - 0.02
    torso_z = s * b["torso"] * math.sin(LEAN)
    body_z = BODY_Z
    dy = h["y"] - shoulder_y
    dz = abs(h["z"] - (body_z + torso_z))
    req = math.hypot(dy, dz)
    allow = s * (b["upperArm"] + b["foreArm"]) * 0.995
    slid = False
    if req > allow:
        dz_max = math.sqrt(max(0.0, allow * allow - dy * dy))
        slide = min(MAX_SLIDE, max(0.0, dz - dz_max))
        if slide > 0:
            body_z += slide
            slid = True
            dz = abs(h["z"] - (body_z + torso_z))
            req = math.hypot(dy, dz)

    hand_gap = max(0.0, req - allow)
    if hand_gap > 0.001:
        verdict = "unreachable"
    elif abs(foot) > 0.012:
        verdict = "floor"
    elif seat_moved:
        verdict = "seat"
    elif slid:
        verdict = "slide"
    else:
        verdict = "fit"

    return FitResult(
        scale=round(s, 4), seat_y=round(seat, 4), body_z=round(body_z, 4),
        foot=round(foot, 4), hand=round(hand_gap, 4), verdict=verdict,
        scale_required=round(s_leg, 4), seat_required=round(leg * 1.0, 4),
        reach_required=round(req, 4), reach_allowed=round(allow, 4),
    )


def fit_json() -> str:
    """シェルへ渡す逆算の入力。数値はここだけが持つ（JSに書かせない）。

    意図: 骨長は読み込み時にしか分からないので、実測値だけJSが入れ、式と基準は仕様側に置く。
    See: fit_body()
    """
    return json.dumps({
        "seatY": SEAT_Y,
        "deskTopY": DESK_TOP_Y,
        "bodyZ": BODY_Z,
        "lean": LEAN,
        "hand": WORK_HAND,
        "bones": REF_BONES,
        "maxScale": MAX_SCALE,
        "maxSeat": MAX_SEAT,
        "maxSlide": MAX_SLIDE,
        "allowSeat": True,
    }, separators=(",", ":"))
