# 5AM STUDIO 新ジャンル研究 Ver.2

前回の試聴結果を反映し、Morning Boostをグルーヴ主体に書き直しました。試聴合格済みのFocus VelocityとMorning Grooveは、音色とリズムの特徴を受け継ぎながら新しい曲を組みました。この研究は `research/` で独立して実行します。

## Morning Boost Ver.2

- 112・118・123 BPMで、ストレート、軽い跳ね、前のめりな短い裏拍を比較します。
- 低音が次の小節の根音を先取りし、その隙間で三和音や6th・maj7の短い伴奏を鳴らします。旋律は数小節ごとに2〜3音で応え、終止は伴奏で主和音を響かせます。
- 弾みを出しつつ仕事の邪魔になりにくいよう、デコード後のラウドネスレンジとピークを比較します。伴奏と旋律を別々にレンダリングし、マスタリング前の実測ラウドネス差も記録します。

## Focus Velocity と Morning Groove

- Focus Velocityは短調を中心に、速い分散和音と、音数を落とした中間部を対比させます。
- Morning Grooveは軽いスウィング、ウォーキングベース、ガイドトーンを残したコンピングを使います。
- 各30分版は、新規6曲で構成します。各曲の和声、旋律、調、展開の順番を設定し、主題を曲内で再現します。他の曲と同じ完全な8小節フレーズがある場合は出力を止めます。

## 再生成

```sh
scripts/fetch_bgm_soundfont.sh /tmp/5am-pianos yamaha
python -m research.genre_piano_v2 /tmp/5am-genre-v2 \
  --bank /tmp/5am-pianos/SalamanderGrandPiano-V3+20200602.sf2
python -m unittest research.test_genre_piano_v2
```

Yamaha C5 Salamander Grand PianoはAlexander Holmの録音、RobertoによるFreePatsのSF2変換版です。CC BY 3.0の帰属表示をMP3と検証JSONに保存し、音源ハッシュを固定しています。既存の楽譜、第三者MIDI、録音、ループを使用していません。[FreePats](https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html#SalamanderGrandPiano) · [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)

検証値は [試聴結果・検証一覧](genre-piano-v2-results.md) に記載します。
