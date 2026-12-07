# フリーVRM選定候補の比較表

- 文書ID: REF-VRM-001（参考資料。仕様書ではなく選定用の調査メモ）
- 版: 1.0（2026-12-02 調査）
- 用途: SPEC-CHAR-004 SPEC-UI-051「本線（フリー配布のVRM）」の選定候補リスト
- 注意: ライセンス条件は**各配布ページの表示が一次情報**。ダウンロード前に必ず当該ページで再確認し、INVENTORYに記録する

---

## 1. 比較表（選定候補）

| 候補 | ライセンス | 商用利用 | 改変 | クレジット表記 | ログイン | VRM形式 | ブレンドシェイプ | ポリゴン数の実測 | 開発・検証向き | 主な入手元 |
|---|---|---|---|---|---|---|---|---|---|---|
| **VRoid公式 AvatarSample** | CC0相当 | ✅ 可（個人・法人） | ✅ 可（再配布も可） | **不要** | pixiv ID必須 | **0.0 / 1.0 の両方が個別に配布**されている（キャラごとに2体。バージョンはアバター名末尾と画面右下で判別可） | ✅ VRoid Studio製の標準表情セット（瞬き・口パク・笑顔等）が定義済み | 数万ポリゴン級（VRoid標準。デスクトップ常駐に問題ない範囲。**取得後に正確な値をINVENTORYへ記録して追記する**） | ◎ ボーン構造が規格どおりで最も信頼性が高い | [VRoid Hub](https://hub.vroid.com/characters/2175138617022572467) |
| **Open Source Avatars**（ギャラリー） | 多くがCC0（個別表示あり。「CC0 (Assumed)」=未確認も混在） | ✅ CC0のものは可 | ✅ CC0のものは可 | 不要（CC0） | **不要** | VRM中心（一部FBX/Voxel） | モデルごとに差がある。**VRM Inspectorでダウンロード前に確認可能** | モデルごとに差がある。**VRM Inspectorのワイヤーフレーム表示で確認してから選ぶ** | ◎ 検証ツール（VRM Inspector）内蔵・API一括取得可 | [opensourceavatars.com](https://www.opensourceavatars.com/en/gallery) |
| **VTubeMe**（フリーVRM集） | CC BY 4.0 | ✅ 可（配信含む） | ✅ 可（要確認） | **要表記**（CC BY） | 不要 | VRM / glb | 個別ページの記載を確認（標準セットの有無はモデル差がある） | 個別ページ・Inspector で確認 | ○ | [vtubeme.com](https://vtubeme.com/free-vrm-avatars) |
| **VRoid Hub一般投稿**（例: 「Ao」モデル） | モデルごとに個別設定 | ✅ 可（個人・法人ともAllowの例あり） | ✅ 可（再配布もAllowの例あり） | 不要の例あり | VRoidアカウント | **1.0**（0.xのみ配布のモデルも多い） | VRoid Studio製なら標準セットあり。MMD系由来は差が大きい | VRoid製なら数万級。MMD由来は大きめのことも | △〜○ 1体ずつ規約確認が必要だが、**条件の明示が丁寧**なものが多い | [hub.vroid.com](https://hub.vroid.com/) |
| **ニコニ立体** | モデルごとに個別設定 | 個別確認 | 個別確認 | 個別確認 | ニコニコアカウント | VRM / FBX / MMD | MMD由来は表情定義がVRM標準とずれることがある（要確認） | MMD由来は大きめが多い（数十万になることも。要確認） | △（規約確認が前提） | [3d.nicovideo.jp](https://3d.nicovideo.jp/) |
| **BOOTH**（0円配布） | クリエイターごとに個別設定 | 個別確認 | 個別確認 | 個別確認 | 不要が多い | VRM中心 | 個別確認 | 個別確認 | △〜×（規約と品質の両方を1体ずつ確認） | [booth.pm](https://booth.pm/) |

**実測値の運用ルール**:
- 「ポリゴン数の実測」は、**ダウンロード後に three-vrm で読み込んで実測した値をINVENTORYに記録し、この表へ追記する**。配布ページの記載だけでは正確でないため
- 実測の方法: three-vrm で読み込み、`gltf.scene` 配下の全 `Mesh` の geometry index 数を合計する（run前に測定スクリプトを1回作る）
- ブレンドシェイプは `vrm.expressionMap`（または0.xの `blendShapeProxy`）の定義一覧で確認し、**瞬き（blink）・口パク（aa）・笑顔（joy）の3つが必須ライン**。無い候補は表情面の後作業が増えるので優先度を下げる
- 実測結果を反映したらこの表の版を上げる（v1.1 → 実測値入り）

---

## 2. 選定の推奨（プロジェクト方針との対応）

### 第一候補: VRoid公式 AvatarSample

- ライセンスが**最も明確（CC0相当）**で、商用・改変・再配布がすべて自由・クレジット不要
- **VRM 0.x と 1.0 の両方**がある → three-vrm（本プロジェクトの描画ライブラリ）との対応確認に使える
- 公式ツール（VRoid Studio）製なので、**Humanoidボーンが規格どおり**（SPEC-UI-052 の骨格統一要件を最初から満たす）
- 弱点: ダウンロードにpixiv IDログインが必要

### 第二候補: Open Source Avatars

- **ログイン不要で直接ダウンロード**できる。検証用途の手軽さで第一候補に次ぐ
- **VRM Inspector**（ブラウザ上でボーン・ワイヤーフレーム確認）内蔵 → SPEC-UI-052 の骨格チェックにそのまま使える
- `/api/avatars` エンドポイントでJSON一覧取得可 → エージェントがスクリプトで取得・フィルタリングしやすい
- 弱点: 「CC0 (Assumed)」=ライセンス未確認のモデルが混在する。**個別にライセンス表示を確認してCC0確定のものだけ使う**

### 第三候補: VTubeMe（CC BY 4.0）

- CC BYなので**クレジット表記が必須**になる点だけ注意（アプリのクレジット表示に組み込む必要がある）
- 商用利用・配信利用は可

### 避けるべきもの（検証用途では）

- 「VRChat向け」にしか利用規約が書かれていないモデルを他の用途に使うのは規約上グレー（[選定ガイド](https://zenn.dev/bunniesfield/articles/free-vrm-avatar-catalog)の指摘どおり）
- ライセンス表示のないBOOTHの0円配布は、規約確認の手間が割に合わないので当面外す

---

## 3. VRM 0.x / 1.0 の互換性メモ（選定時の注意）

| | VRM 0.x | VRM 1.0 |
|---|---|---|
| 前方向の定義 | -Z（カメラの逆） | +Z（カメラ向き） |
| 拡張の構成 | 単一のVRM拡張 | `VRMC_vrm` / `VRMC_materials_mtoon` / `VRMC_springBone` 等に分離 |
| T-pose要求 | 必須 | 緩和 |

- three-vrm は**両バージョンとも読める**が、挙動（特に前方向）が変わるため、アプリ側でどちらを前提にするか決めておく
- 本プロジェクトは three-vrm を使うので**両対応で実装し、テストは AvatarSample（0.xと1.0の両方）で確認**するのが安全

---

## 4. 選定時のチェックリスト（SPEC-UI-051/052 対応）

1. [ ] ライセンス表示の確認（商用・改変・再配布・クレジットの4項目）
2. [ ] VRM標準人間骨格に合致するか（hips/spine/head/upperArm…の命名が規格どおりか）→ VRM Inspector で確認可
3. [ ] ブレンドシェイプ（瞬き・口パク・笑顔など）の定義があるか
4. [ ] VRM 0.x か 1.0 か（両方試せるなら両方）
5. [ ] ポリゴン数がデスクトップ常駐で軽いか（目安: 数万ポリゴン級）
6. [ ] INVENTORY への記録（出典URL・ライセンス種別・取得日）

---

## 5. 出典

- [開発者のためのフリーVRMアバター活用ガイド（選定編）（Zenn）](https://zenn.dev/bunniesfield/articles/free-vrm-avatar-catalog)（2026-08-30）
- [VRoid Hub 公式サイト](https://hub.vroid.com/)
- [Open Source Avatars](https://www.opensourceavatars.com/en/gallery)
- [VTubeMe](https://vtubeme.com/free-vrm-avatars)
- [VRoid Hub「Ao」モデルページ（ライセンス条件表示の実例）](https://hub.vroid.com/characters/1343865280573958026/models/6992441880954207367)
