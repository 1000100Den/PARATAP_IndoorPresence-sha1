# PARATAP_IndoorPresence

**検証コマンド**　リポジトリ直下で `python -m pytest -q`

合格は、[正本 §6](docs/brief.md) の S1〜S7 を下記の合成条件で満たし、同じシードで状態列と指標が一致することを示す。実無線のマルチパス・人体遮蔽・実環境の精度や全報告周期での遅延は保証しない。実機・外部サービス・通信は不要。

Python 3.12.14、標準ライブラリと pytest 9.2.0 で検証。想定環境は 2 vCPU、メモリ 8 GiB、ディスク 8 GiB。オフラインでコマンド全体は実測約0.64秒。

## 使い方

```python
from presence.estimator import Config, estimate
from presence.scenarios import CASES
from presence.simulation import trace

data = trace(CASES["S2"], seed=7)
states = estimate(((t, rssi) for t, label, rssi in data), Config(margin=5))
events = [(s.time, s.event, s.room) for s in states if s.event]
# [(0, 'initial', 'A'), (76, 'switch', 'B')]
```

1室1ノードで、キーは部屋ID。入力は単調増加する秒と較正済みRSSIの辞書。無受信中も空辞書で評価し、閾値に達した最初の評価で遷移する。受信前は unknown。初回は即決し、同点ならID昇順。各状態に時刻・部屋・状態名・上位2室の差（dB、比較不能なら None）・イベントを返す。初回・復帰は切替に数えない。

## 設定

出典は [ブリーフ §4](docs/brief.md) が引用する設計レポート §3.3。以下を `Config` の引数で変更できる。

|引数|既定値と意味|
|---|---|
|window / alpha|直近5件（開始時は取得分）の中央値から RSSI EMA 0.3|
|speed|前回採用値から距離変化が3 m/sを超える受信値を平滑化前に除外|
|margin|平滑化RSSI最大の部屋が現行を5 dB以上上回る（推奨4〜6の中点）|
|confirmations / duration|同じ挑戦側が連続3回かつ10秒以上優勢。採用した新着値で確認を進める|
|dwell|切替後15秒は次の切替を保留。確認は並行し、away は制限しない|
|stale / away|全無受信30秒で最終室を保持して stale、120秒で部屋を消去して away を1回発行。個別ノードも30秒で失効|
|model|推定器と生成器にそれぞれ `Model(reference=-59, exponent=2)` を指定可能|

生成式は RSSI = reference − 10 × exponent × log₁₀(距離m)。1 m基準の −59 dBm は合成用の代表値、指数2は自由空間の逆二乗則を基準にするため。距離下限は0.1 m。推定時は速度ゲートだけに逆変換を使い、部屋順位とマージンは較正済みRSSIで統一する。

## 合成条件と指標

[シナリオ定義](presence/scenarios.py) の `Scenario` で nodes（抽象2次元座標、m）、path（正解ラベル・位置・秒数の区間列）、interval（秒）、noise（独立ガウス雑音の標準偏差、既定1 dB）、model、offsets（ノード別dB）、outages（開始含む・終了除く）、spikes（時刻とノード別の加算dB）を変更する。A・Bのノード間は8 m。シードは7、13、29、43、61。

|ケース|周期|目的|
|---|---|---|
|S1|5秒|Aで600秒静止しノイズによる誤切替を検出|
|S2|1秒|60秒時点でAからBへ位置を段階的に変更し追随を確認|
|S3|2秒|境界を4秒だけ越えて戻り、短時間の移動を無視できるか確認|
|S4|3秒|境界のA側5 cmで600秒静止、雑音3 dBで順位が揺れる条件を評価|
|S5|1秒|60〜209秒は全欠測、210秒にBで復帰|
|S6|4秒|Bに+30 dB、別時刻にAに−30 dBの単発異常|
|S7|S1・S2と同じ|逆符号の較正誤差を両方向で各1 dB刻み、最初の不合格まで最大10 dB探索|

テスト中に切替数・遅延秒・誤判定率%の平均/最大を表示する。全シードを個別に判定し、平均で失敗を相殺しない。遅延はS2系の正解入室から切替まで。誤判定率は全評価中の正解ラベルとの不一致割合で、S5の保持期間も含む。S4の差は全評価の5・50・95パーセンタイル。S7の上限はこの離散探索での連続合格範囲に限る。
