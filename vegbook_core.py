"""vegbook 共通部品（標準ライブラリのみ）。MCPサーバー（mcp_server.py）とCLI（vegbook.py）、
build_db.py が共有する。作物の名前解決は resolve_crop() の1か所に集約している。"""
import re
import sqlite3

# 保存方法の固定値と表示名
STORAGE_METHODS: dict[str, str] = {
    'refrigerate': '冷蔵',
    'room': '常温・冷暗所',
    'freeze': '冷凍',
    'dry': '干す・乾燥',
    'pickle': '漬ける',
    'cure': 'キュアリング・追熟',
    'ground': '土中・囲い',
}
STORAGE_METHODS_EN: dict[str, str] = {
    'refrigerate': 'Refrigerate', 'room': 'Room temp / cool dark place', 'freeze': 'Freeze',
    'dry': 'Dry', 'pickle': 'Pickle', 'cure': 'Cure / ripen', 'ground': 'Store in ground',
}
# 質問文から保存方法を拾うための語
STORAGE_HINTS: dict[str, str] = {
    '冷蔵': 'refrigerate', '冷蔵庫': 'refrigerate', '野菜室': 'refrigerate',
    '常温': 'room', '冷暗所': 'room', '室温': 'room',
    '冷凍': 'freeze', '凍': 'freeze',
    '干す': 'dry', '干し': 'dry', '干した': 'dry', '乾燥': 'dry', 'ドライ': 'dry',
    '漬': 'pickle', '漬ける': 'pickle', '漬物': 'pickle',
    '追熟': 'cure', 'キュアリング': 'cure',
    '土に埋': 'ground', '土中': 'ground', '囲い': 'ground',
}

# 名前が複数の作物に当たったときの優先度（小さいほど優先）
_KIND_RANK = {'name': 0, 'name_en': 1, 'variant': 2, 'alias': 3, 'name_en_part': 4, 'name_en_shared': 5}


def kana_variants(text: str) -> list[str]:
    """カタカナ↔ひらがな両方の表記バリアントを返す（重複除去）。"""
    kata_to_hira = ''.join(chr(ord(c) - 0x60) if 'ァ' <= c <= 'ヶ' else c for c in text)
    hira_to_kata = ''.join(chr(ord(c) + 0x60) if 'ぁ' <= c <= 'ゖ' else c for c in text)
    seen: set[str] = set()
    result: list[str] = []
    for v in (text, kata_to_hira, hira_to_kata):
        if v not in seen:
            seen.add(v)
            result.append(v)
    return result


# 表記ゆれ表：同じ語の書き方の違いだけ（漢字／カタカナ／ひらがな、送り仮名）。左の書き方を右にそろえる。
# 別の語への置き換えは入れない（石灰とカルシウム、苦土とマグネシウム、カリとカリウム、根こぶと
# ネコブ（病とセンチュウ）などは別の語・別の物なので対象外）。データ本体は書き換えず、照合のときだけ使う。
_VARIANT_PAIRS: tuple[tuple[str, str], ...] = (
    ('チッソ', '窒素'), ('ちっそ', '窒素'),
    ('りん酸', 'リン酸'), ('燐酸', 'リン酸'),
    ('トウ立', 'とう立'), ('薹立', 'とう立'),
    ('抽台', '抽だい'), ('抽苔', '抽だい'),
    ('ホウソ', 'ホウ素'),
    ('蔓ぼけ', 'つるぼけ'),
    ('芯どまり', '芯止まり'),
)

# 語の一部だけを置き換えないための前後の条件（正規表現の後読み・先読み）。
# カタカナ語は前後にカタカナが続くなら別の語（例：ホウソウ＝包装）。ひらがな語は直後がひらがなでも
# 助詞（が・を・は…）なら置き換える（例：ちっそが多い）が、それ以外は別の語（例：ちっそく＝窒息）。
_KATA = 'ァ-ヴー'
_PARTICLES = 'がをはにでのともやへ'
_VARIANT_GUARDS: dict[str, tuple[str, str]] = {
    'チッソ': (f'(?<![{_KATA}])', f'(?![{_KATA}])'),
    'ホウソ': (f'(?<![{_KATA}])', f'(?![{_KATA}])'),
    'トウ立': (f'(?<![{_KATA}])', ''),
    'ちっそ': ('', f'(?![ぁ-ん])|(?=[{_PARTICLES}])'),
}


def _build_variant_regex() -> list[tuple[re.Pattern, str]]:
    out = []
    for old, new in _VARIANT_PAIRS:
        before, after = _VARIANT_GUARDS.get(old, ('', ''))
        if '|' in after:   # 「(?![ぁ-ん])|(?=助詞)」は全体を1つの先読みにまとめる
            a1, a2 = after.split('|')
            after = f'(?:{a1}|{a2})'
        out.append((re.compile(before + re.escape(old) + after), new))
    return out


_VARIANT_RES = _build_variant_regex()


def normalize_variants(text: str) -> str:
    """表記ゆれ（窒素とチッソ、とう立ちとトウ立ち等）を1つの書き方にそろえる。照合用。元の文は変えない。

    語の一部だけは置き換えない（ホウソウ・ちっそく等）。複合語（チッソ過多・硝酸態チッソ）や、
    トウ立ち・芯どまり果のような活用・続きは置き換える。
    """
    import unicodedata
    t = unicodedata.normalize('NFKC', text or '')
    for rx, new in _VARIANT_RES:
        t = rx.sub(new, t)
    return t


# 質問文の「作物群の語」を作物群名（crop_categories.name）に直す表。作物群名そのもの（豆類など）はDBから拾う
_GROUP_WORDS: dict[str, str] = {
    '葉物': '葉モノ野菜', '葉もの': '葉モノ野菜', '葉菜': '葉モノ野菜', '葉野菜': '葉モノ野菜',
    '果菜': '果菜類', '根菜': '根菜類', '芋類': 'イモ類', 'いも類': 'イモ類',
}


def resolve_crop_group(conn: sqlite3.Connection, name: str | None) -> str | None:
    """作物群の引数（正式な群名、または葉物・果菜・根菜・芋類などの別名）を正式な群名にそろえる。

    どれにも当たらなければ None（呼び出し側が「作物群名が不明」の注意を返す）。
    """
    import unicodedata
    n = unicodedata.normalize('NFKC', name or '').strip()
    if not n:
        return None
    names = [r[0] for r in conn.execute('SELECT name FROM crop_categories')]
    if n in names:
        return n
    g = _GROUP_WORDS.get(n)
    return g if g in names else None


def crop_group_warning(conn: sqlite3.Connection, crop_group: str | None) -> str | None:
    """作物群の引数が群名にも別名にも当たらないとき、注意の文を返す（当たる・未指定なら None）。"""
    if not (crop_group or '').strip() or resolve_crop_group(conn, crop_group):
        return None
    names = '・'.join(r[0] for r in conn.execute('SELECT name FROM crop_categories ORDER BY id'))
    return (f'作物群名「{crop_group}」が不明です（使える群名: {names}。別名: '
            f'{"・".join(_GROUP_WORDS)}）。作物群の絞り込みは使わず、質問文から探しました。')


def detect_crop_group(conn: sqlite3.Connection, text: str) -> str | None:
    """質問文に含まれる作物群の語（葉物・豆類・ハーブ・いも類など）から作物群名を返す。なければ None。

    作物名（トマト等）が見つかる質問では使わない（呼び出し側で作物を優先する）。
    """
    import unicodedata
    forms = [v for v in kana_variants(unicodedata.normalize('NFKC', text or ''))]
    names = [r[0] for r in conn.execute('SELECT name FROM crop_categories')]
    cands = {n: n for n in names}
    cands.update({w: g for w, g in _GROUP_WORDS.items() if g in names})
    for w in sorted(cands, key=len, reverse=True):
        if any(w in f for f in forms):
            return cands[w]
    return None


def resolve_crop(conn: sqlite3.Connection, name: str) -> dict:
    """作物名（正式名・英語名・別名・表記ゆれ。かな違いと大文字小文字は問わない）から作物を引く。

    戻り値:
      {'crop': Row|None, 'also': [他にも当たった作物名...], 'suggestions': [候補名...]}
    複数の作物に当たったときは、crop_aliases.kind の優先度（正式名＞英語名＞表記ゆれ＞別名＞
    英語名の一部＞他作物と重複する英語名）で1件に絞り、残りを also に入れる。
    """
    q = (name or '').strip()
    if not q:
        return {'crop': None, 'also': [], 'suggestions': []}
    # 全角英数字を半角に寄せる程度の正規化（標準ライブラリのみ）
    import unicodedata
    q = unicodedata.normalize('NFKC', q)
    # 全角括弧などは NFKC で半角になるため、正規化前の入力（ヤマイモ（長いも）など）の表記でも引く
    variants = list(dict.fromkeys(v.lower() for v in kana_variants(q) + kana_variants((name or '').strip())))
    ph = ','.join('?' * len(variants))
    rows = conn.execute(
        f'''SELECT a.crop_id, a.kind, c.name FROM crop_aliases a
            JOIN crops c ON c.id = a.crop_id
            WHERE lower(a.alias) IN ({ph})''',  # noqa: S608 – ph は ? のみ
        variants,
    ).fetchall()
    if rows:
        best: dict[int, tuple[int, str]] = {}
        for r in rows:
            rank = _KIND_RANK.get(r['kind'], 9)
            if r['crop_id'] not in best or rank < best[r['crop_id']][0]:
                best[r['crop_id']] = (rank, r['name'])
        ordered = sorted(best.items(), key=lambda kv: (kv[1][0], kv[0]))
        crop = conn.execute('SELECT * FROM crops WHERE id = ?', (ordered[0][0],)).fetchone()
        return {'crop': crop, 'also': [v[1] for _, v in ordered[1:]], 'suggestions': []}
    # 見つからないとき：部分一致の候補を返す
    sugg = conn.execute(
        'SELECT DISTINCT c.name FROM crop_aliases a JOIN crops c ON c.id = a.crop_id '
        'WHERE lower(a.alias) LIKE ? ORDER BY c.id LIMIT 5',
        (f'%{q.lower()}%',),
    ).fetchall()
    return {'crop': None, 'also': [], 'suggestions': [r['name'] for r in sugg]}


def format_days(dmin: int | None, dmax: int | None) -> str:
    """日数を「約3〜5日」「約2週間」のような短い文字列にする。"""
    if dmin is None:
        return ''

    def one(d: int) -> str:
        if d % 365 == 0:
            return f'{d // 365}年'
        if d % 30 == 0 and d >= 30:
            return f'{d // 30}ヶ月'
        if d % 7 == 0 and d >= 7:
            return f'{d // 7}週間'
        return f'{d}日'
    if dmax is None:
        return f'{one(dmin)}以上'
    if dmin == dmax:
        return f'約{one(dmin)}'
    a, b = one(dmin), one(dmax)
    for u in ('年', 'ヶ月', '週間', '日'):   # 単位が同じなら「約2〜3ヶ月」のようにまとめる
        if a.endswith(u) and b.endswith(u):
            return f'約{a[:-len(u)]}〜{b}'
    return f'約{a}〜{b}'


# ── 出典・検索（vegbook_trouble / vegbook_ask の中身。標準ライブラリのみ）─────────
UNSOURCED = '出典未登録'
# 困りごと（原因・対策）の出典がないときの表示。元の作物データは一括記載の出典（sources id 5〜9）で作ったが、
# 困りごとの行がどの資料のどこから来たかは記録がない。データ全体に出典がないと読まれないよう、困りごとの出典だと明示する
TROUBLE_UNSOURCED = '困りごとの出典未登録'

# 症状の言い回しをそろえるために末尾から外す語（照合用。DBの文章は変えない）
_SYMPTOM_TAILS = ('が発生しやすい', 'が多発する', 'になりやすい', 'しやすい', 'が出やすい', 'が出る', 'する', 'なる', 'になる')


def source_info(conn: sqlite3.Connection, source_id: int | None, unsourced: str = UNSOURCED) -> dict | str:
    """出典IDから出典情報を返す。IDがなければ unsourced（既定は「出典未登録」。困りごとは TROUBLE_UNSOURCED）。

    usable_as_evidence=False の出典（一括記載など、個別の値の根拠に使えないもの）は、
    出典の台帳には載っているが「根拠に使えない」ことを示す。
    """
    if source_id is None:
        return unsourced
    r = conn.execute('SELECT id, title, publisher, url, license, usable_as_evidence FROM sources WHERE id = ?',
                     (source_id,)).fetchone()
    if not r:
        return unsourced
    return {'id': r['id'], 'title': r['title'], 'publisher': r['publisher'], 'url': r['url'], 'license': r['license'],
            'usable_as_evidence': bool(r['usable_as_evidence'])}


def source_usable(source: dict | str | None) -> bool:
    """source_info の戻り値が「根拠に使える出典」か。"""
    return isinstance(source, dict) and bool(source.get('usable_as_evidence', False))


def is_evidence(source_usable_flag: bool, *provisionals: object) -> bool:
    """「根拠にできる」か：根拠に使える出典があり、行そのものと親の行（troubles・causes など）が
    すべて provisional=0。evidence_count・sourced・chunks.has_source の判定は、すべてこの1つの関数を通す。"""
    return bool(source_usable_flag) and not any(bool(p) for p in provisionals)


def _symptom_key(symptom: str) -> str:
    s = symptom.strip()
    for t in _SYMPTOM_TAILS:
        if s.endswith(t) and len(s) > len(t) + 1:
            return s[: -len(t)]
    return s


def trouble_alias_symptoms(conn: sqlite3.Connection, query: str) -> list[str]:
    """利用者の言い回し（実が割れる等）が含まれていれば、正式な症状名（裂果等）を返す。data/trouble_aliases.csv。"""
    q = normalize_variants(query)
    out: list[str] = []
    try:
        rows = conn.execute('SELECT alias, symptom FROM trouble_aliases ORDER BY length(alias) DESC, id').fetchall()
    except sqlite3.OperationalError:   # 古いDB（trouble_aliases がない）でも動く
        return out
    for r in rows:
        if normalize_variants(r['alias']) in q and r['symptom'] not in out:
            out.append(r['symptom'])
    return out


def issue_key(**parts: object) -> str:
    """data_issues.row_key（行の自然キー）を作る。「列=値」を | でつなぎ、列名の昇順に並べる。"""
    return '|'.join(f'{k}={parts[k]}' for k in sorted(parts))


def load_data_issues(conn: sqlite3.Connection, table: str) -> dict[str, tuple[set[str], str]]:
    """data_issues（疑いのある値の台帳）から、値を返さない行を {row_key: (列の集合, 警告文)} で返す。action='hide' のみ。
    row_key は issue_key() で作った自然キー（harvest_stats: crop_name・year／climate_monthly: month・region・year）。"""
    try:
        rows = conn.execute("SELECT row_key, column_name, issue FROM data_issues WHERE table_name=? AND action='hide'",
                            (table,)).fetchall()
    except sqlite3.OperationalError:   # 古いDB（data_issues がない）でも動く
        return {}
    return {r['row_key']: ({c.strip() for c in (r['column_name'] or '').split(',') if c.strip()}, r['issue'])
            for r in rows}


def load_row_issues(conn: sqlite3.Connection, table: str) -> dict[str, list[dict]]:
    """data_issues から、表の行ごとの印（hide=値を返さない / note=値は返すが警告を付ける）を
    {row_key: [{'action', 'cols', 'issue'}, ...]} で返す。作物の表（crops）の警告に使う。"""
    try:
        rows = conn.execute("SELECT row_key, column_name, issue, action FROM data_issues "
                            "WHERE table_name=? AND action IN ('hide','note') ORDER BY id", (table,)).fetchall()
    except sqlite3.OperationalError:   # 古いDB（data_issues がない）でも動く
        return {}
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(r['row_key'], []).append(
            {'action': r['action'], 'issue': r['issue'],
             'cols': {c.strip() for c in (r['column_name'] or '').split(',') if c.strip()}})
    return out


def crop_note_text(issues: dict[str, list[dict]], crop_name: str | None, cols: set[str]) -> str | None:
    """作物の data_issues の note のうち、列 cols に当たるものの理由を「／」でつないで返す（なければ None）。
    保存方法・困りごとなど、作物の文章欄から作った情報へ警告を引き継ぐために使う。"""
    if not crop_name:
        return None
    notes = [m['issue'] for m in issues.get(issue_key(name=crop_name), []) if m['action'] == 'note' and m['cols'] & cols]
    return '／'.join(dict.fromkeys(notes)) or None


# 警告の引き継ぎ先：保存方法は storage の欄、困りごとは failure_points・harvest_sign の欄の印を引き継ぐ
STORAGE_NOTE_COLS = {'storage', 'storage_en'}
TROUBLE_NOTE_COLS = {'failure_points', 'failure_points_en', 'harvest_sign', 'harvest_sign_en'}


def crop_marks(crop_name: str, issues: dict[str, list[dict]], shown: dict[str, str],
               other: dict[str, str] | None = None) -> dict[str, dict[str, list[str]]]:
    """作物の data_issues の印を、出力のキーごとにまとめる。{出力キー: {'hide': [理由...], 'note': [理由...]}}。
    hide は shown（表示している列）だけが対象。note は shown に加えて other（別言語の列）も対象。
    shown・other は {DBの列名: 出力のキー}。"""
    other = other or {}
    out: dict[str, dict[str, list[str]]] = {}
    for m in issues.get(issue_key(name=crop_name), []):
        for col in sorted(m['cols']):
            key = shown.get(col) or (other.get(col) if m['action'] == 'note' else None)
            if key:
                lst = out.setdefault(key, {'hide': [], 'note': []})[m['action']]
                if m['issue'] not in lst:
                    lst.append(m['issue'])
    return out


def apply_crop_issues(item: dict, crop_name: str, issues: dict[str, list[dict]], shown: dict[str, str],
                      other: dict[str, str] | None = None) -> dict:
    """作物の返り値 item に data_issues の印を反映する。
    ・hide の列：出力のキーを None にして、warnings に理由を入れる
    ・note の列：値は返したまま、warnings に理由を入れる
    """
    warnings: list[str] = []
    for key, mk in crop_marks(crop_name, issues, shown, other).items():
        if key not in item:
            continue
        if mk['hide']:
            item[key] = None
        warnings += [f'{key}: {r}（値は返していません）' for r in mk['hide']]
        warnings += [f'{key}: {r}' for r in mk['note']]
    if warnings:
        item['warnings'] = list(dict.fromkeys(warnings))
    return item


def _trigrams(text: str) -> set[str]:
    t = ''.join(text.split())
    return {t[i:i + 3] for i in range(len(t) - 2)}


def detect_crop(conn: sqlite3.Connection, text: str) -> sqlite3.Row | None:
    """文章に含まれる作物名（別名・表記ゆれ含む）のうち最も長いものから作物を返す。"""
    import unicodedata
    t = unicodedata.normalize('NFKC', text).lower()
    forms = [v.lower() for v in kana_variants(t)]
    best: tuple[int, int] | None = None   # (別名の長さ, crop_id)
    for r in conn.execute('SELECT crop_id, alias FROM crop_aliases'):
        a = r['alias'].lower()
        if len(a) < 2:
            continue
        if any(a in f for f in forms) or any(v in t for v in kana_variants(a)):
            if best is None or len(a) > best[0]:
                best = (len(a), r['crop_id'])
    if not best:
        return None
    return conn.execute('SELECT * FROM crops WHERE id = ?', (best[1],)).fetchone()


def _crop_value(conn: sqlite3.Connection, crop_id: int | None, field: str) -> float | None:
    """'crops.temp_max' のような列参照を、その作物の値に解決する。"""
    if crop_id is None or '.' not in field:
        return None
    table, col = field.split('.', 1)
    if table == 'crops' and col in ('temp_min', 'temp_max', 'days_to_harvest'):
        return conn.execute(f'SELECT {col} FROM crops WHERE id = ?', (crop_id,)).fetchone()[0]  # noqa: S608
    if table == 'crop_soil' and col in ('ph_min', 'ph_max'):
        r = conn.execute(f'SELECT {col} FROM crop_soil WHERE crop_id = ?', (crop_id,)).fetchone()  # noqa: S608
        return r[0] if r else None
    if table == 'crop_storage' and col in ('temp_c_min', 'temp_c_max'):
        agg = 'MIN' if col.endswith('min') else 'MAX'
        return conn.execute(f'SELECT {agg}({col}) FROM crop_storage WHERE crop_id = ?', (crop_id,)).fetchone()[0]  # noqa: S608
    return None


PLAIN_NOTE = '「plain」は出典の原文を話し言葉に言い換えた文で、根拠ではありません。根拠は sources と、各 plain の locator（原文の引用と頁）です。'


def _plain_texts(conn: sqlite3.Connection, trouble_id: int, cause_id: int) -> list[dict]:
    """この（症状, 原因）に付く trouble_causes の行ごとの、話し言葉の言い換え文。古いDB（plain_texts がない）でも動く。"""
    try:
        rows = conn.execute(
            "SELECT p.text, p.reviewed, tc.source_id, tc.locator FROM plain_texts p JOIN trouble_causes tc "
            "ON p.target_table = 'trouble_causes' AND p.target_id = tc.id "
            "WHERE tc.trouble_id = ? AND tc.cause_id = ? AND p.lang = 'ja' ORDER BY tc.id",
            (trouble_id, cause_id)).fetchall()
    except sqlite3.OperationalError:
        return []
    return [{'text': r['text'], 'reviewed': bool(r['reviewed']), 'source_id': r['source_id'], 'locator': r['locator']} for r in rows]


def _cause_detail(conn: sqlite3.Connection, trouble_id: int, row: sqlite3.Row, crop_id: int | None,
                  trouble_provisional: bool = True) -> dict:
    cid = row['cause_id']
    srcs = conn.execute(
        'SELECT source_id, MIN(provisional) AS provisional FROM trouble_causes '
        'WHERE trouble_id=? AND cause_id=? AND source_id IS NOT NULL GROUP BY source_id',
        (trouble_id, cid)).fetchall()
    sources = []
    evidence = 0   # 根拠にできる出典の件数（provisional=0 かつ 根拠に使える出典）
    for s in srcs:
        info = source_info(conn, s['source_id'])
        if isinstance(info, dict):
            info = {**info, 'provisional': bool(s['provisional'])}
        sources.append(info)
        # 行（trouble_causes）・親の困りごと・親の原因のどれかが仮なら、根拠に数えない
        if is_evidence(source_usable(info), s['provisional'], trouble_provisional, row['provisional']):
            evidence += 1
    conds = []
    for k in conn.execute('SELECT * FROM cause_conditions WHERE cause_id=? AND (crop_id IS NULL OR crop_id=?)',
                          (cid, crop_id if crop_id is not None else row['crop_id'])):
        d = {'field': k['field'], 'op': k['op'], 'value': k['value'], 'unit': k['unit'],
             'provisional': bool(k['provisional'])}
        if k['value'] is None:
            d['crop_value'] = _crop_value(conn, crop_id if crop_id is not None else row['crop_id'], k['field'])
        conds.append(d)
    rems = []
    for m in conn.execute('SELECT * FROM remedies WHERE cause_id=? AND (crop_id IS NULL OR crop_id=?)',
                          (cid, crop_id if crop_id is not None else row['crop_id'])):
        rems.append({'kind': m['kind'], 'text': m['text'], 'caution': m['caution'],
                     'uses_pesticide': bool(m['uses_pesticide']), 'source': source_info(conn, m['source_id'], TROUBLE_UNSOURCED),
                     'provisional': bool(m['provisional']), 'wisdom': bool(m['wisdom'])})
    out = {
        'cause': row['name'], 'category': row['category'],
        'evidence_count': evidence,                 # 根拠にできる出典の件数（仮の行・根拠に使えない出典は数えない。0なら裏付けなし）
        'sources': sources or TROUBLE_UNSOURCED,
        'provisional': bool(row['provisional']) or bool(row['tc_provisional']),
        'conditions': conds, 'remedies': rems,
    }
    # 話し言葉の言い換え（plain_texts。根拠ではない）。ある場合だけ返す。症状検索の入口にも使う（search_troubles。chunks には入れない）
    plain = _plain_texts(conn, trouble_id, cid)
    if plain:
        out['plain'] = plain
        out['plain_note'] = PLAIN_NOTE
    # 出典に書かれた言い方（「考えられている」「といわれている」など）。ある場合だけ返す
    if 'likelihood_note' in row.keys() and row['likelihood_note']:
        out['likelihood_note'] = row['likelihood_note']
    return out


# 話し言葉の文（plain_texts）を症状検索の入口に使うか。False にすると入口が切れ、従来の3つの当て方だけになる
PLAIN_SEARCH: bool = True
# 話し言葉で当たった行の点数。既存の3つの当て方（直接一致10〜・言い換え表8〜・トライグラム2〜）より低い
PLAIN_SCORE = 1
# 問いから外す語（内容を持たない語）。外した位置は区切りにする
_PLAIN_STOPWORDS = ('どうして', 'なぜ', '原因', '理由', '対策', '方法', '症状', '問題', 'について', 'とは', 'でしょうか', 'ですか',
                    'ですが', 'です', 'ます', '教えて', '知りたい', 'ください', 'どう', 'なに', '何', '時', 'とき', '場合')
# 語の終わりから外す活用語尾（長いものから）。外したあとに1文字以上残るときだけ外す
_PLAIN_TAILS = ('くなってしまう', 'くなってきた', 'くなった', 'くなる', 'くなり', 'になる', 'になった', 'ない', 'なる', 'った', 'る', 'い', 'く', 'た')
# 「〜ない」で問われたときに、文の中の語の直後に期待する悪い方向の印
_PLAIN_BAD_MARKS = ('ず', 'ない', '悪', '遅', '少な', '落ち', '不良', '低下', '止ま', '停滞')
_PLAIN_PARTICLES = 'がをはにでのともやへ'
_PLAIN_SPLIT_RE = re.compile(r'(?<=[一-龥ァ-ヴー])[がをはにでのともやへ]|[、。,.!?！？\s]+')


def _strip_particles(tok: str) -> str:
    """語の前後に余った助詞だけを落とす。語そのものの先頭・末尾の文字は削らない（「とう立ちする」はそのまま）。

    助詞だけからなる語（「は」「のは」）は空にする。語の末尾に助詞が続くとき（「枯れるのは」）は、2文字以上残る範囲で落とす。
    語の先頭の助詞は、作物名の直後のもの（「ふきの葉」の「の」）を作物名の側で一緒に外しているので、ここでは落とさない。
    """
    if all(c in _PLAIN_PARTICLES for c in tok):
        return ''
    while len(tok) > 2 and tok[-1] in _PLAIN_PARTICLES:
        tok = tok[:-1]
    return tok


def _plain_terms(conn: sqlite3.Connection, query: str) -> list[tuple[str, bool]]:
    """問いから、作物名と中身のない語を除いた内容語を [(語, 「ない」で問われたか), ...] の順で返す（照合用）。

    例：「フキの葉が枯れる原因は」→ [('葉', False), ('枯れ', False)]、「フキの芽が出ない」→ [('芽', False), ('出', True)]。
    """
    import unicodedata
    t = unicodedata.normalize('NFKC', query)
    # 作物名（別名を含む）を長いものから区切りに置き換える。直後の助詞（「ふきの」の「の」など）も一緒に外す
    try:
        aliases = sorted({r['alias'] for r in conn.execute('SELECT alias FROM crop_aliases') if len(r['alias']) >= 2},
                         key=len, reverse=True)
    except sqlite3.OperationalError:
        aliases = []
    for a in aliases:
        t = re.sub(f'{re.escape(a)}[{_PLAIN_PARTICLES}]?', '、', t)   # 作物名と直後の助詞（「フキの」の「の」）
        for v in kana_variants(a)[1:]:   # ひらがな↔カタカナの書き分け（「ふき」と「フキ」）。ひらがなの語の途中は外さない
            t = re.sub(f'(?:(?<![ぁ-ゖ])|(?<=[のとやに])){re.escape(v)}(?:[{_PLAIN_PARTICLES}]|(?![ぁ-ゖ]))', '、', t)
    for w in sorted(_PLAIN_STOPWORDS, key=len, reverse=True):
        t = t.replace(w, '、')
    terms: list[tuple[str, bool]] = []
    for tok in _PLAIN_SPLIT_RE.split(t):
        tok = _strip_particles(tok)
        if not tok:
            continue
        neg = False
        for tail in _PLAIN_TAILS:
            if tok.endswith(tail) and len(tok) > len(tail):
                neg = tail == 'ない'
                tok = tok[: -len(tail)]
                break
        terms.append((tok, neg))
    return terms


def _plain_hit(text: str, terms: list[tuple[str, bool]]) -> bool:
    """話し言葉の文（句点で区切った1文ごと）に、内容語が問いと同じ順にすべて含まれるか。

    誤当たりを減らすため：(1) すべての語が必要（1語でも欠ければ外れ）、(2) 語の順が問いと同じ（「枯れ葉」は「葉が枯れる」に当たらない）、
    (3) 内容語が1つだけなら3文字以上、2つ以上なら合計2文字以上、(4) 「出ない」のような否定の問いは、語の直後（6文字以内）に
    「ず・ない・悪・遅」などの悪い方向の印がある文だけ当てる（「芽が出るのは早まる」は外す）。
    """
    if not terms or (len(terms) == 1 and len(terms[0][0]) < 3) or sum(len(w) for w, _ in terms) < 2:
        return False
    import unicodedata
    for sent in unicodedata.normalize('NFKC', text).split('。'):
        pos = 0
        ok = True
        for w, neg in terms:
            i = sent.find(w, pos)
            if i < 0:
                ok = False
                break
            end = i + len(w)
            if neg and not any(m in sent[end:end + 6] for m in _PLAIN_BAD_MARKS):
                ok = False
                break
            pos = end
        if ok:
            return True
    return False


def _plain_by_trouble(conn: sqlite3.Connection) -> dict[int, list[dict]]:
    """照合済み（reviewed=1）の話し言葉の文を、困りごと（trouble_id）ごとにまとめる。古いDB（plain_texts がない）でも動く。"""
    try:
        rows = conn.execute(
            "SELECT tc.trouble_id, c.name AS cause, p.text, tc.locator FROM plain_texts p JOIN trouble_causes tc "
            "ON p.target_table = 'trouble_causes' AND p.target_id = tc.id JOIN causes c ON c.id = tc.cause_id "
            "WHERE p.reviewed = 1 AND p.lang = 'ja' ORDER BY tc.id").fetchall()
    except sqlite3.OperationalError:
        return {}
    out: dict[int, list[dict]] = {}
    for r in rows:
        out.setdefault(r['trouble_id'], []).append({'cause': r['cause'], 'text': r['text'], 'locator': r['locator']})
    return out


def search_troubles(conn: sqlite3.Connection, query: str, crop_id: int | None = None,
                    phase: str | None = None, limit: int = 5, crop_group: str | None = None) -> list[dict]:
    """症状の語句が質問文に含まれる（または大きく重なる）困りごとを返す。症状→原因→条件→対策→出典。

    作物が決まっていなければ、作物群（crop_group。作物群名、省略時は質問文の「葉物」「豆類」などから探す）で
    先に絞る（作物を問わない症状は残す）。件数（limit）で切るのは絞ったあと。表記ゆれは照合のときだけそろえる。
    """
    q = normalize_variants(query)
    qf = [v for v in kana_variants(q)]
    alias_forms = [normalize_variants(a) for a in trouble_alias_symptoms(conn, query)]   # 言い換え→正式な症状名
    qtri = _trigrams(q)
    sql = 'SELECT t.*, c.name AS crop_name FROM troubles t LEFT JOIN crops c ON c.id = t.crop_id WHERE 1=1'
    params: list = []
    if crop_id is not None:
        sql += ' AND (t.crop_id = ? OR t.crop_id IS NULL)'
        params.append(crop_id)
    else:
        group = resolve_crop_group(conn, crop_group) or detect_crop_group(conn, query)
        if group:
            sql += (' AND (t.crop_id IS NULL OR c.category_id = (SELECT id FROM crop_categories WHERE name = ?))')
            params.append(group)
    if phase:
        sql += ' AND t.phase = ?'
        params.append(phase)
    plain_terms = _plain_terms(conn, query) if PLAIN_SEARCH else []
    plain_map = _plain_by_trouble(conn) if plain_terms else {}
    scored: list[tuple[int, int, sqlite3.Row]] = []
    matched: dict[int, tuple[str, list[dict]]] = {}   # trouble_id -> (当たり方, 当たった話し言葉の文)
    for t in conn.execute(sql, params):
        key = _symptom_key(normalize_variants(t['symptom']))
        score = 0
        how = ''
        if len(key) >= 2 and any(key in f for f in qf):
            score = 10 + len(key)
            how = 'symptom'
        elif len(q) >= 2 and any(f in key for f in qf):
            score = 5 + len(q)
            how = 'symptom'
        elif any(len(a) >= 2 and (a in key or (len(key) >= 2 and key in a)) for a in alias_forms):
            # 言い換え表で当たったもの（直接一致よりは低い）。症状名が長いほど高くなると、「食害」ぴったりの行が
            # 「食害が最大のリスク」などより下がって件数で切られるので、当たった言い換え先の長さで点をつけ、
            # 症状名がぴったり同じものだけ1点上げる
            hit = [a for a in alias_forms if len(a) >= 2 and (a in key or (len(key) >= 2 and key in a))]
            score = 8 + max(len(a) for a in hit) + (1 if key in hit else 0)
            how = 'alias'
        else:
            shared = len(qtri & _trigrams(key))
            if shared >= 2:
                score = shared
                how = 'trigram'
        if not score and plain_map:
            # 話し言葉の入口：どの当て方にも当たらなかった行だけ、話し言葉の文で当てる（点数は最も低い）
            hits = [p for p in plain_map.get(t['id'], []) if _plain_hit(p['text'], plain_terms)]
            if hits:
                matched[t['id']] = ('plain', hits)
                scored.append((PLAIN_SCORE, t['id'], t))
                continue
        if score:
            matched[t['id']] = (how, [])
            if crop_id is not None and t['crop_id'] == crop_id:
                score += 3
            scored.append((score, t['id'], t))
    # 同点なら出典つき（provisional=0）を先に並べる（仮の行に押し出されないように）。それも同じなら登録順
    scored.sort(key=lambda x: (-x[0], bool(x[2]['provisional']), x[1]))
    out = []
    issues = load_row_issues(conn, 'crops')
    for _, _, t in scored[:limit]:
        how, plain_hits = matched.get(t['id'], ('', []))
        causes = conn.execute(
            '''SELECT c.*, tc.cause_id, MIN(tc.provisional) AS tc_provisional, MIN(tc.crop_id) AS crop_id,
                      group_concat(DISTINCT tc.likelihood_note) AS likelihood_note
               FROM trouble_causes tc JOIN causes c ON c.id = tc.cause_id
               WHERE tc.trouble_id = ? GROUP BY tc.cause_id ORDER BY tc.cause_id''', (t['id'],)).fetchall()
        # 作物の文章欄の印を引き継ぐ（文章欄から機械的に拾った仮の困りごとだけ。出典つきの行は文章欄に依らない）
        warning = crop_note_text(issues, t['crop_name'], TROUBLE_NOTE_COLS) if t['provisional'] else None
        item = {
            'symptom': t['symptom'], 'phase': t['phase'], 'crop': t['crop_name'],
            'provisional': bool(t['provisional']),
            'causes': [_cause_detail(conn, t['id'], c, crop_id if crop_id is not None else t['crop_id'],
                                     bool(t['provisional'])) for c in causes],
            'warning': warning,
            'matched_by': how,   # 'symptom'（症状名の直接一致）/ 'alias'（言い換え表）/ 'trigram'（3文字の重なり）/ 'plain'（話し言葉の文）
        }
        if plain_hits:
            item['matched_plain'] = plain_hits   # 当たった話し言葉の文（原因名・文・出典の引用箇所）。根拠は locator の原文
        for c in item['causes']:
            c['warning'] = warning
            if warning:
                c['evidence_count'] = 0   # 元の文章欄に疑いがあるので、根拠に数えない
        out.append(item)
    return out


def _fts_query(text: str) -> str | None:
    """FTS5 trigram 用の検索式。3文字ずつ切った断片のOR（質問文のどこかが重なる文章を拾う）。"""
    tri = sorted(_trigrams(text))
    if not tri:
        return None
    return ' OR '.join('"' + t.replace('"', '""') + '"' for t in tri[:40])


def _like_escape(text: str) -> str:
    """LIKE の % と _ （と \\）をふつうの文字として扱うためのエスケープ（ESCAPE '\\' と組で使う）。"""
    return text.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


def search_chunks(conn: sqlite3.Connection, query: str, crop_id: int | None = None, lang: str = 'ja',
                  limit: int = 8, sections: tuple[str, ...] | None = None) -> list[dict]:
    """chunks を全文検索して出典つきで返す。

    1回目（AND）：空白で区切った語のうち3文字以上は trigram の断片のOR（質問文のどこかが重なる文章）を語ごとに
      AND で絞る。2文字以下の語は、3文字以上の語があるときは絞り込みに使わず順位付けだけに使い（含む語が多い順）、
      3文字以上の語がないときは部分一致（LIKE。% と _ はエスケープ）のANDで絞る。
    2回目（OR）：1回目が0件なら、空白を詰めた全体の trigram のOR（3文字未満なら語ごとの部分一致のOR）に戻す
      （「連作 障害 対策」のように2文字語が並ぶ質問でも拾えるように）。
    """
    import unicodedata
    tokens = unicodedata.normalize('NFKC', query).split()
    if not tokens:
        return []
    filt = ' AND ch.lang = ?'
    params: list = [lang]
    if crop_id is not None:
        filt += ' AND (ch.crop_id = ? OR ch.crop_id IS NULL)'
        params.append(crop_id)
    if sections:
        filt += ' AND ch.section IN (' + ','.join('?' * len(sections)) + ')'
        params += list(sections)
    long_tokens = [t for t in tokens if len(t) >= 3]
    short_tokens = [t for t in tokens if len(t) < 3]

    def like_of(ts: list[str]) -> list[str]:
        return [f'%{_like_escape(t)}%' for t in ts]

    def run(match: str | None, must: list[str], rank: list[str]) -> list[sqlite3.Row]:
        """match=FTS の式（なし可）、must=すべて含む語（LIKE）、rank=含む数で並べ替えるだけの語（LIKE）。"""
        cond = ''.join(" AND ch.text LIKE ? ESCAPE '\\'" for _ in must)
        order = ('(' + ' + '.join("(ch.text LIKE ? ESCAPE '\\')" for _ in rank) + ') DESC, ') if rank else ''
        base = ('SELECT ch.*, bm25(chunks_fts) AS score FROM chunks_fts JOIN chunks ch ON ch.id = chunks_fts.rowid '
                'WHERE chunks_fts MATCH ?' if match else 'SELECT ch.*, 0 AS score FROM chunks ch WHERE 1=1')
        sql = f'{base}{filt}{cond} ORDER BY {order}score, ch.id LIMIT ?'  # noqa: S608 – 固定文字列だけを連結
        args = ([match] if match else []) + params + like_of(must) + like_of(rank) + [limit * 3]
        return conn.execute(sql, args).fetchall()

    pool = limit * 3   # 出典つきを先に並べ替えるため、多めに取ってから limit 件に絞る
    fqs = [fq for fq in (_fts_query(t) for t in long_tokens) if fq]
    if fqs:
        rows = run(' AND '.join(f'({fq})' for fq in fqs), [], short_tokens)
    else:
        rows = run(None, short_tokens, [])
    if not rows and len(tokens) > 1:
        joined = ''.join(tokens)
        fq = _fts_query(joined) if len(joined) >= 3 else None
        if fq:
            rows = run(fq, [], [])
        else:   # 全体が2文字以下：語ごとの部分一致のOR
            cond = ' OR '.join("ch.text LIKE ? ESCAPE '\\'" for _ in tokens)
            rows = conn.execute(f'SELECT ch.*, 0 AS score FROM chunks ch WHERE ({cond}){filt} ORDER BY ch.id LIMIT ?',  # noqa: S608
                                like_of(tokens) + params + [limit * 3]).fetchall()
    # 症状の言い換え（trouble_aliases）：質問に「実が割れる」などが含まれていたら、正式な症状名（裂果）を含む文章も
    # 候補に足す（OR で広げる。2文字の症状名もあるので部分一致で探す）
    syms = trouble_alias_symptoms(conn, query)
    if syms:
        cond = ' OR '.join("ch.text LIKE ? ESCAPE '\\'" for _ in syms)
        extra = conn.execute(
            f'SELECT ch.*, 0 AS score FROM chunks ch WHERE ({cond}){filt} '  # noqa: S608 – 固定文字列だけを連結
            'ORDER BY ch.has_source DESC, ch.provisional, ch.id LIMIT ?',
            [f'%{_like_escape(x)}%' for x in syms] + params + [limit * 3]).fetchall()
        seen = {r['id'] for r in rows}
        rows = list(rows) + [r for r in extra if r['id'] not in seen]
    # 同じくらい当たるなら、根拠にできる（has_source=1・provisional=0）切れ端を先に出す（元の順位は保つ安定ソート）
    # （has_source=1 は provisional=0 を含む。それ以外は元の順位のまま）
    rows = sorted(rows, key=lambda r: not r['has_source'])[:limit]
    out = []
    for r in rows:
        crop = conn.execute('SELECT name FROM crops WHERE id=?', (r['crop_id'],)).fetchone() if r['crop_id'] else None
        out.append({'crop': crop['name'] if crop else None, 'section': r['section'], 'lang': r['lang'],
                    'text': r['text'], 'source': source_info(conn, r['source_id']),
                    'provisional': bool(r['provisional']), 'has_source': bool(r['has_source']),
                    'locator': r['locator'], 'warning': r['warning']})
    return out


def storage_rows(conn: sqlite3.Connection, crop_id: int, methods: list[str] | None = None) -> list[dict]:
    sql = 'SELECT * FROM crop_storage WHERE crop_id = ?'
    params: list = [crop_id]
    if methods:
        sql += ' AND method IN (' + ','.join('?' * len(methods)) + ')'
        params += methods
    out = []
    cname = conn.execute('SELECT name FROM crops WHERE id = ?', (crop_id,)).fetchone()
    warning = crop_note_text(load_row_issues(conn, 'crops'), cname['name'] if cname else None, STORAGE_NOTE_COLS)
    for r in conn.execute(sql + ' ORDER BY id', params):
        src = source_info(conn, r['source_id'])
        out.append({'method': r['method'], 'method_label': STORAGE_METHODS.get(r['method'], r['method']),
                    'steps': r['steps'], 'duration': format_days(r['duration_min_days'], r['duration_max_days']) or None,
                    'duration_min_days': r['duration_min_days'], 'duration_max_days': r['duration_max_days'],
                    'temp_c_min': r['temp_c_min'], 'temp_c_max': r['temp_c_max'], 'caution': r['caution'],
                    'source': src, 'provisional': bool(r['provisional']),
                    'has_source': is_evidence(source_usable(src), r['provisional']) and not warning,
                    'wisdom': bool(r['wisdom']), 'warning': warning})
    return out


def method_hints(text: str) -> list[str]:
    found: list[str] = []
    for k, m in STORAGE_HINTS.items():
        if k in text and m not in found:
            found.append(m)
    return found


def ask(conn: sqlite3.Connection, query: str, crop: str | None = None, lang: str = 'ja', limit: int = 8,
        crop_group: str | None = None) -> dict:
    """質問に関連する情報を、出典つきで返す（構造化された困りごと・保存方法・関連する文章）。

    crop_group：作物群名（葉モノ野菜・豆類など）か別名（葉物・果菜・根菜・芋類など）。作物が決まらないとき、困りごとをこの群で先に絞る。
    """
    crop_row = None
    note: list[str] = []
    if crop:
        res = resolve_crop(conn, crop)
        crop_row = res['crop']
        if not crop_row:
            return {'query': query, 'error': f'Crop "{crop}" not found.', 'suggestions': res['suggestions']}
    else:
        crop_row = detect_crop(conn, query)
    crop_id = crop_row['id'] if crop_row else None
    hints = method_hints(query)
    result: dict = {'query': query, 'crop': crop_row['name'] if crop_row else None}
    if hints:
        result['storage_methods_asked'] = [STORAGE_METHODS[h] for h in hints]
    if crop_row is not None and (hints or any(k in query for k in ('保存', '日持ち', '長持ち', '何日', 'いつまで'))):
        rows = storage_rows(conn, crop_id, hints or None)
        result['storage'] = rows
        if hints and not rows:
            note.append(f'{crop_row["name"]}の「{"・".join(STORAGE_METHODS[h] for h in hints)}」の保存方法は未登録です。')
    result['troubles'] = search_troubles(conn, query, crop_id, crop_group=crop_group)
    warn = crop_group_warning(conn, crop_group)
    if warn:
        note.append(warn)
    rest = query
    if crop_row is not None:
        for a in [r['alias'] for r in conn.execute('SELECT alias FROM crop_aliases WHERE crop_id=?', (crop_id,))]:
            for v in kana_variants(a):
                rest = rest.replace(v, '')
    result['passages'] = search_chunks(conn, rest if rest.strip() else query, crop_id, lang, limit)
    if not (result['troubles'] or result.get('storage') or result['passages']):
        note.append('該当する情報がありません（データ未登録）。')
    if any(not p['has_source'] for p in result['passages']) or any(
            c['evidence_count'] == 0 for t in result['troubles'] for c in t['causes']):
        note.append('根拠にできる出典がない項目（「困りごとの出典未登録」「出典未登録」または仮の行）は、確認できていません。記事や判断の根拠にする前に原典で確かめてください。')
    if any(p.get('warning') for p in result['passages']):
        note.append('warning の付いた文章は、疑いのある値（日英の食い違いなど）を含みます。原典で確かめてください。')
    if note:
        result['note'] = note
    return result


def trouble(conn: sqlite3.Connection, query: str, crop: str | None = None, lang: str = 'ja',
            phase: str | None = None, crop_group: str | None = None) -> dict:
    """vegbook_trouble の中身。症状→原因（複数）→条件→対策→出典を返す。

    crop_group：作物群名（葉モノ野菜・豆類など）か別名（葉物・果菜・根菜・芋類など）。作物が決まらないとき、困りごとをこの群で先に絞ってから件数で切る。
    群名にも別名にも当たらないときは、絞り込みを使わず note に「作物群名が不明」の注意を返す。
    省略時は質問文の「葉物」「豆類」などの語から探す。
    """
    crop_row = None
    if crop:
        res = resolve_crop(conn, crop)
        crop_row = res['crop']
        if not crop_row:
            return {'error': f'Crop "{crop}" not found.', 'suggestions': res['suggestions']}
    else:
        crop_row = detect_crop(conn, query)
    crop_id = crop_row['id'] if crop_row else None
    troubles = search_troubles(conn, query, crop_id, phase, crop_group=crop_group)
    out: dict = {'query': query, 'crop': crop_row['name'] if crop_row else None, 'troubles': troubles}
    warn = crop_group_warning(conn, crop_group)
    if not troubles:
        out['related_passages'] = search_chunks(
            conn, query, crop_id, lang, 3, ('failure_points', 'harvest_sign', 'trouble_growing', 'trouble_postharvest'))
        out['note'] = ('該当する困りごとが登録されていません（原因とのつながりが未登録）。'
                       '関連しそうな既存の記述を related_passages に示します。')
    elif any(c['evidence_count'] == 0 for t in troubles for c in t['causes']):
        out['note'] = '根拠にできる出典がない原因（「困りごとの出典未登録」または仮の行）は、確認できていません。記事や判断の根拠にする前に原典で確かめてください。'
    if any(t.get('matched_by') == 'plain' for t in troubles):
        pn = '話し言葉の言い換えで当たった行があります。根拠は各原因の出典と引用箇所です。'
        out['note'] = f"{out['note']} {pn}" if out.get('note') else pn
    if warn:
        out['note'] = f"{out['note']} {warn}" if out.get('note') else warn
    return out
