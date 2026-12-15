# 5AM STUDIO 研究音源 検証結果

| 試聴音源 | 尺 | 実テンポ BPM | LUFS | 真のピーク dBTP | LRA |
| --- | ---: | ---: | ---: | ---: | ---: |
| Morning Boost Ver.2（30分版） | 30:00 | 110.09〜115.09 | -18.4 | -2.4 | 3.6 |
| Focus Velocity Ver.2 A | 3:37 | 138〜145 | -18.4 | -5.3 | 1.9 |
| Focus Velocity Ver.2 B | 3:37 | 138〜145 | -18.4 | -4.5 | 1.9 |

## Morning Boost Ver.2

試聴合格版のストレートな裏拍、低音の先取り、主旋律の発音枠と強弱を共通化しました。新作6曲の和声・調・短い合いの手・曲構成を個別に設計しました。旋律は最大3音/小節で、全発音の7.0%です。
同じ音源と演奏強度で各曲16小節・合計96小節を個別にレンダリングし、マスタリング前のステムを比較しました。伴奏と旋律の差は10.2 LU（合格済み短尺版は10.7 LU）でした。曲間前後6秒のRMS差は最大1.5 dB。8小節の旋律・和声パターンを別の曲で共有していません。

| 開始 | 新作 | 展開 |
| ---: | --- | --- |
| 0:00 | Ready for Daylight | `AABCABACBCCABCABC` |
| 4:52 | From the Landing | `ABAACBCCABABCCABCC` |
| 10:00 | Lemon Paper | `ABABCABCABACCABBC` |
| 14:52 | Open Blinds | `ACABBACBACCAABCACC` |
| 19:55 | Letters in the Sun | `AABCCABABCAABCCBC` |
| 24:49 | The Good Hour | `ABCABACABCCABABACC` |

## Focus Velocity Ver.2 A・B

同じ譜面とテンポを使い、編成を揃えた音量で比較できます。中音と高音がそれぞれ先に応える小節は64小節ずつ。両声が半拍以上重なる小節は128小節で、旋律が単独になり続けないよう対旋律を重ねています。速い分散和音に対して、一部は音を間引いた展開です。
Aはピアノ独奏。Bは弦が中音と高音を交互に受け持ち、ピアノ、ベース、軽いブラシ音を伴います。Bの初回ミックスを計測後、低音を下げ、ブラシを上げてバランスを再検証しました。
Bのマスタリング前のステムRMSは、ピアノ-40.5 dBFS、弦-40.5 dBFS、ベース-40.8 dBFS、ブラシ-58.3 dBFSです。

## Morning Groove 承認済みマスター

所有者承認済みの30分MP3は元のArtifactと同一バイトです。曲の構成、MIDIのハッシュ、音源ハッシュ、作曲版、承認範囲を[候補記録](approved/morning-groove.json)に保存しました。

## 検査範囲

3本の新作についてテンポ、MIDIノートの終了と重複、全編デコード、44.1 kHzステレオ、真のピーク、2.25秒以上の無音、音量を確認しました。研究テスト4件と既存の回帰テスト76件に合格しました。新作の聴感評価とYouTubeのContent ID判定は未実施です。[権利台帳](genre-followup-rights.md)
