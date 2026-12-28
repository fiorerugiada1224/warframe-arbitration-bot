# Warframe 仲裁スケジュール Discord 自動投稿

毎週月曜日 06:00（Asia/Tokyo）に、仲裁スケジュールサイトから表示中の週間予定を取得し、Discordチャンネルへ投稿します。

## 投稿方法
DiscordのWebhookを利用します。Botユーザーを作成せずに自動投稿できる方式です。

## セットアップ

1. Discordで投稿したいチャンネルの「チャンネルの編集」→「連携サービス」→「ウェブフック」→「新しいウェブフック」を作成します。
2. Webhook URLをコピーします。**URLは他人に公開しないでください。**
3. GitHubで新しいPublicまたはPrivateリポジトリを作成し、このフォルダ内のファイルをアップロードします。
4. リポジトリの `Settings` → `Secrets and variables` → `Actions` → `New repository secret` を開きます。
5. Nameに `DISCORD_WEBHOOK_URL`、SecretにコピーしたWebhook URLを入力して保存します。
6. `Actions` タブでワークフローを有効化します。
7. `Weekly Warframe Arbitration Post` を選択し、`Run workflow` でテスト投稿できます。

設定後は毎週月曜日06:00（日本時間）に自動実行されます。GitHub Actionsのスケジュール実行には多少の遅延が発生する場合があります。

## データ元
- https://arbi.wf.wiki/
- https://browse.wf/about

## 注意
- この実装は公開サイトの画面表示を読み取ります。サイト側の表示構造が変更されると解析の修正が必要です。
- 取得できる予定はデータ元の公開状況に依存します。
- Discord Webhook URLはGitHub Secretsに保存し、コードへ直接書かないでください。
