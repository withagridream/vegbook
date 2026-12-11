# vegbook

いっしょに作物を育てる喜びを共有しましょう！ withagridream@gmail.com

家庭菜園・農業向けの作物データベースシステムです。**Claude Code の MCP ツール**として、または**CLI・Python/Node.js API** として利用できます。

> English version → [README.en.md](README.en.md)  
> 詳細な使い方 → [MANUAL.md](MANUAL.md)

---

## こんなときに使えます

**「今月、何を植えればいいかわからない」**  
→ Claude Code に「今月のおすすめ野菜を教えて」と聞くだけ。または `recommend` コマンドを実行。

**「トマトの隣に何を植えるといいの？」**  
→ `companion` コマンド（または MCP 経由）で、相性の良い組み合わせ・避けるべき組み合わせをすぐに調べられます。

**「連作障害ってなに？」**  
→ `glossary` コマンドで農業用語をわかりやすい言葉で調べられます。初心者でも安心です。

**「ベランダで育てられる難易度の低い野菜を探したい」**  
→ `search --environment プランター --difficulty 1` のように複数条件で絞り込めます。

**「このデータを自分のアプリやスクリプトに組み込みたい」**  
→ `vegbook.db` は SQLite3 ファイルです。Python・Node.js・任意の言語から直接クエリを投げられます。

MCPと音声入力、TTS（テキスト読み上げ）を組み合わせることにより、お使いのAIが作物栽培AIエージェントになります。
そのためのスキル（答え方の決まり）を [skills/vegbook-crop-agent/SKILL.md](skills/vegbook-crop-agent/SKILL.md) に用意しています。Claude Code なら `~/.claude/skills/vegbook-crop-agent/` に置いて使えます。

---

## データについて

農研機構・農林水産省普及資料・Wikipedia（CC BY-SA）および家庭菜園実践知見をもとに整備した農業データベースです。

| テーブル | 件数 |
|---|---|
| 作物（crops） | 116品種 |
| 肥料リンク | 92件 |
| 害虫・対策リンク | 62件 |
| コンパニオンプランツ | 161件 |
| 用語集 | 52語 |

> **データ上の注意（既知の不具合・未修正）**
> - 収穫量統計（`vegbook_harvest_stats`）の2014〜2020年は、別の作物の値が入っている疑いがあるため値を返しません（ダイコン2007〜08年・いちご2023年も一部の値を返しません）。
> - 気候データ（`vegbook_climate`）の一部の地域・年（九州北部2010・2011、東北2011、北海道2006〈降水量〉・2011）は、月の値がずれている疑いがあるため値を返しません。
> - いずれも `vegbook.db` の行そのものは未修正です。原典で確認できるまで、記事や計画の根拠にしないでください。

---

## 必要環境

**MCP として使う場合**
- Python 3.10 以上
- Claude Code
- `pip install -r requirements.txt`（MCP の版を `requirements.txt` にそろえて入れます）

**書き込み系ツールについて**：`vegbook_update_crop`・`vegbook_add_companion` は、既定では無効です（DB は読み取り専用で開きます）。
有効にするには、MCP サーバーの起動時に環境変数 `VEGBOOK_ALLOW_WRITE=1` を設定してください（設定例は MANUAL.md の「書き込み系ツールを有効にする」）。

**CLI として使う場合**
- Python 3.8 以上
- 追加パッケージ不要（標準ライブラリのみ）

---

## Python のインストール（初めての方）

### Windows

1. [https://www.python.org/downloads/](https://www.python.org/downloads/) を開く
2. 「Download Python 3.x.x」ボタンをクリック
3. インストーラーを起動し、**「Add Python to PATH」にチェックを入れてから** Install Now をクリック
4. インストール完了後、コマンドプロンプト（Win+R → `cmd`）で確認：
   ```
   python --version
   ```

### macOS

ターミナルを開いて以下を実行：

```bash
# Homebrew 経由（推奨）
brew install python

# または python.org からインストーラーをダウンロード
# https://www.python.org/downloads/
```

### Linux（Ubuntu / Debian 系）

```bash
sudo apt update && sudo apt install python3
```

---

## セットアップ

```bash
git clone <このリポジトリのURL>
cd vegbook
python vegbook.py --help
```

> Windows の場合、`python` が認識されないときは `python3` に置き換えてください。

### スクリプトの使いどころ

- **普段使う**：`vegbook.py`（コマンドライン）・`mcp_server.py`（MCP サーバー）。`vegbook.db` は同梱済みなので、ビルドは要りません。
- **データ（`data/*.csv`）を直したとき**：`build_db.py`（`vegbook.db` を作り直す）→ `verify_roundtrip.py`（往復一致の検査）→ `check_questions.py`（検収）の順に実行します。詳しくは MANUAL.md 第4章。
- **外部データを取り込むとき**：`collect_climate.py`（気象庁）・`collect_harvest.py`（e-Stat・APIキー必要）。MANUAL.md 第4章「外部データの取り込み」を参照してください。
- 過去の取り込み用スクリプト（`build_glossary.py` など）は引退したため、このブランチには含めていません。履歴は `2.0_in_develop` ブランチにあります。

---

## コマンド一覧

### 今月のおすすめ

```bash
python vegbook.py recommend
python vegbook.py recommend --month 7
```

### 作物を検索

```bash
# 今月植えられる野菜
python vegbook.py search --month 5

# カテゴリで絞り込み
python vegbook.py search --category 果菜類

# 難易度1（初心者向け）
python vegbook.py search --difficulty 1

# 複合条件
python vegbook.py search --month 5 --category 葉モノ野菜 --difficulty 1
```

カテゴリ一覧: `果菜類` `葉モノ野菜` `根菜類` `ハーブ` `豆類` `イモ類`  
栽培環境: `ほ場` `プランター`（現在、作物に登録があるのはこの2つだけ。`ベランダ` `水耕栽培` `室内` は区分のみで、指定すると0件になります）

### 作物の詳細

```bash
python vegbook.py detail トマト
python vegbook.py detail きゅうり
```

表示内容: 難易度・種まき/収穫時期・適正気温・日照・水やり・プランターサイズ・連作障害・失敗しやすい点・収穫のサイン・保存方法・肥料・害虫と対策・コンパニオンプランツ

### コンパニオンプランツ

```bash
python vegbook.py companion トマト
python vegbook.py companion ナス
```

### 用語集

```bash
# 全用語を表示
python vegbook.py glossary

# キーワード検索
python vegbook.py glossary --term 連作
python vegbook.py glossary --term うどんこ
```

---

## 英語表示

すべてのコマンドに `--lang en` を追加すると英語で出力されます。

```bash
python vegbook.py recommend --month 5 --lang en
python vegbook.py detail Tomato --lang en
python vegbook.py companion Tomato --lang en
python vegbook.py glossary --term mildew --lang en
```

---

## データベース構造

```
vegbook.db（SQLite3）
├── crops              作物メイン（116件）
├── crop_categories    カテゴリマスタ
├── grow_environments  栽培環境マスタ
├── fertilizers        肥料マスタ
├── pests              害虫マスタ
├── pest_controls      害虫対策マスタ
├── crop_fertilizers   作物×肥料（多対多）
├── crop_pests         作物×害虫×対策（多対多）
├── companion_plants   コンパニオンプランツ（自己参照）
└── glossary           用語集（52語）
```

詳細なスキーマ定義 → [schema.md](schema.md)

---

## vegbook 2.0

従来の vegbook（1.0版）は、作物の図鑑としての機能（品種・育て方・コンパニオンプランツ・用語集など）でした。vegbook 2.0 では、その上に **困ったときに引ける情報**（症状 → 原因 → 予防・対策 → 出典）を足しました。図鑑のデータは、そのまま残しています。

以前の状態（開発中のコミット履歴つき）は、別ブランチ [`2.0_in_develop`](https://github.com/withagridream/vegbook/tree/2.0_in_develop) にフォークしています。

- **困ったら**：`vegbook_trouble`（症状 → 原因 → 条件 → 予防・対策 → 出典）、`vegbook_ask`（質問に関連する情報を出典つきで検索）
- **先人の智慧**：やぐら干し・土中保存・吊り干しなどの慣行・伝承の工夫を、出典（記録した資料・地域）つきで持てる形にしました。出典なしの言い伝えは入れません
- **出典**：`sources` に出典の台帳（公的資料・研究機関・種苗会社・地域の慣行の記録・作者の記事の別）。値ごとの出典は `crop_field_sources`
- **保存方法**：冷蔵・常温・冷凍・干す・漬ける・追熟・土中を方法ごとに持つ `crop_storage`
- **正本**：`data/*.csv` と `schema.sql`。`vegbook.db` は `build_db.py` で生成します（MANUAL.md 第4章）
- **話し言葉の言い換え**：`data/plain_texts.csv`（`plain_texts` 表）は、出典の原文をやさしい言葉に置き直した文です。**原文の言い換えであって根拠ではありません**（根拠は元の行の出典と引用箇所）。回答では `plain` として原文の引用とあわせて出します。全文検索（chunks）には入れず、症状検索（`vegbook_trouble`）の入口にだけ使います（照合済み reviewed=1 のみ・直接一致や言い換え表より低い順位・`matched_by: plain` の印つき・`PLAIN_SEARCH` で切れます。切っても返り値の `matched_by` のキーは残ります）。作者が作成した部分として CC BY 4.0 の対象です。2026年12月時点で、出典と引用箇所つき（`provisional=0`）の原因の行705件すべてに、原文と照らし合わせた話し言葉の文があります（仮の行には付けていません）
- **検収**：`data/questions.csv`（258問）に答えられるかを `check_questions.py` で測ります

> **注意**：困りごと・原因・保存方法の行の大半は、既存の文章から機械的に拾った**仮の行**です。元の作物の文章は一括記載の出典（下の出典表の id 5〜9）で作りましたが、行ごとにどの資料のどこから来たかは記録がありません。そのため困りごと（原因・対策）は「困りごとの出典未登録」、保存方法などは「出典未登録」と表示します。こう表示されるものは、原典で確かめるまで根拠にしないでください。公的資料（農林水産省・都道府県の資料）で確かめた行は、出典と引用箇所つき（`provisional=0`）で少しずつ入れています（2026年12月時点では、トマト・ナス・きゅうり・根菜・イモ類・豆類・葉菜類・果菜類・ネギ類・アスパラガス・ミズナ・ニラ・ニンニク・ミョウガ・モロヘイヤ・ミツバ・メロン・スイカ・フキ・生理障害（要素欠乏症状の作物別事例）の405の困りごと）。土の項目（pH・用土・NPK）はテーブルだけで、中身は未登録です。仮の行の `provisional` を0に書き換えて「出典あり」にしてはいけません。出典を見たうえで、新しい行として入れ直します（仮の行を作ったスクリプトはリポジトリにありません）。一括記載の出典（`sources` の `usable_as_evidence=0`）は、個別の値の根拠に使えません。

### 作物ごとのデータの厚み（2026年12月時点）

件数は、出典と引用箇所つき（`provisional=0`）の「症状と原因のつながり」（`trouble_causes`）の数です。**件数が多いほど困りごとの問いに答えられる範囲が広い、という目安**で、内容の正しさの順位ではありません。

- **◎ よく使える（30件以上）**：トマト81・メロン66・スイカ52・ニンニク36・ネギ36・きゅうり32・ニラ30
- **○ ある程度使える（10〜29件）**：ナス23・いちご22・玉ねぎ22・ピーマン21・キャベツ21・フキ21・ほうれん草18・ダイコン18・アスパラガス18・白菜18・ミョウガ13・ミツバ12・カリフラワー11・モロヘイヤ10・水菜10
- **△ 少ない（1〜9件）**：おくら・チンゲン菜・春菊・ブロッコリー・にんじん・ジャガイモ・サトイモ・パプリカ・レタス・エダマメ・ミニトマト・サツマイモ・小松菜・そら豆・さやえんどう・とうもろこし・カブ・サヤインゲン・シシトウ
- **× 出典つきなし**：上の41品種以外の75品種。答えは仮の行（困りごとの出典未登録）だけになります

**地域の偏り**：出典つきの行の約99%（705件中696件）は秋田県野菜栽培技術指針（寒冷地の作型）から入れています。暖かい地方では、時期や温度の条件が合わないことがあります。データの少ない作物での答え方・補い方は `skills/vegbook-crop-agent/SKILL.md` の「データが少ない作物のとき」を参照してください。

---

## 免責事項

- 本データベースは現状のまま（as-is）提供します。
- データの正確性・最新性は保証しません。栽培の結果については自己責任でお願いします。
- 品種の追加・データの更新・バグ修正などは保証しません。Issue や Pull Request は歓迎しますが、対応を約束するものではありません。

---

## ライセンス

データの出典は `data/sources.csv` が正です（`usable_as_evidence` が「根拠に使えるか」）。困りごと・原因・対策のうち出典つきの行（困りごと405件）は、id 10〜25 の公的資料の頁と引用箇所に基づきます。

| id | 出典 | 根拠に使えるか |
|---|---|---|
| 10〜12 | 農林水産省「果菜類（トマト・ナス・キュウリ） 高温による被害と産地毎の取組事例」 | 使える（頁と引用箇所つき） |
| 13〜25 | 秋田県野菜栽培技術指針（トマト（その1・その2）・キュウリ・根菜類・豆類・キャベツ・ミニトマト・ナバナ類・ニラ・メロン・山菜類（フキ）・生理障害（その1・その2）の13巻。農林水産省ウェブサイトに掲載） | 使える（頁と引用箇所つき） |
| 1 | fieldfresh（スケジュール表。播種・収穫月の出所） | 使えない（利用許諾なし・転載方針未確認。公的資料で入れ替える予定） |
| 2 | FAO Crop Information: Tomato | 使えない（どの列の出典か未特定・ライセンス未確認） |
| 3・4 | 気象庁（気候）・e-Stat（収穫統計） | 使えない（統計データ `kind=statistics`。取得日の記録がなく、原因・対策・保存方法・作物の値の根拠には付けられない。政府標準利用規約・原文は未確認） |
| 5〜9 | 農研機構・農林水産省・Wikipedia（CC BY-SA）・FAO・家庭菜園実践知見（READMEなどへの一括記載） | 使えない（個別の値との対応・引用箇所が確かめられない） |

**ライセンス**：コードは MIT License、データ（`data/*.csv`・`vegbook.db` のうち作者が作成した部分）は CC BY 4.0（https://creativecommons.org/licenses/by/4.0/ 。表示が条件）です。全文は `LICENSE` を見てください。次は CC BY 4.0 の対象外です。
- 気象庁・e-Stat 由来のデータ（`climate_monthly`・`harvest_stats`）：それぞれの利用規約（政府標準利用規約）に従います。出典の表示と、加工した旨（一部の値を取り込み不良の疑いとして返さない処理）の表示が必要です。
- fieldfresh 由来の月データ（出典 id=1。29作物の播種・収穫月）：権利未確認のため対象外で、公的資料に入れ替える予定です。
- FAO 由来（出典 id=2）：扱いは未確認です。

コード：MIT License（`LICENSE` を参照）
