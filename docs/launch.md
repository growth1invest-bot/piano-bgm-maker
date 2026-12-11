# 5AM STUDIO の長期OAuthと運営開始

この手順は、ヤマハC5の音楽プロファイルと非公開のVer.2テスト動画が承認済みのチャンネルを対象にします。main上のActions、5am-studio Environment、保存済みの暗号化状態を引き継ぎます。

## OAuthの選択

| 方法 | 条件と作業 |
| --- | --- |
| 既存 `am-studio-upload` を External / In production へ移行 | 既存クライアントと有効化済みAPIを再利用できます。Brandingの不足を補い、Consoleで要求された確認を完了します。移行後に同じクライアントでオフライン同意を取り直し、既存のRefresh tokenのみを更新します。クライアントシークレットは維持します。 |
| 新しい Personal プロジェクト | プロジェクトを作成した単一のGoogleアカウントで認証する専用運用に向きます。OAuthのBranding審査やTestingの7日制限は適用されません。既存のExternalプロジェクトはPersonalに変更できないので、新しい専用プロジェクトとOAuthクライアントを使います。YouTubeのチャンネル選択で `@5amstudio_music` を承認できることを実機で確認します。Brand Accountで `client_user_mismatch` が出る場合は既存Externalプロジェクトの本番化を使います。 |

どちらの方法でも通常のOAuth失効条件は残ります。OAuthの公開ステータスとYouTube Data APIの監査・割当は別の制度です。Googleの現行YouTube API監査ガイドでは、既定の割当内での公開・限定公開アップロードに監査は不要と案内しています。プロジェクト固有の制限が返る場合はStudioや公式案内で確認し、その制限に従います。 [Google Audience](https://support.google.com/cloud/answer/15549945#user-type-personal) · [OAuthの有効期限](https://developers.google.com/identity/protocols/oauth2#expiration) · [YouTube API監査・割当](https://developers.google.com/youtube/data/guides/quota_and_compliance_audits)

## Personalの一度だけの同意と登録

1. 5AM STUDIOを管理するGoogleアカウントで新規Personalプロジェクトを作り、**Web application** のリダイレクトURIを `https://developers.google.com/oauthplayground` に設定します。YouTube Data API v3、YouTube Analytics API、YouTube Reporting API を新プロジェクトで有効にします。 [Personal作成画面](https://console.cloud.google.com/auth/overview/personal) · [公式手順](https://support.google.com/cloud/answer/15544987#personal-mode-onboarding) · [APIライブラリ](https://console.cloud.google.com/apis/library)
2. 公式OAuth Playgroundの歯車で **Server-side、Offline、Use your own OAuth credentials** を選び、新しいWebクライアントを使います。`https://www.googleapis.com/auth/youtube.force-ssl` と `https://www.googleapis.com/auth/yt-analytics.readonly` の2つを同意し、5AM STUDIOで認証してコードを交換します。 [OAuth Playground](https://developers.google.com/oauthplayground/)
3. GitHubの `5am-studio` Environment に **Secret** `BGM_PERSONAL_OAUTH` を1件登録します。下記の3つの値をGitHubのSecret欄で置き換えます。

   ```json
   {"client_id":"新しいWeb client ID","client_secret":"新しいWeb client secret","refresh_token":"新しいRefresh token"}
   ```

   既存の `BGM_CHANNEL_CLIENT_SECRET` はそのまま維持します。この値は独立鍵などの設定がない場合に暗号化済みstateの復号に使われます。Personalの登録はGoogle認証にだけ使われ、鍵の再導出・状態の再初期化・既存の秘密値の再転記は不要です。 [GitHub Environments](https://github.com/growth1invest-bot/piano-bgm-maker/settings/environments)

## 公開前の確認

Actionsの `launch-check` は認証先を既存の暗号化状態と照らし、承認済み音楽プロファイル、処理済み非公開のVer.2動画と合成開示、旧不合格動画の非公開状態、AnalyticsとReportingの読み取り権限、両公開スイッチを確認します。YouTube Studioの「制限」で現在の著作権申し立てを確認します。通常の動画・分析APIからはContent ID申し立ての有無を確定できません。すべてを確認してから、許可された公開スイッチを有効化し、`produce` の予約結果と予定時刻後の公開状態を確認します。 [対象ワークフロー](https://github.com/growth1invest-bot/piano-bgm-maker/actions/workflows/bgm-operations.yml) · [YouTube Studio](https://studio.youtube.com/) · [Content IDの確認手順](https://support.google.com/youtube/answer/6013276)
