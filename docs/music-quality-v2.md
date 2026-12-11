# 5AM STUDIO 音楽品質 Ver.2

Fabric の `improve_prompt` の段階分解と体系的な評価を、作曲・同一 MIDI の比較・音響検査・所有者の長尺確認に適用した。初回の旧版では、伴奏がおおむね MIDI ベロシティ43、主旋律は67前後からさらに加算され、音域とモチーフも頻繁に変わっていた。Ver.2 は機能和声ごとの8小節、最小移動の和音配置、フレーズ内の反復と変奏を使い、独立した旋律をBだけに限定する。補助音色は使わず、単一のアコースティックピアノで演奏する。 [Fabric improve_prompt](https://github.com/danielmiessler/Fabric/blob/main/data/patterns/improve_prompt/system.md)

| 方式 | 編成 |
| --- | --- |
| A | 旋律なし。分散和音を中心に音数を抑える。 |
| B | 少数の上声を離して置く。和音の構成音と5半音以内の移動を使う。 |
| C | オリジナルのスロージャズ。ii–V–I、7th・6th、短いずれを使うソロピアノ。 |

同一方式の2種類には同一 MIDI を使う。比較前に30分以上の楽譜生成も複数シードで確認する。楽譜検査はテンポ、音域、タイミング、密度、音の重複、上声の狭い不協和、強弱、声部の移動、終止、フレーズの種類を検査する。MP3は全編デコードし、時間、音量、ピーク、無音を検査する。各方式から、機械検査に合格し、2秒から終端2秒前までの瞬時音量95パーセンタイルが低い方を優先する。これは集中を妨げにくい候補を選ぶ指標で、聴感の保証ではない。

## 音源利用

- **Kawai Upright KW** は FreePats の CC0 1.0。配布物と展開した SF2 の SHA-256 を照合する。 [配布元](https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html#UprightKW)
- **Yamaha C5 Salamander Grand Piano** は Alexander Holm のサンプルを Roberto が FreePats 用に SF2 へ変換した版 V3+20200602。CC BY 3.0 は表示条件を守れば商用利用可能。SF2版では原版のペダル・ハンマー・キーリリース等のノイズが省略される。配布元とライセンスへのURL、作者と変換者、変更として MIDI 演奏・トリム／フェード・正規化・圧縮を概要欄、試聴MP3コメント、manifestに記録する。生のライブラリは同梱しない。 [配布元](https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html#SalamanderGrandPiano) · [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)

## クラシック・ジャズの権利調査

| 対象 | 今回の結論 |
| --- | --- |
| 原曲・歌詞 | 日本、米国、EUの個別の起算日、最初の発行、共同著作者、原国等を調べる。日本の期間延長前に消滅した権利の不復活や戦時加算、米国の発行年ごとのルール等を確認する。 |
| 楽譜の版 | 原曲と現代版の校訂・指使い・編集・組版を区別し、利用する出典と版を特定する。 |
| 編曲・MIDI | 他者の編曲に独創部分があれば別の権利があり得る。MIDIファイルにも利用条件がある。採用候補は自作の入力・演奏と固有の和声／フレージングの根拠を残す。 |
| 演奏・録音 | 市販録音、サンプル、他者の実演の使用権を分けて確認する。録音の再利用や速度・音色のみの変更は試作対象から外す。 |

米国は2026年時点で、一般的な米国内の1929・1930年刊行作品の最長95年の期間が満了しているが、外国起源の作品や未発行作品は個別判断が必要。日本とEUは原則著作者死後70年で、経過措置や例外は地域別に確認する。古いクラシックやラグタイムも、対象地域・原曲・版・MIDIが確認できた作品のみ将来の許可リストに追加する。ジャズのスタンダードや録音を包括的なパブリックドメインとは扱わない。今回の許可リストは空で、Cは既存の曲・版・MIDI・録音を使わない。著作権上利用できることと YouTube の独自性または収益化審査は別に確認する。 [文化庁](https://www.bunka.go.jp/seisaku/chosakuken/hokaisei/kantaiheiyo_chosakuken/) · [米国著作権局](https://www.copyright.gov/circs/circ15a.pdf) · [EU 指令](https://eur-lex.europa.eu/eli/dir/2006/116/oj/eng) · [YouTube収益化ポリシー](https://support.google.com/youtube/answer/1311392) · [権利と収益化](https://support.google.com/youtube/answer/2490020)

### 調査した候補

- **Satie『Gymnopédie No. 1』**。Mutopiaの入力データは1888年の作品と記載し、パブリックドメイン表記がある。底本はDover版で、入力者は新規の指使い等を除いたと説明している。次工程で初版のスキャンと照合し、対象地域と採用する具体的な版を記録する。 [Mutopia の版・権利表記](https://github.com/MutopiaProject/MutopiaProject/blob/master/ftp/SatieE/gymnopedie_1/gymnopedie_1.ly)
- **Scott Joplin『Maple Leaf Rag』**。Mutopiaは1899年の原版複製を出典とし、入力者によるパブリックドメイン提供を明記する。ラグタイムの候補として、次工程で初版と対象地域を照合し、自作演奏を制作する。 [Mutopia の原版出典・権利表記](https://github.com/MutopiaProject/MutopiaProject/blob/master/ftp/JoplinS/maple/maple.ly)

両曲は調査候補として記録した。Ver.2 の音源、MIDI、運営許可リストには含めていない。

## 採用と旧版の保全

1. 90秒の3候補から所有者がA・B・Cまたは全部不合格を選ぶ。
2. 選んだ編成で30分を新規生成する。冒頭・中盤・終盤と全編を確認し、所有者が普段の作業で試聴する。
3. 承認された長尺音源の SHA-256、方式、音源をチャンネル Environment の `BGM_LISTENING_APPROVED_SHA256`、`BGM_LISTENING_STYLE`、`BGM_LISTENING_PIANO` に記録する。以降は暗号化状態の同じプロファイルを使う。変更時は再試聴して移行判断する。
4. 運用ブランチへの反映後、既存動画の開示修正が必要な場合だけ `repair-disclosure` を実行する。状態からIDを読み、同じチャンネルの未予約の非公開動画に対してのみ修正する。旧版は品質不合格の状態で保持する。Ver.2 の承認付きプロファイルから作った別の非公開動画でのみ、新しい公開ゲートを満たせる。

YouTubeの公式 API Discovery は `containsSyntheticMedia` を書き込み応答に返し、`videos.list` には返さないと明記する。欠落の場合、専用チャンネルの同じ非公開動画に `videos.update` を行い、応答の明示的な `true` と再取得の公開設定を確認する。書き込み応答が欠落・falseの場合は停止し、Studioの確認に進む。 [Google公式API Discovery](https://youtube.googleapis.com/$discovery/rest?version=v3)

GitHubの状態保存は同じ暗号化済みコミットと既存のleaseを保持し、一時障害時にリモートを照合して最大4回試す。既に同じコミットが保存されていれば再送しない。別の更新と競合したら停止する。

### ローカル再現

```sh
python -m bgm.listening /tmp/5am-short /path/to/kawai.sf2 /path/to/yamaha.sf2
python -m bgm.listening /tmp/5am-long /path/to/selected.sf2 --style ambient --minutes 30
```
