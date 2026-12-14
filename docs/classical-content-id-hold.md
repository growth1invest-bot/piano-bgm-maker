# クラシックA・BのContent ID保留

2026-12-14に所有者から、非公開のA・Bに複数のContent ID申し立てが表示されたと報告がありました。対象が判明した5曲を [権利台帳の申し立て記録](../bgm/classical_claims.json) に追加しました。申立人、参照録音、照合された区間、地域ごとの制限、報告に含まれなかった申し立ては未照合です。

| 報告名 | 使用素材と照合根拠 |
| --- | --- |
| 月の光 | ドビュッシー《ベルガマスク組曲》、E. Fromont 1905年版を出典とする Keith OHara のMutopia版（debussy-clair）。[底本の資料](https://imslp.org/wiki/Suite_bergamasque_(Debussy,_Claude)) · [Mutopia](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=1778) |
| プレリュードとフーガ第8番 | 台帳中の候補はバッハ《平均律》第1巻第8番 BWV 853。制作に用いたデータは変ホ短調の前奏曲部分で、Davide Castellone が Breitkopf & Härtel 1866年版から浄書。Studioで表示された参照録音との対応は未確定のため、このIDを予防的に保留。 [底本の資料](https://imslp.org/wiki/Das_wohltemperierte_Klavier_I,_BWV_846-869_(Bach,_Johann_Sebastian)) · [Mutopia](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=563) |
| ジムノペディ第2番・第3番 | サティの歴史的楽譜のDoverファクシミリを出典とする Evin Robertson のMutopia版。浄書ソースは現代の翻訳を省いたと明記（satie-2、satie-3）。 [底本の資料](https://imslp.org/wiki/3_Gymnop%C3%A9dies_(Satie,_Erik)) · [第2番](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=38) · [第3番](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=39) |
| ピアノソナタ第8番 | ベートーヴェン《悲愴》Op.13 第2楽章。Berners 1908年版と Peters 1910年版を出典とする Chris Sawer のMutopia版（beethoven-13）。 [底本の資料](https://imslp.org/wiki/Piano_Sonata_No.8,_Op.13_(Beethoven,_Ludwig_van)) · [Mutopia](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=295) |

- 原曲と参照した歴史的な版は、日本・米国・EUについて初版年と保護期間の根拠を再確認しました。5件とも固定したLilyPondソースにCC0 1.0の表記があり、Mutopiaから再取得したMIDIは台帳のSHA-256と一致しました。[出典とハッシュ](../bgm/classical_catalog.json) · [地域別の確認範囲](music-classical-v3.md#選曲と権利確認)
- 演奏音源は、出典のMIDIから演奏用MIDIを生成し、Alexander HolmのSalamander Grand Pianoを使ってレンダーしました。ピアノサンプルはCC BY 3.0で、クレジットに作者、配布元、ライセンス、変更内容を記録します。[FreePats](https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html#SalamanderGrandPiano)
- 楽曲・版・MIDIの権利根拠と、Content IDが照合した参照録音の適用ポリシーは別の確認項目です。YouTubeの説明では申し立てによりブロック、収益化、追跡の扱いが変わります。報告された曲名だけでは、申立人の権利や収益の帰属は確定できません。[Content IDの申し立て](https://support.google.com/youtube/answer/6013276) · [異議申し立ての手続き](https://support.google.com/youtube/answer/2797454)

## 運用と残りの曲

クラシックA・Bの公開を保留し、該当曲を固定編成、可変編成、レンダリング直前の各段階で除外します。保存済みの公開承認がある場合も保留が優先されます。既存ジャズは従来の承認、枠、生成経路を使用します。保留解除には、報告に含まれなかった申し立ても含めたStudio上の個別照合と、配信・収益化条件の確認が必要です。

既存台帳24曲のうち、今回の報告に含まれた5曲を除く19曲は調査候補です。可変編成では30分と40分の試聴候補を組めました。50分は今回の候補と編成条件で成立せず、過去作品との類似性を追加で検査すると、尺や組み合わせも絞られます。公開候補にする場合は、版・MIDI・録音と配信地域の権利、非公開動画のチェック、収益の帰属を作品単位で確認します。

## 完全新作と独自編曲の試聴

完全新作の試聴では、ピアノの前奏曲を想定した3拍子の分散和音・フレーズと終止形、および内声を抑えた4拍子のジャズ和声・シェルヴォイシングを実装しました。市販録音、既存曲の旋律、楽譜、外部MIDIを読み込まずに新しい旋律と演奏MIDIを生成します。楽曲ごとにMIDI、シード、拍子、和声と主旋律、音源とライセンス、MP3ハッシュ、技術検査を残します。30分版は別々に作曲した楽章をつなぎます。強弱・終止・発音の重なりを検査し、音量とフェードには通常の試聴用の基準を適用します。

別の試聴として、Satieの《ジムノペディ第1番》を原曲にした69秒の独自ジャズ編曲を再検証しました。原曲の旋律を残した編曲で、出典MIDIの浄書ソースとCC0表記、入手データのハッシュを確認しています。第1番は今回報告された第2番・第3番と別の素材ですが、公開適格性とContent IDの結果は独立に確認が必要です。[第1番の底本とMIDI](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=37)

[試聴ワークフロー](../.github/workflows/bgm-original-review.yml) はオフライン音声と記録の生成専用です。30分の完全新作を主な評価候補とし、クラシックを応用した完全新作のジャズと、原曲使用の独自編曲を別々の比較材料として扱います。技術検査は、聴感の品質、申し立ての有無、YouTubeの収益化判定を保証しません。
