"""timescene — PCの時刻から部屋の光を決める

目的:
    背景を「夜」に固定しない。PCの時刻（SYSdata）を読み、窓の空・太陽/月の色・
    ランプの点き方・星の量・露出を連続的に変える。朝は白く、昼は平坦に、夕方は橙、
    夜は2光源（ランプと月）に落として落ち着かせる。

意図:
    時間帯を「画像を差し替える」で作ると、境界で絵が飛ぶ。ここでは光のパラメータだけを
    連続変化させる。部屋の形・家具・キャラは同じまま、光だけが動く。だから
    背景素材を生成し直す必要がなく、生成AIに頼る面積を減らせる。
    パレットはキーフレームとして1箇所に置き、HTML側は「補間済みの表」を受け取る。
    JSに色を二重定義すると必ずズレるため、補間はここだけで行う。

前提:
    - 時刻はローカル時刻。タイムゾーン変換は呼び出し側かSYSdataが済ませている
    - 秒は使わない（15分刻みの表で十分。光は緩やかにしか動かない）
    - キーフレーム間は線形補間。ガンマは掛けない（sRGB値として補間する）
    - 描画は行わない。値の決定と表の出力だけ

参照:
    SPEC-CHAR-004 v1.21 / SPEC-UI-086 / 082 / 068
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

PHASES: tuple[tuple[int, str], ...] = (
    (0, "late_night"),
    (270, "dawn"),
    (390, "morning"),
    (660, "day"),
    (960, "evening"),
    (1110, "night"),
    (1350, "late_night"),
)
"""境界（0時からの分）。4:30=夜明け / 6:30=朝 / 11:00=昼 / 16:00=夕方 / 18:30=夜 / 22:30=深夜。

深夜が両端にあるのは、0時をまたいで同じ状態に戻るため。表を環状に扱う根拠。
"""

PEAK_DAY_MINUTE = 780
"""最も明るい時刻（13:00）。太陽の強さの基準に使う。"""


@dataclass(frozen=True)
class Lighting:
    """部屋に当てる光の一式。色は 0..1 の sRGB。

    意図: 描画側が解釈する値を1つの型に閉じる。バラバラの引数だと、片方だけ
    更新されて「夜なのにランプが消えている」が起きる。
    See: sample() / sample_table()
    """

    phase: str
    sky_top: tuple[float, float, float]
    sky_bottom: tuple[float, float, float]
    sun_color: tuple[float, float, float]
    sun_intensity: float
    ambient_color: tuple[float, float, float]
    ambient_intensity: float
    lamp_intensity: float
    stars: float
    exposure: float
    wash: float
    """室内の材質を明るく持ち上げる倍率。夜=1.0、昼ほど大きい。

    意図: 壁・床の albedo は夜基準で暗い。光量だけ上げても紫が濃いままなので、
    材質側を持ち上げる係数を時間帯の関数として持つ。描画側は色を持たない。
    See: sample() / shell_v3.template.html の tintMats
    """
    warm: float
    """材質を暖白へ寄せる混ぜ率（0..1）。昼は紫みを抜き、夜は残す。"""
    vig: float
    """周辺減光（ビネット）の濃さ。昼は薄く、夜は濃い。"""
    ceiling: float
    """天井ライト（シーリング）の強さ。0で消灯、1で全点。

    意図: 18:30 は机のランプではなく部屋全体を照らす天井灯にする。ランプは 22:30 から。
    時間帯で光源そのものを切り替えるが、強度は補間して段差を作らない。
    See: KEYFRAMES / shell_v3.template.html の ceilingLight
    """

    def as_dict(self) -> dict[str, Any]:
        """HTMLへ渡す形（タプルは配列のまま）。

        意図: dataclassのままではJSONにできないため、境界をここ1箇所に閉じる。
        See: sample_table()
        """
        out = asdict(self)
        for key in ("sky_top", "sky_bottom", "sun_color", "ambient_color"):
            out[key] = list(getattr(self, key))
        return out


def _kf(minute: int, phase: str, top: str, bottom: str, sun: str, sun_i: float,
        amb: str, amb_i: float, lamp: float, stars: float, exposure: float,
    wash: float = 1.0, warm: float = 0.0, vig: float = 0.42,
    ceiling: float = 0.0) -> dict[str, Any]:
    """キーフレームを1件作る。色は16進文字列で書けるようにしておく（読みやすさ優先）。

    意図: パレットを表として読み下せる形に保つ。数値の羅列より16進の方が
    「夕方の橙」を直せるときに迷わない。
    See: KEYFRAMES
    """
    def rgb(h: str) -> tuple[float, float, float]:
        """16進表記を0..1のRGBへ。

        意図: パレットを16進で書けるようにし、直すときに色が読めるようにする。
        See: _kf()
        """
        h = h.lstrip("#")
        return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255)

    return {
        "minute": minute,
        "phase": phase,
        "sky_top": rgb(top),
        "sky_bottom": rgb(bottom),
        "sun_color": rgb(sun),
        "sun_intensity": sun_i,
        "ambient_color": rgb(amb),
        "ambient_intensity": amb_i,
        "lamp_intensity": lamp,
        "stars": stars,
        "exposure": exposure,
        "wash": wash,
        "warm": warm,
        "vig": vig,
        "ceiling": ceiling,
    }


KEYFRAMES: tuple[dict[str, Any], ...] = (
    _kf(0,    "late_night", "#0B1226", "#182240", "#6E8FD6", 0.24, "#4A5480", 0.62, 1.80, 1.00, 1.10, 0.62, 0.00, 0.42, 0.00),
    _kf(270,  "dawn",       "#2A3358", "#E8A67C", "#FFB07A", 0.95, "#4A4A6E", 0.85, 0.75, 0.20, 1.00, 1.16, 0.10, 0.36, 0.00),
    _kf(390,  "morning",    "#8AB8D8", "#E0C9AC", "#FFCC96", 2.20, "#C6D2DE", 1.40, 0.00, 0.00, 1.14, 1.26, 0.20, 0.30, 0.00),
    _kf(660,  "day",        "#6B9EBD", "#C0D2E0", "#FFEACC", 2.60, "#D2DDE6", 1.34, 0.00, 0.00, 1.09, 1.04, 0.28, 0.24, 0.00),
    _kf(960,  "evening",    "#7FA6C8", "#F2C79A", "#FFC98A", 1.85, "#B8BDCB", 1.25, 0.20, 0.00, 1.14, 1.24, 0.14, 0.34, 0.30),
    _kf(1110, "night",      "#1A2246", "#3A2C50", "#FFB070", 0.62, "#4C5578", 0.95, 0.00, 0.50, 1.00, 1.02, 0.02, 0.34, 1.00),
    _kf(1350, "late_night", "#0B1226", "#182240", "#6E8FD6", 0.24, "#4A5480", 0.62, 1.80, 1.00, 1.10, 0.62, 0.00, 0.42, 0.00),
    _kf(1440, "late_night", "#0B1226", "#182240", "#6E8FD6", 0.24, "#4A5480", 0.62, 1.80, 1.00, 1.10, 0.62, 0.00, 0.42, 0.00),
)
"""24時間ぶんのキーフレーム（末尾1440は0時と同じ値＝環状の閉じ）。"""


def phase_at(minute: int) -> str:
    """その分が属する時間帯名。境界は「以上」で次の帯に入る。

    意図: HUDの表示と音声の挨拶を切り替える単位を、色の補間とは独立に持つ。
    See: PHASES
    """
    m = int(minute) % 1440
    name = PHASES[0][1]
    for start, label in PHASES:
        if m >= start:
            name = label
    return name


def _lerp(a: float, b: float, t: float) -> float:
    """0..1の位置tで2値を混ぜる。See sample()."""
    return a + (b - a) * t


def _mix_rgb(a: tuple[float, float, float], b: tuple[float, float, float], t: float):
    """2色をsRGBのまま混ぜる。意図: ガンマを掛けると夜の青が濁るため、そのまま混ぜる。See sample()."""
    return (_lerp(a[0], b[0], t), _lerp(a[1], b[1], t), _lerp(a[2], b[2], t))


def sample(minute: float) -> Lighting:
    """任意の時刻（分）での光。キーフレーム間を線形補間する。

    意図: 境界で絵が飛ばないこと。これが「時間帯ごとに画像を差し替える」との差。
    See: KEYFRAMES
    """
    m = float(minute) % 1440
    lo = KEYFRAMES[0]
    hi = KEYFRAMES[-1]
    for i in range(len(KEYFRAMES) - 1):
        if KEYFRAMES[i]["minute"] <= m <= KEYFRAMES[i + 1]["minute"]:
            lo, hi = KEYFRAMES[i], KEYFRAMES[i + 1]
            break
    span = hi["minute"] - lo["minute"]
    t = 0.0 if span <= 0 else (m - lo["minute"]) / span
    phase = phase_at(int(m))
    return Lighting(
        phase=phase,
        sky_top=_mix_rgb(lo["sky_top"], hi["sky_top"], t),
        sky_bottom=_mix_rgb(lo["sky_bottom"], hi["sky_bottom"], t),
        sun_color=_mix_rgb(lo["sun_color"], hi["sun_color"], t),
        sun_intensity=round(_lerp(lo["sun_intensity"], hi["sun_intensity"], t), 4),
        ambient_color=_mix_rgb(lo["ambient_color"], hi["ambient_color"], t),
        ambient_intensity=round(_lerp(lo["ambient_intensity"], hi["ambient_intensity"], t), 4),
        lamp_intensity=_gate_lamp(round(_lerp(lo["lamp_intensity"], hi["lamp_intensity"], t), 4), m),
        stars=round(_lerp(lo["stars"], hi["stars"], t), 4),
        exposure=round(_lerp(lo["exposure"], hi["exposure"], t), 4),
        wash=round(_lerp(lo["wash"], hi["wash"], t), 4),
        warm=round(_lerp(lo["warm"], hi["warm"], t), 4),
        vig=round(_lerp(lo["vig"], hi["vig"], t), 4),
        ceiling=_gate_ceiling(round(_lerp(lo["ceiling"], hi["ceiling"], t), 4), m),
    )


def _gate_lamp(value: float, minute: float) -> float:
    """昼のランプ消灯（SPEC-UI-086）を補間の上に重ねる。

    意図: キーフレームを 11:00=0 / 16:00=0.20 と置くと、その間を線形補間して
    13:00 に 0.08 が湧く。「補間する」と「昼は消灯」が構造的に衝突していた。
    11:00〜14:30 を 0 にし、14:30〜16:00 で夕方の値へ戻して段差を作らない。
    See: sample() / SPEC-UI-086
    """
    if 660 <= minute <= 870:
        return 0.0
    if 870 < minute < 960:
        return round(value * (minute - 870) / 90.0, 4)
    return value

def _gate_ceiling(value: float, minute: float) -> float:
    """昼に天井灯を点けない（SPEC-UI-086 の「昼は消灯」を天井灯にも適用）。

    意図: 16:00=0.30 / 18:30=1.00 の線形補間だと 13:00 に 0.12 が湧き、
    「昼なのに天井灯が点いている」状態になる。15:00 から 16:00 で滑らかに点ける。
    See: sample() / _gate_lamp()
    """
    if minute <= 900:
        return 0.0
    if minute < 960:
        return round(value * (minute - 900) / 60.0, 4)
    return value

def from_sysdata(payload: dict[str, Any] | None) -> datetime:
    """SYSdata からローカル時刻を取り出す。

    想定する形（どれか1つでよい）:
        {"local_time": "2026-12-04T23:10:00+09:00"}
        {"local_time": "2026-12-04T23:10:00"}
        {"hour": 23, "minute": 10}
        時刻が読めない／欠けている → 呼び出し側の時計（datetime.now()）を使う。

    意図: SYSdataの形が変わってもアプリを止めない。読めなければ端末時計に落ちる。
    落ちたことは隠さず、HUDの出所表示（SYSdata / 端末時計）で分かるようにする。
    See: lighting_now()
    """
    if not payload:
        return datetime.now()
    raw = payload.get("local_time")
    if isinstance(raw, str) and raw:
        try:
            return datetime.fromisoformat(raw)
        except ValueError:
            return datetime.now()
    hour = payload.get("hour")
    minute = payload.get("minute", 0)
    if isinstance(hour, int) and 0 <= hour <= 23:
        try:
            minute = int(minute)
        except (TypeError, ValueError):
            minute = 0
        now = datetime.now()
        return now.replace(hour=hour, minute=max(0, min(59, minute)), second=0, microsecond=0)
    return datetime.now()


def lighting_now(payload: dict[str, Any] | None = None) -> Lighting:
    """SYSdata → いまの光。

    意図: 呼び出し側がペイロードをそのまま渡せる入口を1つにする。
    See: from_sysdata() / sample()
    """
    dt = from_sysdata(payload)
    return sample(dt.hour * 60 + dt.minute)


def sample_table(step_minutes: int = 15) -> dict[str, Any]:
    """HTMLへ埋め込む補間済みの表。JS側は補間せず、隣り合う2点の線形補間だけ行う。

    こうするとパレットの正は常にこのファイル1箇所になる。See SPEC-UI-086.

    意図: JSに色を二重定義しない。絵の色を直すときはPythonだけ直せばよい。
    See: table_json()
    """
    if step_minutes <= 0 or 1440 % step_minutes:
        raise ValueError("step_minutes は1440の約数であること")
    rows = []
    for i in range(0, 1440 + 1, step_minutes):
        l = sample(i)
        rows.append({
            "t": i,
            "phase": l.phase,
            "skyTop": [round(v, 4) for v in l.sky_top],
            "skyBottom": [round(v, 4) for v in l.sky_bottom],
            "sunColor": [round(v, 4) for v in l.sun_color],
            "sunIntensity": l.sun_intensity,
            "ambientColor": [round(v, 4) for v in l.ambient_color],
            "ambientIntensity": l.ambient_intensity,
            "lampIntensity": l.lamp_intensity,
            "stars": l.stars,
            "exposure": l.exposure,
        })
    return {"step": step_minutes, "rows": rows}


def table_json(step_minutes: int = 15) -> str:
    """表を1行JSONへ。HTMLの <script type="application/json"> に差し込む。

    意図: HTML生成時に文字列置換1回で済ませ、ビルド手順を増やさない。
    See: sample_table()
    """
    return json.dumps(sample_table(step_minutes), separators=(",", ":"))


PHASE_LABELS = {
    "dawn": "夜明け",
    "morning": "朝",
    "day": "昼",
    "evening": "夕方",
    "night": "夜",
    "late_night": "深夜",
}
"""HUDに出す日本語名。"""
