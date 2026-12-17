# 5AM STUDIO 研究音源の権利台帳

| 対象 | 出典・由来 | 利用条件 | 確認方法 |
| --- | --- | --- | --- |
| Morning Boost 30分版、Focus A・B、承認済みMorning Grooveのピアノ | Alexander HolmのYamaha C5 Salamander Grand PianoをRobertoがFreePats向けにSF2化した版 V3+20200602 | CC BY 3.0。作者・変換者・出典・ライセンス・加工内容をMP3のコメント欄に収録。帰属表示を条件に商用利用可 | 配布ファイルのREADMEと、固定SHA-256 `712d0e681efbe5203a8014e9b3e84168f1908c82f2f6fb13bd2c77d6d72c70b7` を照合 |
| Focus Bの弦、ベース、ブラシ | 5AM STUDIOの加算合成と疑似乱数ノイズ。弦は倍音とビブラート、ベースは減衰倍音、ブラシは帯域を絞ったノイズ | 第三者の録音・サンプル・ループを取り込まない自作波形。MP3に合成のクレジットを収録 | `research/genre_followup.py` の発振器、エンベロープ、ノイズ生成を確認 |
| 旋律・和声・演奏データ | 5AM STUDIOの各研究プロファイルによるオリジナル楽曲 | 第三者の曲、楽譜、MIDI、市販音源を編曲・転載していないため、それらの音楽著作権や原盤の許諾を要する素材の使用なし | 生成入力と曲間のフレーズ重複を検証。Focus A/Bは比較用に同一譜面を編成違いで使用 |
| 比較した音源 TimGM6mb | Tim Brechbill、David Bolton。Debianの著作権文書では音源全体がGPL-2で、自作・パブリックドメイン・GPLの混在と記載 | 調査のみ。元素材の由来をコードで追跡できる自作合成を選択 | Debianパッケージ内の `copyright` を確認。最終レンダリングには不使用 |

生成ツールはFluidSynth、FFmpeg、Mido、NumPy、Python標準ライブラリ。弦、ベース、ブラシの波形生成はNumPyと標準ライブラリで動き、追加の音源購入や有料サービスを要しません。YouTube上でのContent ID状態は未検証です。

[FreePats](https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html#SalamanderGrandPiano) · [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) · [Debian TimGM6mb](https://packages.debian.org/stable/sound/timgm6mb-soundfont) · [FluidSynth](https://github.com/FluidSynth/fluidsynth) · [NumPyライセンス](https://numpy.org/doc/stable/license.html)

## Focus Velocity Ver.2 B 30分版のクレジット

| 楽器 | 権利の根拠 |
| --- | --- |
| ピアノ | Alexander Holmの演奏サンプル、RobertoのFreePats SF2変換。CC BY 3.0の帰属表示をMP3コメントに収録。 |
| 弦 | 正弦波、倍音、ビブラートを楽譜から合成したオリジナル波形。録音サンプル使用数は0。 |
| ベース | 基音と減衰する倍音を楽譜から合成したオリジナル波形。録音サンプル使用数は0。 |
| ブラシ | シードを固定した疑似乱数ノイズと包絡線から合成したオリジナル波形。録音サンプル使用数は0。 |

A・Bは承認済み試作の譜面を1曲目として使用し、残り7曲は同じ作曲方針で制作したオリジナルです。レンダリングやマスタリング用途で使用したソフトウェアのライセンスと、ピアノサンプルのライセンスを別々に記録しています。
