"""room_layout — 家具の配置を「後から編集できる」データにする

目的:
    部屋の家具・小物・壁の飾りを、コードに直書きせず配置データとして持つ。
    シェル起動時にこのデータを読み、編集画面で動かし、書き戻せるようにする。

意図:
    配置をコードで組むと、位置を1cm直すのに再ビルドが要る。生成AIが作った小物を
    差し込むたびに座標を書き換えるのも同じ。だから「物の一覧＋位置」だけを
    JSONにし、描画側はそれを適用するだけにする。位置の正はここ1箇所。
    ただし机の高さ（0.72m）と座面（0.45m）は構造なので、家具ではなく骨側の定数。
    家具を動かしても机の高さは変わらない。ここを混ぜると当たり判定が全部ずれる。

前提:
    - 座標は three.js と同じ（Y上、Z手前）。机の天板は y=0.748
    - 単位はメートル。回転はY軸まわりのラジアン
    - 描画は行わない。可動域の判定と保存だけ
    - 使わない物は visible=False で残す（消すと元に戻せない）

参照:
    SPEC-CHAR-004 v1.22 / SPEC-UI-082 / 088 / IMPL-UI-087
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

SEAT_Y = 0.45
"""座面の高さ。構造（SPEC-UI-087）。椅子メッシュはこの値を読み、体の逆算結果に追従する。"""

SEAT_RANGE = (0.34, 0.56)
"""椅子の高さの可動域。椅子は昇降できて当たり前の備品なので、家具側で吸収してよい。"""

DESK_TOP_Y = 0.748
"""机の天板の高さ。構造なので家具配置では動かせない（机そのものはスロット room.desk）。"""

SURFACES: dict[str, dict[str, Any]] = {
    "desk": {"y": DESK_TOP_Y, "x": (-1.35, 1.35), "z": (-0.48, 0.42)},
    "floor": {"y": 0.012, "x": (-4.30, 4.30), "z": (-2.30, 2.60)},
    "wall": {"y": None, "x": (-4.30, 4.30), "z": (-2.39, -2.39), "y_range": (0.90, 3.00)},
}
"""置ける面ごとの可動域。wall は z 固定・y 自由（y_range 内）。"""

CAMERA_CORRIDOR = {"z_min": -1.30, "half_width": 0.75}
"""カメラとキャラの間の通路。ここに物を置くと人物が隠れるので床置きを禁止する。"""

FALLBACK_ASSET = "procedural"
"""asset にこれが入っていたら手続き生成へ戻す（生成物を外す操作の逃げ道）。"""

FLAT_KINDS = frozenset({"rug"})
"""床に敷くだけの物。高さが無いので人物を隠さない（通路判定から除く）。"""

MIN_SEPARATION_M = 0.16
"""机の上で物同士が重ならない最小距離。"""

SCALE_RANGE = (0.70, 1.45)

DEFAULT_ROWS: tuple[dict[str, Any], ...] = (
    {"id": "lamp", "surface": "desk", "kind": "lamp", "x": -1.22, "z": -0.42, "ry": 0.18, "scale": 1.0},
    {"id": "books", "surface": "desk", "kind": "books", "x": -0.95, "z": -0.30, "ry": 0.42, "scale": 1.0},
    {"id": "mug", "surface": "desk", "kind": "mug", "x": -0.55, "z": 0.28, "ry": 0.0, "scale": 1.0},
    {"id": "laptop", "surface": "desk", "kind": "laptop", "x": 0.34, "z": -0.30, "ry": -0.24, "scale": 1.0},
    {"id": "rug", "surface": "floor", "kind": "rug", "x": 0.55, "z": 0.15, "ry": 0.10, "scale": 1.0},
    {"id": "plant", "surface": "floor", "kind": "plant", "x": -2.35, "z": 1.55, "ry": 0.0, "scale": 1.25},
    {"id": "clock", "surface": "wall", "kind": "clock", "x": 2.55, "y": 2.50, "z": -2.39, "ry": 0.0, "scale": 1.0},
    {"id": "poster_a", "surface": "wall", "kind": "poster", "x": -1.05, "y": 1.66, "z": -2.39, "ry": 0.0, "scale": 1.0},
    {"id": "poster_b", "surface": "wall", "kind": "poster", "x": -0.45, "y": 1.48, "z": -2.39, "ry": 0.0, "scale": 1.0},
    {"id": "shelf", "surface": "wall", "kind": "shelf", "x": -3.55, "y": 2.20, "z": -2.39, "ry": 0.0, "scale": 1.0},
    {"id": "chair", "surface": "floor", "kind": "chair", "x": 0.0, "z": -1.02, "ry": 0.0, "scale": 1.0,
     "structural": True, "seat_role": "seat", "seat_y": SEAT_Y},
)
"""初期配置。ここを直せば全員の初期部屋が変わる。

意図: 左手前に背の高い植物、机上は左半分に固め、右半分を空ける。
    左右対称を崩すのは「家具の大小の差」で奥行きを読ませるため（SPEC-UI-089 / 090）。
    座標を動かすだけで画角は変えないので、可動域・カメラ経路の検証はそのまま効く。
See: SURFACES / IMPL-UI-089B 案A
"""


@dataclass
class Violation:
    """置けない理由。編集画面では赤枠と1行の理由として出す。

    意図: 「置けない」を例外にしない。全部集めて返す方が、編集画面で直しやすい。
    See: Layout.violations()
    """

    code: str
    item_id: str
    message: str


@dataclass
class Layout:
    """家具の一式。追加・移動・回転・非表示と、保存/読込を持つ。

    意図: 編集操作をすべてこの型に通す。JS側も同じ制約表（bounds）を受け取るので、
    画面で動かした結果とPythonの検証が食い違わない。
    See: DEFAULT_ROWS / SURFACES
    """

    rows: list[dict[str, Any]] = field(default_factory=lambda: [dict(r) for r in DEFAULT_ROWS])
    backdrop: str | None = None
    """背景ベイク（equirect 2:1）。無ければ手続きの壁・床で描く。"""

    def get(self, item_id: str) -> dict[str, Any]:
        """id で1件引く。無ければ KeyError（黙って作らない）。

        意図: 存在しないidへの操作を握り潰すと、編集したつもりで何も変わらない。
        See: rows
        """
        for r in self.rows:
            if r["id"] == item_id:
                return r
        raise KeyError(item_id)

    def ids(self) -> list[str]:
        """並び順のままidを返す。

        意図: 編集画面の一覧順をJSONの並びで固定し、保存のたびに順が入れ替わらないようにする。
        See: rows
        """
        return [r["id"] for r in self.rows]

    def move(self, item_id: str, x: float | None = None, z: float | None = None,
             y: float | None = None) -> dict[str, Any]:
        """位置を変える。面の可動域へ丸める（はみ出したまま保存しない）。

        意図: ドラッグ中は境界を越える。越えた瞬間に止めるのではなく、
        保存時に丸める方が操作感が良い。
        See: clamp()
        """
        row = self.get(item_id)
        spec = SURFACES[row["surface"]]
        if x is not None:
            row["x"] = clamp(float(x), *spec["x"])
        if z is not None:
            row["z"] = clamp(float(z), *spec["z"])
        if y is not None and spec.get("y_range"):
            row["y"] = clamp(float(y), *spec["y_range"])
        return row

    def rotate(self, item_id: str, ry: float) -> dict[str, Any]:
        """Y軸回転を設定（-π..πに正規化）。

        意図: 何度も回す操作で値が増え続けると保存JSONが読めなくなる。
        See: normalize_angle()
        """
        row = self.get(item_id)
        row["ry"] = round(normalize_angle(float(ry)), 3)
        return row

    def rescale(self, item_id: str, scale: float) -> dict[str, Any]:
        """大きさを変える。SCALE_RANGE へ丸める。

        意図: 拡大しすぎた家具は机を突き抜ける。範囲外はその場で止める。
        See: SCALE_RANGE
        """
        row = self.get(item_id)
        row["scale"] = round(clamp(float(scale), *SCALE_RANGE), 3)
        return row

    def remove(self, item_id: str) -> dict[str, Any]:
        """消さずに隠す。

        意図: 消すと戻せない。生成AIの差し替えで前の版に戻せることが大事。
        See: restore()
        """
        row = self.get(item_id)
        row["visible"] = False
        return row

    def restore(self, item_id: str) -> dict[str, Any]:
        """隠した物を戻す。

        意図: 差し替えを試して気が変わったとき、前の配置へ1操作で戻せるようにする。
        See: remove()
        """
        row = self.get(item_id)
        row["visible"] = True
        return row

    def violations(self) -> list[Violation]:
        """置けない状態を全部返す。空なら可。

        意図: 1つ見つけて止めるのではなく全部返す。編集画面で赤い物をまとめて直せる。
        See: SURFACES / CAMERA_CORRIDOR / MIN_SEPARATION_M
        """
        out: list[Violation] = []
        desk = [r for r in self.rows if r["surface"] == "desk" and r.get("visible", True)]
        for r in self.rows:
            if not r.get("visible", True):
                continue
            spec = SURFACES.get(r["surface"])
            if spec is None:
                out.append(Violation("unknown_surface", r["id"], f"面 '{r['surface']}' が無い"))
                continue
            if not spec["x"][0] <= r["x"] <= spec["x"][1]:
                out.append(Violation("out_of_bounds", r["id"], "左右にはみ出している"))
            if not spec["z"][0] <= r["z"] <= spec["z"][1]:
                out.append(Violation("out_of_bounds", r["id"], "奥行きがはみ出している"))
            if r["surface"] == "wall":
                lo, hi = spec["y_range"]
                if not lo <= r.get("y", 0) <= hi:
                    out.append(Violation("out_of_bounds", r["id"], "壁の高さが範囲外"))
            if r.get("seat_role") == "seat":
                if not SEAT_RANGE[0] <= r.get("seat_y", SEAT_Y) <= SEAT_RANGE[1]:
                    out.append(Violation("seat_out_of_range", r["id"], "座面の高さが昇降範囲外"))
            if r.get("structural"):
                continue
            if r["surface"] == "floor" and r["kind"] not in FLAT_KINDS \
                    and r["z"] > CAMERA_CORRIDOR["z_min"] \
                    and abs(r["x"]) < CAMERA_CORRIDOR["half_width"]:
                out.append(Violation("blocks_view", r["id"], "人物の前を塞いでいる"))
            if not SCALE_RANGE[0] <= r.get("scale", 1.0) <= SCALE_RANGE[1]:
                out.append(Violation("bad_scale", r["id"], "大きさが範囲外"))
        for i, a in enumerate(desk):
            for b in desk[i + 1:]:
                d = ((a["x"] - b["x"]) ** 2 + (a["z"] - b["z"]) ** 2) ** 0.5
                if d < MIN_SEPARATION_M:
                    out.append(Violation("overlap", a["id"], f"{b['id']} と近すぎる"))
        return out

    def seat_row(self) -> dict[str, Any]:
        """座面の行を返す（無ければ KeyError）。

        意図: 「どの行が座面か」を id 文字列で探し回らせない。1箇所で決める。
        See: DEFAULT_ROWS / set_seat()
        """
        for r in self.rows:
            if r.get("seat_role") == "seat":
                return r
        raise KeyError("seat")

    def set_seat(self, y: float) -> dict[str, Any]:
        """椅子の座面高を変える（SEAT_RANGE へ丸める）。

        意図: 骨長から出た座面高を椅子メッシュが読む受け口。体だけ動いて椅子が置き去りに
            なると、宙に浮いた姿勢に見える。丸めるのは昇降範囲を超えた値を保存しないため。
        See: seat_row() / pose.fit_body()
        """
        row = self.seat_row()
        row["seat_y"] = round(clamp(float(y), *SEAT_RANGE), 4)
        return row

    def set_asset(self, item_id: str, asset: str | None) -> dict[str, Any]:
        """生成物のファイルを紐付ける（None で手続き生成へ戻す）。

        意図: 生成物が来ても来なくても画面は成立させる。紐付けは配置側の1フィールドだけ。
        See: assets()
        """
        row = self.get(item_id)
        if asset in (None, "", FALLBACK_ASSET):
            row.pop("asset", None)
        else:
            row["asset"] = str(asset)
        return row

    def set_backdrop(self, asset: str | None) -> None:
        """背景ベイクを紐付ける（None で手続きの部屋へ戻す）。

        意図: 背景は家具と違い「部屋そのもの」なので、行ではなく1つの属性に持つ。
        See: assets()
        """
        self.backdrop = None if asset in (None, "", FALLBACK_ASSET) else str(asset)

    def assets(self) -> dict[str, str]:
        """描画側へ渡す「id → アセットURL」の表。空なら従来どおり手続き生成。

        意図: シェルはこの表を見てローダーを呼ぶ。表が空でも壊れない。
        See: set_asset()
        """
        out = {r["id"]: r["asset"] for r in self.rows
               if r.get("asset") and r.get("visible", True)}
        if self.backdrop:
            out["room.backdrop"] = self.backdrop
        return out

    def to_dict(self) -> dict[str, Any]:
        """描画側へ渡す形。可動域と面の高さを同梱する（JSに制約を二重定義しない）。

        意図: 編集画面のドラッグ制限を、Pythonと同じ表から作る。
        See: SURFACES
        """
        surface_out = {}
        for name, spec in SURFACES.items():
            surface_out[name] = {
                "x": list(spec["x"]),
                "z": list(spec["z"]),
                "y": spec["y"],
                "yRange": list(spec["y_range"]) if spec.get("y_range") else None,
            }
        return {
            "deskTopY": DESK_TOP_Y,
            "minSeparation": MIN_SEPARATION_M,
            "scaleRange": list(SCALE_RANGE),
            "corridor": CAMERA_CORRIDOR,
            "surfaces": surface_out,
            "rows": [dict(r) for r in self.rows],
            "assets": self.assets(),
            "backdrop": self.backdrop,
        }

    def to_json(self) -> str:
        """1行JSON。HTMLの <script type="application/json"> に差し込む。

        意図: 生成時に文字列置換1回で済ませ、ビルド手順を増やさない。
        See: to_dict()
        """
        return json.dumps(self.to_dict(), separators=(",", ":"), ensure_ascii=False)

    @classmethod
    def from_json(cls, raw: str) -> "Layout":
        """編集画面から書き戻されたJSONを読む。欠けた項目は初期値で埋める。

        意図: 手で編集したJSONが少し欠けていても部屋を壊さない。
        See: DEFAULT_ROWS
        """
        data = json.loads(raw)
        rows = data["rows"] if isinstance(data, dict) else data
        base = {r["id"]: dict(r) for r in DEFAULT_ROWS}
        out = []
        for r in rows:
            merged = base.get(r["id"], {"surface": "desk", "kind": "mug", "x": 0.0, "z": 0.0})
            merged.update({k: v for k, v in r.items() if v is not None})
            out.append(merged)
        return cls(rows=out, backdrop=(data.get("backdrop") if isinstance(data, dict) else None))


def clamp(v: float, lo: float, hi: float) -> float:
    """範囲へ丸める。

    意図: ドラッグ中の値をそのまま保存すると、次回起動で壁の外に物がある。
    See: Layout.move()
    """
    return max(lo, min(hi, v))


def normalize_angle(a: float) -> float:
    """角度を -π..π に畳む。

    意図: 10回回しても値が増え続けないようにする。
    See: Layout.rotate()
    """
    import math

    while a > math.pi:
        a -= 2 * math.pi
    while a < -math.pi:
        a += 2 * math.pi
    return a


def surface_y(row: dict[str, Any]) -> float:
    """その物の接地Y。wall だけは配置の y を使う。

    意図: 机の上の物のYを毎回書くと、机の高さを直したとき全部ズレる。
    See: SURFACES
    """
    spec = SURFACES[row["surface"]]
    return spec["y"] if spec["y"] is not None else float(row.get("y", 1.5))


def default_layout() -> Layout:
    """初期配置の複製を返す（共有状態を壊さない）。

    意図: テストや起動のたびに同じ部屋から始める。前回の編集はファイル側に残す。
    See: DEFAULT_ROWS
    """
    return Layout()


def save(layout: Layout, path: str | Path) -> None:
    """`.part` に書いてから置換。途中で落ちても壊れたJSONを残さない。

    意図: 配置は毎回上書きされる。書き込み中に落ちると部屋が消える。
    See: Layout.to_json()
    """
    p = Path(path)
    tmp = p.with_suffix(p.suffix + ".part")
    tmp.write_text(layout.to_json(), encoding="utf-8")
    tmp.replace(p)


def load(path: str | Path) -> Layout:
    """保存済み配置を読む。無ければ初期配置。

    意図: 初回起動でファイルが無いのは異常ではない。空の部屋を出さない。
    See: save()
    """
    p = Path(path)
    if not p.exists():
        return default_layout()
    return Layout.from_json(p.read_text(encoding="utf-8"))


def seat_json() -> str:
    """椅子の座面高をシェルへ渡す。

    意図: 高さの正は1箇所。JSはこの値と体の逆算結果だけを見て、自分で0.45を書かない。
    See: Layout.set_seat() / pose.fit_body()
    """
    return json.dumps({
        "y": SEAT_Y,
        "range": list(SEAT_RANGE),
        "item": "chair",
    }, separators=(",", ":"))
