# piano-bgm-maker

5AM STUDIO の BGM 制作・投稿・分析パイプラインです。Issue #3 の30日間の試験運用を想定しています。既存の試聴用 MIDI と MP3 リリース用ワークフローは引き続き利用できます。

## 制作と品質

既存の MIDI、FluidSynth、FFmpeg と FreePats Upright Piano KW を利用します。MIDI と CC0 サンプルはピアノの音色と演奏を分けて管理でき、波形合成は Lo-Fi などの補助音色に利用できます。全曲を生成する有料サービスは使いません。既存の固定曲・クラシック曲の MIDI は新規投稿の素材に含めません。

作品ごとに章を作り、旋律とリズムの展開、和声進行、調、拍子、テンポ、伴奏、音色を変えます。章ごとの描画背景、背景をつなぐフェードアニメーションと 1280×720 のサムネイル、日英の概要欄、タグ、チャプターを生成します。動画は 1920×1080 の H.264、ステレオ AAC で、音量調整と章間フェードを入れます。自動運用の尺は30・40・50分を比較し、ローカル制作では30〜120分を指定できます。

配布アーカイブと展開済み SF2 の両方を SHA-256 で照合し、作品にライセンス・素材・作曲条件を保存します。MIDI ハッシュ、移調に強い旋律とリズムの特徴、背景の画素ハッシュ、冒頭背景の知覚ハッシュを既存作と比較します。音声は全編のデコード、−22〜−13 LUFS、真のピーク −0.8 dBFS 以下、2.5秒以上の −52 dB 未満の無音を検査します。映像の全編デコードと黒画面、各章の代表フレーム、動画・音声の長さ、解像度、コーデック、サムネイルも検査します。不合格の作品はアップロードしません。

YouTube は量産的・反復的なコンテンツを収益化対象外としています。自動検査は類似性を検出するための基準で、審査結果や第三者からの申し立ての有無は YouTube 側で決まります。説明欄に合成方法を明記し、投稿時と予約時に `containsSyntheticMedia=true` を指定します。[収益化ポリシー](https://support.google.com/youtube/answer/1311392) · [合成コンテンツの開示](https://support.google.com/youtube/answer/14328491) · [FreePats 配布元・CC0](https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html#UprightKW)

## 所有者が行う初回セットアップ

1. YouTube で 5AM STUDIO 用に専用チャンネルを作り、名称とハンドルを確認します。両チャンネルの `UC…` ID をそれぞれ控えます。BGM 側で15分超とカスタムサムネイルを利用できるようにし、Studio の機能利用資格を確認します。[チャンネル切り替え・作成](https://www.youtube.com/channel_switcher) · [チャンネル ID](https://www.youtube.com/account_advanced) · [機能の利用資格](https://support.google.com/youtube/answer/9891124)
2. 専用の Google Cloud プロジェクトを作り、YouTube Data API v3、YouTube Analytics API、YouTube Reporting API を有効にします。Google Auth Platform で OAuth 同意画面と **デスクトップ アプリ** の OAuth クライアントを設定し、JSON をリポジトリの外にダウンロードします。外部アプリを Testing のまま使う場合、このスコープの更新トークンは通常7日で失効します。継続運用前に本番状態と、Google 側で求められる審査を確認します。[API ライブラリ](https://console.cloud.google.com/apis/library) · [Google Auth Platform](https://console.cloud.google.com/auth/overview) · [OAuth トークンの有効期限](https://developers.google.com/identity/protocols/oauth2#expiration)
3. リポジトリを手元にチェックアウトし、以下を一度実行します。OAuth はブラウザで **BGM チャンネル** を選びます。セットアップは ID を照合し、GitHub Actions Secrets と Variables に直接登録します。状態キーは回復用にリポジトリ外で保管します。OAuth 更新時は `--init-state` と `--state-key-file` を省き、元の状態キーを維持します。[Actions Secrets と Variables](https://github.com/growth1invest-bot/piano-bgm-maker/settings/secrets/actions)

   ```sh
   gh auth login
   python -m venv .venv
   . .venv/bin/activate
   python -m pip install -r requirements-bgm.txt google-auth-oauthlib
   python -m scripts.configure_bgm_oauth /path/outside/repository/desktop-client.json \
     --channel UC_BGM_CHANNEL_ID --exclude UC_INVESTMENT_CHANNEL_ID \
     --init-state --state-key-file "$HOME/5am-state.key"
   ```

4. Actions の **5AM STUDIO operations → Run workflow → main → verify** を実行します。Studio で該当する非公開の30分動画を再生し、音・映像・サムネイル・権利チェック・合成開示を確認します。問題がなければ Studio の URL にある11文字の動画 ID を Variable `BGM_PRIVATE_VERIFIED_ID` に登録します。テスト動画は非公開で保持します。[対象ワークフロー](https://github.com/growth1invest-bot/piano-bgm-maker/actions/workflows/bgm-operations.yml) · [YouTube Studio](https://studio.youtube.com/) · [Variables](https://github.com/growth1invest-bot/piano-bgm-maker/settings/variables/actions)
5. 新規の未審査 API プロジェクトには、API でアップロードした動画を非公開に制限する場合があります。予約の実証には、該当する場合の YouTube API コンプライアンス審査が必要です。公開できる構成を確認したら `BGM_ENABLED=true` を登録して `produce` を一度実行し、Studio で予約日時と予定時刻後の公開結果を確認します。以後は日常的な操作が不要です。[YouTube API 監査](https://developers.google.com/youtube/data/guides/quota_and_compliance_audits) · [動画アップロード API](https://developers.google.com/youtube/v3/docs/videos/insert)

## 定期運用

- 月・火・木・金・土曜の日本時間15時17分に制作し、19時の空き枠に予約します。開始遅延などで2時間の余裕が取れないときは次の空き枠を使います。UTC の制作日ごとに1件、直近30日の予約は20件までです。30日は試験評価期間です。上限と停止スイッチは期間終了後にも有効です。
- OAuth の `channels.list(mine=true)` が専用 ID 1件と完全一致した場合のみ処理します。除外 ID と専用 ID が一致する設定も拒否します。
- 投稿は常に非公開から開始します。処理完了、開示、サムネイル、再生リスト登録を確認してから予約します。公開予定時刻の1時間後以降に公開状態を照合します。公開が確認できない場合は新規制作を停止し、Actions で通知します。期限切れの再開セッションは専用チャンネル内の制作 ID を照合し、結果が不明な場合は停止します。同時実行の排他と暗号化済みの状態保存を使います。
- 日曜に YouTube Analytics と Reporting API のデータを更新します。総再生回数、視聴分数、平均視聴秒数、登録獲得・解除、流入元、動画別実績、および取得できる日のインプレッション・CTRを保存します。Reporting API の初回ジョブ作成後、レポートが届くまで CTR は未取得になります。リピーターと収益化対象の有効な公開視聴時間は取得対象の API で確認できないため空欄です。公開後14日間の各作品を比較し、一定のサンプル数までは企画・尺の試行を続け、十分なデータが集まった後は動画当たりの総視聴時間の中央値で選びます。検索流入語は承認済みの関連キーワードと照合します。検索ボリュームの推定はしません。
- 登録者1,000人と Analytics の12か月視聴分数240,000分に達すると一度だけ Actions の失敗通知で Studio の確認を促します。正規の有効な公開視聴時間と申請可否は Studio の「収益化」で確認します。[YPP の条件](https://support.google.com/youtube/answer/72851) · [Reach Basic Report](https://developers.google.com/youtube/reporting/v1/reports/channel_reports)
- 公開リポジトリの標準 GitHub ホスト Linux ランナーを使い、追加課金の API、ランナー、クラウドストレージは使いません。制作枠は1回45分で保守的に予約し、月1,440分で新規レンダーを停止します。実測レンダー秒数と予約分数は状態に記録します。GitHub の実際の請求額は API から取得していないため空欄です。公開リポジトリの標準ランナーを無料で使える条件は GitHub の請求画面で確認できます。[GitHub Actions の課金](https://docs.github.com/en/billing/concepts/product-billing/github-actions)
- `bgm-operations-state` ブランチには認証付き暗号化した `state.enc` のみを保存します。動画 ID、制作記録、API 応答から集計した指標、必要時のみアップロード再開 URL が含まれます。確認する場合は所有者の端末で復号し、表示内容や鍵を公開しないでください。

  ```sh
  git fetch origin bgm-operations-state
  git show FETCH_HEAD:state.enc > /tmp/5am-state.enc
  BGM_STATE_KEY="$(cat "$HOME/5am-state.key")" \
    python -m bgm.operations show --state /tmp/5am-state.enc
  ```

## 停止と復旧

1. `BGM_ENABLED=false` を登録します。実行中の制作がある場合は Actions でキャンセルします。既存の予約を解除する場合は同じワークフローで `pause` を実行します。公開時刻直前に停止する場合は、Studio でも将来の予約が残っていないか確認します。
2. Actions の失敗通知を有効にします。実行ログで失敗工程を確認し、一時的な通信エラーなら次回ジョブが保存済みの状態から再開します。OAuth 失効・権限不足の場合は専用チャンネルの再認証または API 設定確認後に `produce` を再実行します。品質不合格はその制作 ID を終了し、次の枠で別作品を制作します。[Actions 通知](https://github.com/settings/notifications)
3. 再開 URL の期限切れ時に制作 ID を回収できない場合は、新規投稿を避けるため停止します。Studio で制作 ID を含む非公開動画の有無を確認し、状態を修復してから再開します。権利の申し立てが判明した作品は Studio で予約を解除し、問題が解決するまで公開を止めます。状態ブランチや状態キーを消しての再実行は、重複防止履歴が失われます。
4. 公開リポジトリの長期非活動で GitHub が schedule を無効化した場合は Actions から再度有効化します。予約は Slack 等への外部通知を必要とせず、GitHub 自身の通知設定を使用します。[GitHub schedule の仕様](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

## 開発時の検証

Ubuntu では `ffmpeg fluidsynth p7zip-full fonts-dejavu-core` をインストールします。以下の操作に OAuth は不要です。

```sh
python -m pip install -r requirements-bgm.txt
python -m unittest discover -s tests -v
scripts/fetch_bgm_soundfont.sh /tmp/5am-assets
python -m bgm.operations demo --work .bgm-build/full \
  --bank /tmp/5am-assets/UprightPianoKW-20220221.sf2 --theme lofi --minutes 30
```

`--demo-seconds 64` を付けると短縮統合テストになります。制作物と品質結果は指定ディレクトリの `video.mp4`、`thumbnail.jpg`、`manifest.json` にあります。CI はダミー OAuth の単体テストと実メディアの短縮レンダーを実行します。
