# 5AM STUDIO ピアノ試作3曲

研究用の独立したオフライン実行コードです。既存の音楽プロファイルや定期投稿ワークフローを経由せず、MIDI、MP3、検証JSONを生成します。

| 曲 | 調・拍子 | 基準BPM | 作曲と演奏 |
| --- | --- | ---: | --- |
| Morning Boost | ニ長調・4/4 | 112 | シンコペーションのあるヴァース、上行するリフト、歌う高音域のフック、セカンダリードミナントで戻るブリッジ。 |
| Focus Velocity | ハ短調・4/4 | 144 | 低音と中音の分散和音で拍を前に進め、変ホ長調を中心にした中間部で密度を落とす。短調へ戻って主和音で結ぶ。 |
| Morning Groove | 変ホ長調・4/4 | 124 | 8分音符のスウィング、三度・七度を残した短いコンピング、ウォーキングベース。ii–V–Iとサブドミナントマイナーで色を変え、ヘッドに戻る。 |

既存の作曲改善で使ったフレーズ設計を踏襲し、まず旋律のモチーフと和声を各ジャンル用に書き、伴奏の声部を選んでから発音・強弱・テンポを配置しています。8小節単位で主題を戻し、リズム、アクセント、音の密度を変えています。楽譜、第三者の演奏録音、市販ループは取り込んでいません。

## 再生成と検証

依存関係は既存の `requirements-bgm.txt` と FluidSynth、FFmpeg、FFprobe です。確認対象のピアノ音源は既存スクリプトで取得できます。

```sh
scripts/fetch_bgm_soundfont.sh /tmp/5am-pianos yamaha
python -m research.genre_piano /tmp/5am-genre-preview \
  --bank /tmp/5am-pianos/SalamanderGrandPiano-V3+20200602.sf2
```

旋律フレーズの要所が和音に沿うこと、終止、8小節単位の変化、旋律の跳躍、MIDI上のテンポと全長を検査します。MP3を再デコードし、チャンネル、尺、ラウドネス、真のピーク、2.25秒以上の無音を検査します。検査結果とMIDI／MP3ハッシュは `validation.json` に記録します。聴感やYouTubeの権利判定は機械検査の対象外です。

## 音源とクレジット

3曲とも Alexander Holm の Yamaha C5 Salamander Grand Piano を使用し、Roberto の FreePats SF2変換版をハッシュ照合しています。CC BY 3.0は帰属表示を条件に商用利用を認めています。MP3のコメントタグと検証JSONに、作者、出典、ライセンス、レンダリング後の加工を記載しています。[FreePats](https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html#SalamanderGrandPiano) · [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)
