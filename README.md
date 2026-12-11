# piano-bgm-maker

5AM STUDIO の BGM 制作・投稿・分析パイプラインです。音楽品質 Ver.2 の試聴、採用条件、権利調査は [Ver.2 の記録](docs/music-quality-v2.md) を参照してください。Issue #3 の30日間の試験運用を想定しています。既存の試聴用 MIDI と MP3 リリース用ワークフローは引き続き利用できます。

## 制作と品質

既存の MIDI、FluidSynth、FFmpeg と FreePats Upright Piano KW を利用します。MIDI と CC0 サンプルはピアノの音色と演奏を分けて管理でき、Ver.2 は単一のKawaiまたはYamaha C5（承認された方）のアコースティックピアノを使います。全曲を生成する有料サービスは使いません。既存の固定曲・クラシック曲の MIDI は新規投稿の素材に含めません。

作品ごとに章を作り、旋律とリズムの展開、和声進行、調、拍子、テンポ、伴奏、音色を変えます。章ごとの描画背景、背景をつなぐフェードアニメーションと 1280×720 のサムネイル、日英の概要欄、タグ、チャプターを生成します。動画は 1920×1080 の H.264、ステレオ AAC で、音量調整と章間フェードを入れます。自動運用の尺は30・40・50分を比較し、ローカル制作では30〜120分を指定できます。

配布アーカイブと展開済み SF2 の両方を SHA-256 で照合し、作品にライセンス・素材・作曲条件を保存します。MIDI ハッシュ、移調に強い旋律とリズムの特徴、背景の画素ハッシュ、冒頭背景の知覚ハッシュを既存作と比較します。音声は全編のデコード、−22〜−13 LUFS、真のピーク −0.8 dBFS 以下、2.5秒以上の −52 dB 未満の無音を検査します。映像の全編デコードと黒画面、各章の代表フレーム、動画・音声の長さ、解像度、コーデック、サムネイルも検査します。不合格の作品はアップロードしません。

YouTube は量産的・反復的なコンテンツを収益化対象外としています。自動検査は類似性を検出するための基準で、審査結果や第三者からの申し立ての有無は YouTube 側で決まります。説明欄に合成方法を明記し、投稿時と予約時に `containsSyntheticMedia=true` を指定します。[収益化ポリシー](https://support.google.com/youtube/answer/1311392) · [合成コンテンツの開示](https://support.google.com/youtube/answer/14328491) · [FreePats 配布元・CC0](https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html#UprightKW)

## iPhone・iPad での初回セットアップ

5AM STUDIO（`@5amstudio_music`）は開設済みです。Safari から以下を一度設定します。初回承認まで公開は停止し、承認後も公開スイッチは自動では変更されません。

1. **YouTube** で5AM STUDIOに切り替え、長尺動画とカスタムサムネイルの利用資格を確認します。電話確認が求められた場合のみ完了します。次に既存の投資チャンネルに切り替えて `UC…` のIDを控え、5AM STUDIOに戻します。既存チャンネルのIDは投稿除外の照合にのみ使用します。BGM側のIDは `@5amstudio_music` から API で解決するため転記不要です。 [チャンネル切り替え](https://www.youtube.com/channel_switcher) · [電話確認](https://www.youtube.com/verify) · [チャンネルID](https://www.youtube.com/account_advanced)
2. **Google Cloud** でBGM専用プロジェクトに YouTube Data API v3、YouTube Analytics API、YouTube Reporting API を有効にします。Google Auth Platform で同意画面を設定し、OAuth クライアントを **ウェブ アプリケーション** として作成し、作成画面でIDとシークレットを控えます。承認済みのリダイレクト URI に `https://developers.google.com/oauthplayground` を入力します（末尾スラッシュなし）。Testing を使う場合は本人のGoogleアカウントをテストユーザーに追加します。YouTube スコープの更新トークンは通常7日で失効するため、継続運用時は本番状態とGoogleが求める審査を確認します。 [APIライブラリ](https://console.cloud.google.com/apis/library) · [Google Auth Platform](https://console.cloud.google.com/auth/overview) · [トークンの有効期限](https://developers.google.com/identity/protocols/oauth2#expiration)
3. **Google公式の OAuth Playground** を開きます。歯車で **OAuth flow: Server-side**、**Access type: Offline**、**Use your own OAuth credentials** を選び、今作成した Web クライアントIDとシークレットを入力します。Step 1 の **Input your own scopes** に次の2スコープを空白区切りで貼り付け、**Authorize APIs** を押します。チャンネル選択で **5AM STUDIO** を選んで両方の権限に同意し、戻ったら Step 2 の **Exchange authorization code for tokens** を押します。Step 2 の **Refresh token** だけを次の GitHub Secret に転記します。 [OAuth Playground](https://developers.google.com/oauthplayground/)

   ```text
   https://www.googleapis.com/auth/youtube.force-ssl https://www.googleapis.com/auth/yt-analytics.readonly
   ```

4. **GitHub → Settings → Environments → 5am-studio** で以下を登録します。Environment が表示されない場合は Actions で `setup` を一度実行すると作成されます。デプロイ元には `Selected branches and tags → Add deployment branch or tag rule → main` を設定してから、認証情報を登録します。機密値は公式フォーム間でのみ転記し、チャット、URL、ログ、コミットには貼り付けないでください。 [Environments](https://github.com/growth1invest-bot/piano-bgm-maker/settings/environments) · [対象ワークフロー](https://github.com/growth1invest-bot/piano-bgm-maker/actions/workflows/bgm-operations.yml)

   | 登録場所 | 名前 | 値 |
   | --- | --- | --- |
   | Environment variables | `BGM_CHANNEL_CLIENT_ID` | Google Cloud の Web クライアントID |
   | Environment variables | `BGM_CHANNEL_EXCLUDED_ID` | 既存投資チャンネルの `UC…` ID |
   | Environment secrets | `BGM_CHANNEL_CLIENT_SECRET` | Google Cloud の Web クライアントシークレット |
   | Environment secrets | `BGM_CHANNEL_REFRESH_TOKEN` | OAuth Playground の Refresh token |

5. **同じ Actions ワークフローで `Run workflow → verify`** を実行します。成功した実行の **Summary → 初回動画の試聴と承認** に非公開動画の Studio リンクが表示されます。見られるのはYouTube上で権限のあるアカウントです。試聴と権利チェック後、Summaryのリンクから同じワークフローの **approve** を選び、確認チェックを入れて実行します。動画IDの入力や転記は不要です。承認は予約や公開を開始しません。 [対象ワークフロー](https://github.com/growth1invest-bot/piano-bgm-maker/actions/workflows/bgm-operations.yml)

**長期OAuthの設定**は、専用の `am-studio-upload` をExternal / In productionへ移行する[運営開始手順](docs/launch.md)を参照してください。

**公開を開始する段階**では、[長期OAuthと運営開始](docs/launch.md) を参照し、著作権欄と `launch-check` を確認します。現行のYouTube公式ガイド上は、既定の割当内の公開・限定公開アップロードに監査は不要です。個別に制限が返る場合は公式案内に従います。公開開始を決めた所有者が、リポジトリ変数 `BGM_ENABLED` と対象 Environment 変数 `BGM_CHANNEL_ENABLED` の両方を `true` にし、`produce` で最初の予約と実際の公開を確認します。 [GitHubリポジトリ変数](https://github.com/growth1invest-bot/piano-bgm-maker/settings/variables/actions) · [YouTube API監査](https://developers.google.com/youtube/data/guides/quota_and_compliance_audits)

### OAuth方式と認証情報の管理

- **Web OAuth（モバイル）** は公式 OAuth Playground のサーバー側・オフラインフローをBGM専用クライアントで利用します。Playground既定クライアントで発行された短命のトークン、コードの手入力を求める廃止済みOOB、TV向けデバイスフローは使用しません。独自コールバックをホストする方式なら別ルートを用意できますが、この構成では追加のホスティングやドメイン登録が不要です。 [Google Web OAuth](https://developers.google.com/identity/protocols/oauth2/web-server) · [OOB廃止](https://developers.google.com/identity/protocols/oauth2/resources/oob-migration) · [TV・入力制限端末向けOAuth](https://developers.google.com/identity/protocols/oauth2/limited-input-device)
- 認証時、APIでプロファイルのハンドルを解決し、`channels.list(mine=true)` が同じIDを返すことを検証します。投資チャンネルの除外IDを毎回確認し、初回に照合したIDを暗号化状態に固定します。GitHub Environment、OAuthクライアント、状態ブランチはチャンネルごとに分離します。YouTubeの動画IDはStudioリンクに含まれます。アクセス権を持たない閲覧者には動画は非公開です。
- モバイル経路の状態鍵は、独立した鍵を登録していない場合、専用のWebクライアントシークレットとチャンネルプロファイルからHKDFで導出します。通常のRefresh token更新では状態鍵は変わりません。クライアントシークレットを計画的に変更するときは、以前のシークレットをEnvironment Secret `BGM_CHANNEL_STATE_KEY_SOURCE` に保持して既存状態を読み取れるようにしてから、OAuthシークレットとRefresh tokenを更新します。独立鍵を使う構成では `BGM_CHANNEL_STATE_KEY` を維持します。過去のクライアントシークレット自体の漏えいに備えた復旧では状態鍵も入れ替える必要があります。

### デスクトップからの設定

従来のループバック方式も使用できます。Google Cloudで **デスクトップ アプリ** のクライアントを作り、JSON をリポジトリの外に保存します。以下の初回コマンドは同じ `5am-studio` Environment に認証情報を登録し、状態鍵を安全なローカルファイルに保存します。GitHub Environment を先に準備してください。更新時は `--init-state` と `--state-key-file` を省き、既存の状態鍵を維持します。既存の鍵で暗号化されたブランチがある場合は、その鍵をEnvironmentの `BGM_CHANNEL_STATE_KEY` に移してから切り替えます。

```sh
gh auth login
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-bgm.txt google-auth-oauthlib
python -m scripts.configure_bgm_oauth /path/outside/repository/desktop-client.json \
  --exclude UC_INVESTMENT_CHANNEL_ID --init-state --state-key-file "$HOME/5am-state.key"
```

## 定期運用

- 月・火・木・金・土曜の日本時間15時17分に制作し、19時の空き枠に予約します。開始遅延などで2時間の余裕が取れないときは次の空き枠を使います。UTC の制作日ごとに1件、直近30日の予約は20件までです。30日は試験評価期間です。上限と停止スイッチは期間終了後にも有効です。
- OAuth の `channels.list(mine=true)` が専用 ID 1件と完全一致した場合のみ処理します。除外 ID と専用 ID が一致する設定も拒否します。
- 投稿は常に非公開から開始します。処理完了、開示、サムネイル、再生リスト登録を確認してから予約します。公開予定時刻の1時間後以降に公開状態を照合します。公開が確認できない場合は新規制作を停止し、Actions で通知します。期限切れの再開セッションは専用チャンネル内の制作 ID を照合し、結果が不明な場合は停止します。同時実行の排他と暗号化済みの状態保存を使います。
- 日曜に YouTube Analytics と Reporting API のデータを更新します。総再生回数、視聴分数、平均視聴秒数、登録獲得・解除、流入元、動画別実績、および取得できる日のインプレッション・CTRを保存します。Reporting API の初回ジョブ作成後、レポートが届くまで CTR は未取得になります。リピーターと収益化対象の有効な公開視聴時間は取得対象の API で確認できないため空欄です。公開後14日間の各作品を比較し、一定のサンプル数までは企画・尺の試行を続け、十分なデータが集まった後は動画当たりの総視聴時間の中央値で選びます。検索流入語は承認済みの関連キーワードと照合します。検索ボリュームの推定はしません。
- 登録者1,000人と Analytics の12か月視聴分数240,000分に達すると一度だけ Actions の失敗通知で Studio の確認を促します。正規の有効な公開視聴時間と申請可否は Studio の「収益化」で確認します。[YPP の条件](https://support.google.com/youtube/answer/72851) · [Reach Basic Report](https://developers.google.com/youtube/reporting/v1/reports/channel_reports)
- 公開リポジトリの標準 GitHub ホスト Linux ランナーを使い、追加課金の API、ランナー、クラウドストレージは使いません。制作枠は1回45分で保守的に予約し、月1,440分で新規レンダーを停止します。実測レンダー秒数と予約分数は状態に記録します。GitHub の実際の請求額は API から取得していないため空欄です。公開リポジトリの標準ランナーを無料で使える条件は GitHub の請求画面で確認できます。[GitHub Actions の課金](https://docs.github.com/en/billing/concepts/product-billing/github-actions)
- `bgm-operations-state` ブランチには認証付き暗号化した `state.enc` のみを保存します。動画 ID、制作記録、API 応答から集計した指標、必要時のみアップロード再開 URL が含まれます。確認する場合は所有者の端末で復号し、表示内容や鍵を公開しないでください。以下は独立鍵を保存したデスクトップ方式の例です。モバイル方式の導出鍵を使う場合は `BGM_PROFILE=5am-studio` と `BGM_STATE_KEY_SOURCE`（初回のWebクライアントシークレット）を非公開のローカル環境で設定します。

  ```sh
  git fetch origin bgm-operations-state
  git show FETCH_HEAD:state.enc > /tmp/5am-state.enc
  BGM_STATE_KEY="$(cat "$HOME/5am-state.key")" \
    python -m bgm.operations show --state /tmp/5am-state.enc
  ```

## 停止と復旧

1. `BGM_CHANNEL_ENABLED=false` を設定します。全チャンネルで止める場合はリポジトリの `BGM_ENABLED=false` を使用します。実行中の制作がある場合は Actions でキャンセルします。既存の予約を解除する場合は同じワークフローで `pause` を実行します。公開時刻直前に停止する場合は、Studio でも将来の予約が残っていないか確認します。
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
