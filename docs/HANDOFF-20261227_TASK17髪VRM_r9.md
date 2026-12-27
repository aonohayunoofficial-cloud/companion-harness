# HANDOFF 2026-12-27 TASK-17 髪 VRM（r9 の確認から）

## 1. 現在地
- 髪の形は H44、塗りは H46 で合格。サイドテールはなしに決定（ユーザー、2026-12-27）。
- 髪の骨、重み、揺れ、VRM 書き出しは r8 まで済み。r8 は首、色、揺れに問題なし。残りは耳の横の小さな段だけ。
- r9 の処理は最後まで通った。絵の確認はまだで、採用前。
- 次にすること: r9 の絵3枚と結果の txt を見て、採用するかを決める（§3）。

## 2. 作業の約束
- 実行は AgentUser の PowerShell に & { ... } のブロック全文を貼って Enter するだけ。ユーザーは手作業できない。
- 1回に添付してもらう絵は4枚まで。
- docs を書き換える時は、先に実物の添付を頼む。推測で書かない。
- 元ファイルは上書きしない。SHA256 で確かめてから使い、結果は results\ に BOM なし UTF-8 で残す。
- 合格した髪の形、塗り、編み込み、髪留めは動かさない。

## 3. r9 の判定
- 目的: 後ろから見た時に耳の横に出る段（幅約 2 mm、高さ約 9 mm）をなくす。髪の束1本の面と、その輪郭線の面を外した。
- 結果: A:\workspace\results\task17_rig9_20261227-235147.txt
- 絵: B:\outputs\3d\rig9_20261227-235147 の r9_trim.png（上段が外す前、下段が後）、r9_parts.png（首と耳の横の拡大）、r9_motion.png（全体と揺れ）
- コード: A:\HairDeck\_log\rig9_20261227-235147 の trim.html と cut.py
- 合格の条件: 段が消えている。外した跡に肌や背景の隙間が見えない。全体と揺れが r8 と同じ。
- GAP の max_skin_px は髪から肌に、max_bg_px は髪から背景に変わった画素の数。段を外せば 0 にはならないので、数だけで決めず絵で見る。
- 合格なら: r9 を採用版にし、コードを scripts\ に写し、STATUS、TASKS、HANDOFF を直してコミットする。
- 隙間が出たら: r9 は使わない。r8 から、面を外さずに内側へ寄せる方法に変える。

r9 の記録（結果の txt から自動で抜き出し）:

    ##### VIEW trim exit=0 png=True
    GAP {"pose":"rest","views":72,"views_changed":33,"max_changed_px":2032,"max_skin_px":1689,"max_bg_px":34}
    GAP {"pose":"tilt_a","views":72,"views_changed":25,"max_changed_px":1445,"max_skin_px":1387,"max_bg_px":0}
    GAP {"pose":"tilt_b","views":72,"views_changed":35,"max_changed_px":3808,"max_skin_px":1721,"max_bg_px":392}
    GAP {"pose":"nod","views":72,"views_changed":29,"max_changed_px":800,"max_skin_px":725,"max_bg_px":0}
    GAP {"pose":"turn","views":72,"views_changed":30,"max_changed_px":2041,"max_skin_px":1644,"max_bg_px":7}
    WORST {"col":1,"pose":"tilt_b","az":330,"el":-15,"changed":3808,"skin":543,"bg":0}
    WORST {"col":2,"pose":"tilt_b","az":0,"el":-15,"changed":2657,"skin":1,"bg":0}
    WORST {"col":3,"pose":"tilt_b","az":285,"el":10,"changed":2201,"skin":299,"bg":0}
    WORST {"col":4,"pose":"tilt_b","az":225,"el":10,"changed":1779,"skin":1721,"bg":0}
    ##### CUT exit=0
    CUT {"part": "Noel_Hair", "before": 68028, "after": 68023}
    CUT {"part": "Noel_HairLine", "before": 14343, "after": 14340}
    CUT ok
    R9 B:\outputs\3d\rig9_20261227-235147\noel_hair_r9.vrm size=16439812 sha256=FE7BACF591C266EAE10ED285A65DD2C2FFA394DD582898B34399D65A080E5E99
    ##### VIEW parts exit=0 png=True
    ##### VIEW motion exit=0 png=True
    source_unchanged=True

## 4. ファイル
- r8（今の最良）: B:\outputs\3d\rig8_20261227-234753\noel_hair_r8.vrm
  - SHA256: 2272D8E16507DD193F858221E077492110F43F3EBF46AE0A6CC097C565EA0B26
  - 直しのコード: A:\HairDeck\_log\rig8_20261227-234753\fix.py
- r7: B:\outputs\3d\rig7_20261227-233455\noel_hair_r7.vrm
  - SHA256: 521B0AA6F84756EC9870E9B82B57AD563F33BF21E28147D503DA00545F781E1C
  - 書き出しのコード: A:\HairDeck\_log\rig7_20261227-233455\rig7.py（SHA256 04A2EC69850A297D5FA71DDD9FBBA4AF74227BA8BDEBEAEE5E811F93638A2C5B）
- 揺れの設定: B:\outputs\3d\rig5_20261227-231844 の rig5.blend と spring.json。コードは A:\HairDeck\_log\rig5_20261227-231844\rig5.py
- 元の VRM: B:\outputs\3d\h2_20261221-231000\st50\noribbon\avatar_seed1001.vrm
  - SHA256: BB458842BE84301AE37B3E948F0BFA8C5150776F08B9025359BB51CAA667C09B
- 表示の確認: A:\HairDeck\_log\view1_20261227-234003 の view.py と view.html。three-vrm 3.7.0 と three 0.186.0 を Edge で動かす（部品の取得にネットが要る）
- 使わない: rig7_20261227-233200 の VRM（確認の途中で止まった版）
- 骨と VRM のコードはまだ scripts\ に写していない。上の _log と outputs のフォルダーは消さない。

## 5. 経緯
| 版 | 結果 |
|---|---|
| rig1 | 骨の列12本と重みを作った。静止の形は H46 のまま |
| rig2 | 重力 0 では、傾けても毛先が内巻きのまま残った |
| rig3 | 重力を入れて解消。うなじの灰色の四角は、体に残っていた髪色の面と分かった |
| rig4 | その面を肌にした。毛先の跳ねも収まった |
| rig5 | 肩の当たりと重力を27通り試して決めた。反対側へかしげた時に肩へ入る量は最大 9.5 mm から 6.9 mm |
| rig6 | 髪の頂点を約53万から約7.5万に減らした。重力で合格の形に落ち着くよう、内巻きを強めて保存する形にした |
| rig7 | VRM を書き出した。落ち着いた後の形の差は最大 0.0004 mm |
| rig8 | 首の赤黒いギザギザを消した。肌に変えたうなじの面62枚に、肌の輪郭線が付いていたのが原因 |

## 6. 注意
- 開いた直後は内巻きが強く、毛先が最大 34.9 mm 動いて合格の形に落ち着く。表示する側では、揺れを少し進めてから見せる。
- 揺れに対応しないソフトでは、内巻きが強いままになる。
- 今の VRM は 0.x。TASKS の決めは「最終の書き出しは VRM 1.0」なので、変換するか 0.x のまま使うかは未決。
- 許容した残り: うつむくと髪が顔に最大 3.7 mm、深くうつむくと最大 5.7 mm 入る。絵では目立たない。
- 斜めから見た鼻先の黒い線は、元の VRM にもある輪郭線。直さない。
- rig5 と rig7 の Blender の絵では髪の前側が紫に見えるが、VRM には出ない。原因は未特定。

## 7. r9 の後
1. VRM を 1.0 にするか決める。
2. コンパニオンの画面に VRM を表示する（TASK-17 のゴール）。
