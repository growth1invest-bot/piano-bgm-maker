# 5AM STUDIO の長期OAuth

既存のGoogle Cloudプロジェクト `am-studio-upload` を **External / In production** に移行します。Personalでは専用チャンネルの認証が `client_user_mismatch` になったため、運営ワークフローは既存のExternalクライアントを使います。承認済み音楽プロファイル、チャンネルID、状態の復号鍵、非公開動画はそのまま使います。

## 1. GitHub Pages

GitHub Pagesは **gh-pages → / (root)** から公開済みです。公開設定を復旧する場合は [Settings → Pages](https://github.com/growth1invest-bot/piano-bgm-maker/settings/pages) の **Build and deployment** で **Deploy from a branch → gh-pages → / (root)** を選びます。この公開ソースにはサイトの静的ファイルだけが入っています。カスタムドメインと有料プランは不要です。Pagesの公開設定はYouTubeの公開スイッチと独立しています。 [GitHub公式手順](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)

| Googleの項目 | 入力値 |
| --- | --- |
| Application home page | `https://growth1invest-bot.github.io/piano-bgm-maker/` |
| Application privacy policy link | `https://growth1invest-bot.github.io/piano-bgm-maker/privacy.html` |
| Application terms of service link | `https://growth1invest-bot.github.io/piano-bgm-maker/terms.html` |
| Authorized domain | `growth1invest-bot.github.io` |
| OAuth clientの既存リダイレクトURI | `https://developers.google.com/oauthplayground`（維持） |

## 2. Googleの所有権確認と本番化

1. GitHub Pagesの公開後、Google Cloudプロジェクト所有者または編集者のアカウントでSearch Consoleを開き、**URLプレフィックス** に `https://growth1invest-bot.github.io/piano-bgm-maker/` を登録します。**HTMLファイル**方式を選び、Googleが生成した `google….html` を `gh-pages` のルートに配置します。そのURLがHTTP 200になったら確認を押します。生成ファイルはGoogleが公開サイトで取得するための所有権確認用で、OAuthのシークレットとは別です。確認後も削除せず、ソースの `website/` にも反映すると次回の同期で維持できます。 [Search Console](https://search.google.com/search-console/welcome) · [Googleの所有権確認方法](https://support.google.com/webmasters/answer/9008080)
2. `am-studio-upload` の **Branding** で認可済みドメインを追加してから上の3つのURLを設定し、現行のサポート・開発者連絡先は再利用します。Search Consoleでのプロジェクトパスの所有権確認とは別に、Branding／Verification Centerがホスト名ルートの所有権を要求する可能性があります。このプロジェクトサイトは `/piano-bgm-maker/` を管理しています。Googleがその証明を受け付けない場合は、表示された要件を確認し、別リポジトリや有料ドメインを追加する前に止めます。 [対象プロジェクトのBranding](https://console.cloud.google.com/auth/branding?project=am-studio-upload) · [Google公式のBranding要件](https://support.google.com/cloud/answer/15549049)
3. 同じプロジェクトの **Audience → Publish app** を選び、**In production** を確認します。Verification CenterがBrandingやスコープの審査を要求した場合のみ、その案内に従います。OAuth審査とYouTube APIの監査は別です。 [Audience](https://console.cloud.google.com/auth/audience?project=am-studio-upload) · [Verification Center](https://console.cloud.google.com/auth/verification?project=am-studio-upload) · [Google公式のAudience仕様](https://support.google.com/cloud/answer/15549945)

## 3. 同じクライアントで再同意

Testing時のRefresh tokenにはYouTubeスコープで7日の制限があるため、In productionになってから既存のWebクライアントでオフライン同意を取り直します。OAuth Playgroundの設定は **Server-side / Offline / Use your own OAuth credentials** です。専用チャンネルを選び、`https://www.googleapis.com/auth/youtube.force-ssl` と `https://www.googleapis.com/auth/yt-analytics.readonly` に同意してコードを交換し、`5am-studio` Environmentの **`BGM_CHANNEL_REFRESH_TOKEN` だけ**を更新します。 [OAuth Playground](https://developers.google.com/oauthplayground/) · [GitHub Environments](https://github.com/growth1invest-bot/piano-bgm-maker/settings/environments) · [Google公式のトークン失効条件](https://developers.google.com/identity/protocols/oauth2#expiration)

既存のクライアントID、`BGM_CHANNEL_CLIENT_SECRET`、状態鍵は維持します。既存シークレットの控えを失った場合は、同じクライアントに追加シークレットを作り、その値を任意の **`BGM_EXTERNAL_CLIENT_SECRET`** に登録できます。旧Secretを上書きすると既存stateを復号できなくなる場合があるため、追加先を分けています。作り直したトークンやシークレットはGitHubのSecret入力欄だけに登録します。

## 4. 読み取り専用で確認

新しいトークンで `launch-check` を実行し、5AM STUDIOと既存暗号化状態のID照合、Ver.2非公開動画の開示、旧不合格動画の非公開・未予約、分析APIを確認します。運営開始はStudioの著作権欄を確認した後の別工程です。この移行では両公開スイッチを無効のままにします。 [運営ワークフロー](https://github.com/growth1invest-bot/piano-bgm-maker/actions/workflows/bgm-operations.yml)
