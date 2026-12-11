# vegbook

An agricultural and home gardening crop database system. Use it as a **Claude Code MCP tool**, or as a **CLI / Python / Node.js API**.

> 日本語版 → [README.md](README.md)  
> Full usage guide → [MANUAL.en.md](MANUAL.en.md)

---

## Use cases

**"I have no idea what to plant this month."**  
→ Ask Claude Code "What vegetables do you recommend this month?" — or run `recommend` from the CLI.

**"What should I plant next to my tomatoes?"**  
→ Use `companion` (or via MCP) to instantly look up good pairings and combinations to avoid.

**"What does 'crop rotation' actually mean?"**  
→ Use `glossary` to look up agricultural terms in plain language — no prior knowledge needed.

**"I want to find easy vegetables I can grow on my balcony."**  
→ Filter with `search --environment Planter --difficulty 1` and similar combinations.

**"I want to use this data in my own app or script."**  
→ `vegbook.db` is a standard SQLite3 file. Query it directly from Python, Node.js, or any language you prefer.

Combine MCP with voice input and TTS (text-to-speech), and your AI becomes a crop-growing AI agent.
A skill that defines how the agent answers is provided at [skills/vegbook-crop-agent/SKILL.md](skills/vegbook-crop-agent/SKILL.md) (written in Japanese). For Claude Code, place it in `~/.claude/skills/vegbook-crop-agent/`.

---

## About the Data

Agricultural database built from public sources: NARO (National Agriculture and Food Research Organization), MAFF (Ministry of Agriculture, Forestry and Fisheries) extension materials, Wikipedia (CC BY-SA), and home gardening field notes.

| Table | Records |
|---|---|
| Crops | 116 varieties |
| Fertilizer links | 92 |
| Pest & control links | 62 |
| Companion plants | 161 |
| Glossary terms | 52 |

> **Known data issues (not yet fixed)**
> - `vegbook_harvest_stats` withholds values for 2014-2020 (suspected crop mix-up during import). Daikon 2007-08 and strawberry 2023 are also partly withheld.
> - `vegbook_climate` withholds values for some region-years (Kyushu North 2010/2011, Tohoku 2011, Hokkaido 2006 [precipitation] and 2011) because monthly columns appear shifted.
> - The rows in `vegbook.db` themselves are not yet corrected. Do not rely on these figures until verified against the original sources.

---

## Requirements

**As MCP (Claude Code integration)**
- Python 3.10 or later
- Claude Code
- `pip install -r requirements.txt` (installs the MCP version pinned in `requirements.txt`)

**Write tools:** `vegbook_update_crop` and `vegbook_add_companion` are disabled by default (the database is opened read-only).
To enable them, set the environment variable `VEGBOOK_ALLOW_WRITE=1` when starting the MCP server (see "Enabling write tools" in MANUAL.en.md).

**As CLI**
- Python 3.8 or later
- No additional packages needed (standard library only)

---

## Installing Python (first-time users)

### Windows

1. Go to [https://www.python.org/downloads/](https://www.python.org/downloads/)
2. Click "Download Python 3.x.x"
3. Run the installer — **check "Add Python to PATH"** before clicking Install Now
4. Verify in Command Prompt (Win+R → `cmd`):
   ```
   python --version
   ```

### macOS

Open Terminal and run:

```bash
# Via Homebrew (recommended)
brew install python

# Or download the installer from python.org
# https://www.python.org/downloads/
```

### Linux (Ubuntu / Debian)

```bash
sudo apt update && sudo apt install python3
```

---

## Setup

```bash
git clone <repository URL>
cd vegbook
python vegbook.py --help
```

> On Windows, if `python` is not recognized, try `python3` instead.

### Which script to use when

- **Everyday use**: `vegbook.py` (command line) and `mcp_server.py` (MCP server). `vegbook.db` is included, so no build is needed.
- **After editing data (`data/*.csv`)**: run `build_db.py` (rebuild `vegbook.db`) → `verify_roundtrip.py` (round-trip check) → `check_questions.py` (acceptance check), in that order. See MANUAL.en.md, section 4.
- **Importing external data**: `collect_climate.py` (JMA) and `collect_harvest.py` (e-Stat, API key required). See "Importing external data" in MANUAL.en.md, section 4.
- The old import scripts (such as `build_glossary.py`) are retired and not included in this branch. Their history is in the `2.0_in_develop` branch.

---

## Commands

### This month's recommendations

```bash
python vegbook.py recommend --lang en
python vegbook.py recommend --month 7 --lang en
```

### Search crops

```bash
# Vegetables you can sow this month
python vegbook.py search --month 5 --lang en

# Filter by category
python vegbook.py search --category "Leafy Vegetables" --lang en

# Beginner-friendly (difficulty 1)
python vegbook.py search --difficulty 1 --lang en

# Combined filters
python vegbook.py search --month 5 --category "Fruiting Vegetables" --lang en
```

Categories: `Fruiting Vegetables` `Leafy Vegetables` `Root Vegetables` `Herbs` `Legumes` `Tubers`  
Environments: `Field` `Planter` (currently the only two assigned to crops; `Balcony` `Hydroponics` `Indoors` exist as categories but return 0 results)

### Crop detail

```bash
python vegbook.py detail Tomato --lang en
python vegbook.py detail Cucumber --lang en
```

Displays: difficulty · sow/harvest months · temperature range · sunlight · watering · planter size · crop rotation · common failures · harvest sign · storage · fertilizers · pests & controls · companion plants

### Companion plants

```bash
python vegbook.py companion Tomato --lang en
python vegbook.py companion Eggplant --lang en
```

### Glossary

```bash
# Show all terms
python vegbook.py glossary --lang en

# Search by keyword
python vegbook.py glossary --term mildew --lang en
python vegbook.py glossary --term nitrogen --lang en
```

---

## Japanese output

All commands default to Japanese. Omit `--lang en` for Japanese output.

```bash
python vegbook.py recommend --month 5
python vegbook.py detail トマト
python vegbook.py companion トマト
```

---

## Database schema

```
vegbook.db (SQLite3)
├── crops              Main crop table (116 records)
├── crop_categories    Category master
├── grow_environments  Growing environment master
├── fertilizers        Fertilizer master
├── pests              Pest master
├── pest_controls      Pest control master
├── crop_fertilizers   Crop × Fertilizer (many-to-many)
├── crop_pests         Crop × Pest × Control (many-to-many)
├── companion_plants   Companion plants (self-referencing)
└── glossary           Glossary (52 terms, JP + EN)
```

Full schema → [schema.md](schema.md)

---

## vegbook 2.0

The original vegbook (version 1.0) worked as a crop field guide (varieties, growing guides, companion plants, glossary, etc.). vegbook 2.0 adds **information you can look up when something goes wrong** (symptom → cause → prevention / remedy → source) on top of it. The field guide data is kept as is.

The previous state (with the full development commit history) is forked to a separate branch, [`2.0_in_develop`](https://github.com/withagridream/vegbook/tree/2.0_in_develop).

- **When in trouble**: `vegbook_trouble` (symptom -> causes -> conditions -> remedies -> sources) and `vegbook_ask` (search related information with sources)
- **Traditional know-how**: practices such as hanging-drying daikon, storing in soil, or hanging onions can be recorded with a source (the publication and the region). Folklore without a source is not accepted
- **Sources**: a ledger in `sources` (official / research / seed company / tradition / author's articles); per-value sources in `crop_field_sources`
- **Storage**: `crop_storage` holds refrigerate / room / freeze / dry / pickle / cure / in-ground per method
- **Source of truth**: `data/*.csv` + `schema.sql`; `vegbook.db` is generated by `build_db.py` (MANUAL.en.md, section 4)
- **Plain-language paraphrases**: `data/plain_texts.csv` (table `plain_texts`) holds easier Japanese rewordings of the quoted source text. **They are paraphrases, not evidence** (the evidence is the source and quoted passage of the original row). Answers return them as `plain`, together with the quotation; they are not put into the full-text search (chunks); they are used only as one extra entry point of the symptom search (`vegbook_trouble`): reviewed rows only, ranked below direct and alias matches, flagged with `matched_by: plain`, switchable with `PLAIN_SEARCH` (the `matched_by` key stays in the result even when it is switched off). They are author-created data under CC BY 4.0. As of December 2026, every sourced cause row (`provisional=0`, 705 rows) has a plain-language paraphrase checked against the source text (provisional rows have none)
- **Acceptance check**: `check_questions.py` measures how many of the 258 questions in `data/questions.csv` can be answered

> **Note:** most trouble / cause / storage rows are **provisional rows extracted mechanically from existing text**. The original crop text was written from blanket-listed sources (ids 5-9 in the source table below), but which document and passage each row came from was not recorded. Troubles (causes and remedies) are therefore marked "困りごとの出典未登録" (no source registered for the trouble) and storage and other rows "出典未登録" (no source). Do not rely on anything marked this way until verified against the original. Rows checked against public sources (MAFF and prefectural documents) are being added gradually with a source and locator (`provisional=0`); as of December 2026 this covers 405 troubles of tomato, eggplant, cucumber, root vegetables, tubers, legumes, leafy vegetables, fruit vegetables, alliums, asparagus, mizuna, nira, garlic, myoga, molokhia, mitsuba, melon, watermelon and fuki (butterbur) and physiological disorders (nutrient deficiency cases by crop). The soil tables (pH, potting mix, NPK) exist but are empty. Never flip a provisional row to 0 to make it look sourced; read the source and enter a new row instead (the script that created the provisional rows is not in this repository). Blanket-listed sources (`usable_as_evidence=0` in `sources`) cannot back individual values.

### Data depth by crop (as of December 2026)

The counts are the number of symptom–cause links (`trouble_causes`) with a source and locator (`provisional=0`). **A higher count means a wider range of trouble questions can be answered**; it is not a ranking of correctness.

- **◎ Well covered (30+)**: tomato 81, melon 66, watermelon 52, garlic 36, negi (Welsh onion) 36, cucumber 32, nira (garlic chives) 30
- **○ Fairly covered (10–29)**: eggplant 23, strawberry 22, onion 22, green pepper 21, cabbage 21, fuki (butterbur) 21, spinach 18, daikon 18, asparagus 18, Chinese cabbage 18, myoga 13, mitsuba 12, cauliflower 11, molokhia 10, mizuna 10
- **△ Thin (1–9)**: okra, bok choy, shungiku, broccoli, carrot, potato, taro, paprika, lettuce, edamame, cherry tomato, sweet potato, komatsuna, broad bean, snow pea, sweet corn, turnip, green bean, shishito pepper
- **× No sourced rows**: the other 75 crops. Answers come from provisional rows only ("困りごとの出典未登録")

**Regional bias**: about 99% of the sourced rows (696 of 705) come from the Akita Prefecture vegetable cultivation guidelines (cold-region cropping types). In warmer regions, timing and temperature conditions may not match. For how to answer and fill gaps for thinly covered crops, see the section 「データが少ない作物のとき」 (Japanese) in `skills/vegbook-crop-agent/SKILL.md`.

---

## Disclaimer

- This database is provided as-is.
- Accuracy and currency of the data are not guaranteed. Use at your own risk for actual growing decisions.
- No commitment is made to add new crop varieties, update existing data, or fix issues. Issues and Pull Requests are welcome, but responses are not guaranteed.

---

## License

The source of truth for data sources is `data/sources.csv` (`usable_as_evidence` says whether a source may back a value). Rows with sources among troubles, causes and remedies (405 troubles) are based on pages and quoted passages of the public documents with ids 10-25.

| id | Source | Usable as evidence? |
|---|---|---|
| 10-12 | MAFF "Fruit vegetables (tomato, eggplant, cucumber): heat damage and countermeasures by production area" | Yes (with page and quoted passage) |
| 13-25 | Akita Prefecture Vegetable Cultivation Technical Guidelines (13 volumes: tomato parts 1 and 2, cucumber, root vegetables, beans, cabbage, cherry tomato, nabana, Chinese chive, melon, wild vegetables (butterbur), physiological disorders (parts 1 and 2); published on the MAFF website) | Yes (with page and quoted passage) |
| 1 | fieldfresh (schedule table; origin of sowing/harvest months) | No (no usage permission, reprint policy unchecked; to be replaced with public sources) |
| 2 | FAO Crop Information: Tomato | No (columns it covers are unidentified, license unchecked) |
| 3, 4 | JMA (climate), e-Stat (harvest statistics) | No (statistics, `kind=statistics`; no retrieval date recorded; cannot back causes, remedies, storage or crop values; Government Standard Terms of Use, original text unchecked) |
| 5-9 | NARO, MAFF, Wikipedia (CC BY-SA), FAO, home-gardening field notes (blanket mentions in README etc.) | No (cannot be tied to individual values or passages) |

**License**: code is under the MIT License; data (the author-created parts of `data/*.csv` and `vegbook.db`) is under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/ ; attribution required). See `LICENSE` for the full text. Not covered by CC BY 4.0:
- Data derived from JMA and e-Stat (`climate_monthly`, `harvest_stats`): follow their terms of use (Government Standard Terms of Use); cite the source and state that the data was processed (some values are withheld as suspected import errors).
- Sowing/harvest month data derived from fieldfresh (source id=1; 29 crops): rights unverified, to be replaced with public sources.
- FAO-derived data (source id=2): status unverified.

Code: MIT License (see `LICENSE`)
