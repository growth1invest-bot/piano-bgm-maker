# 5AM STUDIO 新ジャンル研究 Ver.2 検証結果

| 音源 | 尺 | 実テンポ BPM | 曲数 | LUFS | 真のピーク dBTP |
| --- | ---: | ---: | ---: | ---: | ---: |
| Morning Boost Ver.2 | 3:28 | 110〜113 | 1 | -18.4 | -2.9 |
| Focus Velocity | 30:00 | 133.37〜146.21 | 6 | -18.4 | -3.1 |
| Morning Groove | 30:00 | 119.34〜134.91 | 6 | -18.4 | -2.4 |

## Morning Boostの短時間比較

| グルーヴ | 基準BPM | 尺 | 伴奏と旋律の差 LU | LRA | 真のピーク dBTP | 選定 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| ストレート | 112 | 1:11 | 10.6 | 3.4 | -4.2 | **採用** |
| 軽い跳ね | 118 | 1:07 | 10.8 | 3.3 | -4.1 | — |
| 小刻みな裏拍 | 123 | 1:04 | 10.8 | 3.3 | -4.6 | — |

3案を同じ音源・マスタリング条件で比較しました。ラウドネスレンジ4 LUへの近さを先に比較し、次に旋律を抑えた音量差とピーク余裕を使って選定しました。完成版の旋律ステムは伴奏より10.7 LU低く、発音は最も多い小節で3音です。ここでのステム差は音源出力のマスタリング前に測定した値です。

## Focus Velocity 収録曲

| 開始 | 曲 | 展開の順序 |
| ---: | --- | --- |
| 0:00 | First Motion | `AABACBBCBABACCBABCACBC` |
| 5:02 | Glass Relay | `ABABACCACCABCABABCBCBC` |
| 9:53 | Copper Current | `AABCABBCBCABAACABCBACC` |
| 15:03 | Open Switchback | `ABCABCAABABCCABABCBCCC` |
| 19:57 | Parallel Tracks | `ABCCBAABABCABBCABCACBC` |
| 24:54 | Horizon Line | `AABBCACBCABABCABBCABCC` |

重複しない8小節パターンは76種です。曲の切り替わり前後6秒のRMS差は最大1.4 dBでした。

## Morning Groove 収録曲

| 開始 | 曲 | 展開の順序 |
| ---: | --- | --- |
| 0:00 | Window Seat | `AABACBBCBACBACBCACBC` |
| 5:04 | Early Espresso | `ABABACCACBABCABCBCBC` |
| 9:54 | Sidewalk Light | `AABCABBCBCABACBCBACC` |
| 15:08 | Pocket Change | `ABCABCAABABCCABCBCCC` |
| 19:55 | Corner Table | `ABCCBAABABCACBBCACBC` |
| 24:52 | Second Cup | `AABBCACBCABABACCABCC` |

重複しない8小節パターンは85種です。曲の切り替わり前後6秒のRMS差は最大1.6 dBでした。

## 検査範囲

終止、指定テンポ、旋律の跳躍、音の重複とノートの終了、長尺版の曲間で8小節フレーズを共有していないことをMIDIで確認しました。MP3を全編再デコードし、44.1 kHzステレオ、クリッピング、2.25秒以上の無音、ラウドネスを検査しました。研究テスト2件と既存回帰テスト76件は通過済みです。選定はスコアと機械計測に基づき、完成版の聴感評価は未実施です。

音源は商用利用可能なCC BY 3.0のヤマハC5 Salamander。各MP3にクレジットを収録し、音源・MIDI・MP3のハッシュを保存しました。既存曲を基にした編曲、第三者MIDI、録音は使用していません。
