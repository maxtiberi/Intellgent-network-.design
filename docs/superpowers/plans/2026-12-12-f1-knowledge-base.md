# F1 — Base di conoscenza SR OS 25.10.R1: piano di implementazione

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Una base di conoscenza locale SR OS 25.10.R1 (albero MD-CLI da YANG + guide di prodotto indicizzate) interrogabile da Claude Code tramite un server MCP.

**Architecture:** Un pacchetto Python `sros_agent` con una pipeline (`sros_agent.kb.*`) che scarica YANG e PDF, li trasforma in un unico file SQLite per release (tabelle YANG + chunk di documentazione con indici FTS5 e vettoriali sqlite-vec), e un server MCP (`sros_agent.server`) che espone ricerca e navigazione. Embedding calcolati in locale con Ollama.

**Tech Stack:** Python ≥3.12 (interprete gestito da `uv`), pyang 2.7.x, PyMuPDF + pymupdf4llm, sqlite3 + FTS5 + sqlite-vec 0.1.x, httpx, PyYAML, mcp ≥2.3,<3 (API `MCPServer`), pytest. Ollama con `nomic-embed-text`.

**Spec:** `docs/superpowers/specs/2026-12-12-agente-design-ipmpls-design.md` (§5.1, §5.2 strumenti di conoscenza, §6 riga F1). Le fasi F2–F5 avranno piani separati.

## Global Constraints

- Release: `25.10.r1`. Tag YANG: `sros_25.10.r1` del repo `https://github.com/nokia/7x50_YangModels`. Modulo: `YANG/nokia-combined/nokia-conf.yang`, percorsi di ricerca `YANG/` e `YANG/ietf/`.
- PDF dal Doc Center: `https://documentation.nokia.com/sr/25-10/7750-sr/pdf/<File>_25.10.R1.pdf`. **Il download avviene sul Mac** (la sandbox cloud non raggiunge il Doc Center).
- Riservatezza: `.gitignore` contiene `kb/sources/` e `kb/*.sqlite*`. Mai committare PDF, Markdown estratti o database. Repo GitHub **privato**.
- Embedding solo locali: Ollama su `http://localhost:11434`, modello `nomic-embed-text`, dimensione 768, prefissi `search_document: ` / `search_query: `.
- Il sottoalbero `configure groups` (copia speculare dell'intero albero) è escluso dalla KB.
- Ambiente: macOS + OrbStack. Nessuna dipendenza solo-Linux. Codice e identificatori in inglese; README in italiano.
- Database per release: `kb/sros-<release>.sqlite`, tabella `meta` con `release`, `built_at`, `embed_model`, `embed_dim`.

## Review Focus

1. **`configure groups group …`** rispecchia tutto l'albero: se non lo si esclude, la KB raddoppia e `lookup_command` restituisce percorsi di gruppo. Atteso: assenti. → Task 1.
2. **Python del Mac senza caricamento estensioni SQLite** (Python di sistema/python.org): sqlite-vec non si carica. Atteso: errore `KbError` che dice di usare l'interprete gestito da `uv`. → Task 2.
3. **Ollama spento o modello non scaricato**: in build atteso un errore immediato e chiaro prima di elaborare i PDF; in interrogazione `search_docs` ripiega su sola FTS con `mode="fts-only"`. → Task 6, Task 7.
4. **Query con caratteri MD-CLI** (`"Base"`, `ti-lfa`, `sr-te-lsp`, `10.0.0.1`, parentesi): non devono rompere la sintassi FTS5 MATCH. Atteso: nessuna eccezione, risultati pertinenti. → Task 2, Task 7.
5. **Guida riservata o mancante** (il Doc Center restituisce una pagina HTML di login invece del PDF) e **PDF senza segnalibri**: atteso rispettivamente "not-pdf" nel report con build che prosegue, e una sezione per pagina. → Task 4, Task 5.

---

## Struttura dei file

```
pyproject.toml  Makefile  .gitignore  .mcp.json  README.md
src/sros_agent/__init__.py
src/sros_agent/kb/config.py        # percorsi per release
src/sros_agent/kb/yang_tree.py     # parsing pyang → YangNode
src/sros_agent/kb/yang_fetch.py    # clone sparse del tag YANG
src/sros_agent/kb/db.py            # connessione, schema, insert
src/sros_agent/kb/commands.py      # resolve_mdcli, lookup_command, list_children
src/sros_agent/kb/doc_fetch.py     # download PDF da manifest
src/sros_agent/kb/pdf_extract.py   # PDF → Section ripulite
src/sros_agent/kb/chunking.py      # Section → Chunk
src/sros_agent/kb/embed.py         # Embedder, OllamaEmbedder, FakeEmbedder
src/sros_agent/kb/docs.py          # insert_chunks, search_docs, get_section
src/sros_agent/kb/build.py         # orchestrazione + CLI sros-kb
src/sros_agent/kb/eval.py          # valutazione con domande campione
src/sros_agent/server.py           # server MCP sros-agent
kb/manifests/25.10.r1.yaml         # elenco guide (versionato)
kb/eval/25.10.r1.yaml              # domande campione (versionato)
tests/fixtures/yang/YANG/nokia-combined/nokia-conf.yang   # mini modulo
tests/conftest.py                  # fixture: DB mini, PDF sintetico, FakeEmbedder
tests/test_*.py
```

Scelta mia (deviazione minima dalla §5.5 della spec): un unico pacchetto installabile invece di `kb/build/` + `mcp/sros_agent/` separati; la cartella `kb/` contiene solo dati, manifest ed eval.

---

### Task 1: Scaffold del progetto + parsing dell'albero YANG

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `README.md`, `src/sros_agent/__init__.py`, `src/sros_agent/kb/__init__.py`, `src/sros_agent/kb/config.py`, `src/sros_agent/kb/yang_tree.py`
- Create: `tests/fixtures/yang/YANG/nokia-combined/nokia-conf.yang`
- Test: `tests/test_yang_tree.py`

**Interfaces:**
- Produces:
  ```python
  @dataclass(frozen=True)
  class YangNode:
      schema_path: str          # "configure router isis loopfree-alternate ti-lfa max-sr-frr-labels"
      mdcli_path: str           # "configure router <router-name> isis <isis-instance> loopfree-alternate ti-lfa max-sr-frr-labels"
      yang_path: str            # "/nokia-conf:configure/router/isis/loopfree-alternate/ti-lfa/max-sr-frr-labels"
      parent_schema_path: str   # "" per la radice
      name: str
      kind: str                 # container | presence-container | list | leaf | leaf-list
      is_key: bool
      keys: tuple[str, ...]
      type_name: str | None     # come scritto: "uint32", "admin-state", "types-sros:admin-state"
      base_type: str | None     # tipo built-in risolto: "uint32", "enumeration", "string", …
      range: str | None         # "0..3"
      enums: tuple[str, ...]
      pattern: str | None
      default: str | None
      mandatory: bool
      units: str | None
      description: str
  def iter_nodes(module_file: Path, search_dirs: list[Path]) -> Iterator[YangNode]
  class KbError(Exception)      # in config.py, usata da tutti i moduli
  @dataclass(frozen=True)
  class ReleasePaths:            # in config.py
      release: str; root: Path
      yang_dir: Path            # root/kb/sources/yang/<release>
      pdf_dir: Path             # root/kb/sources/pdf/<release>
      sections_cache: Path      # root/kb/sources/sections/<release>
      manifest: Path            # root/kb/manifests/<release>.yaml
      eval_file: Path           # root/kb/eval/<release>.yaml
      db_path: Path             # root/kb/sros-<release>.sqlite
      module_file: Path         # yang_dir/YANG/nokia-combined/nokia-conf.yang
      search_dirs: list[Path]   # [yang_dir/YANG, yang_dir/YANG/ietf]
  def release_paths(release: str, root: Path) -> ReleasePaths
  ```

- [ ] **Step 1: Crea lo scaffold.** `pyproject.toml` (progetto `sros-agent`, layout `src/`, dipendenze dalla Tech Stack, script `sros-kb = "sros_agent.kb.build:main"` e `sros-agent = "sros_agent.server:main"`, marker pytest `slow` e `network`, default `-m "not slow and not network"`). `.gitignore` come da Global Constraints più `.venv/`, `__pycache__/`. `uv sync` deve andare a buon fine.

- [ ] **Step 2: Scrivi il mini modulo di test** `tests/fixtures/yang/YANG/nokia-combined/nokia-conf.yang`:

```yang
module nokia-conf {
  yang-version 1.1; namespace "urn:test:nokia-conf"; prefix conf;
  typedef admin-state { type enumeration { enum enable; enum disable; } }
  container configure {
    container groups { list group { key name; leaf name { type string; } leaf dummy { type string; } } }
    list router {
      key router-name;
      leaf router-name { type string; description "Router instance name"; }
      list isis {
        key isis-instance;
        leaf isis-instance { type uint32 { range "0..31"; } }
        leaf admin-state { type admin-state; default disable; description "Administrative state of IS-IS"; }
        container loopfree-alternate {
          presence "Enable LFA";
          container ti-lfa {
            leaf max-sr-frr-labels { type uint32 { range "0..3"; } default 2;
              description "Maximum number of labels the TI-LFA backup path can use"; }
          }
        }
        choice level-choice { case l1 { leaf level-1-only { type boolean; } } }
        leaf-list export-policy { type string; max-elements 5; }
      }
    }
  }
}
```

- [ ] **Step 3: Scrivi i test che falliscono** in `tests/test_yang_tree.py` (helper: `nodes = {n.schema_path: n for n in iter_nodes(FIXTURE/"YANG/nokia-combined/nokia-conf.yang", [FIXTURE/"YANG"])}`):

```python
def test_groups_subtree_excluded(nodes):
    assert not any(p.startswith("configure groups") for p in nodes)

def test_leaf_with_range_and_default(nodes):
    n = nodes["configure router isis loopfree-alternate ti-lfa max-sr-frr-labels"]
    assert (n.kind, n.base_type, n.range, n.default) == ("leaf", "uint32", "0..3", "2")
    assert n.mdcli_path == "configure router <router-name> isis <isis-instance> loopfree-alternate ti-lfa max-sr-frr-labels"
    assert n.yang_path == "/nokia-conf:configure/router/isis/loopfree-alternate/ti-lfa/max-sr-frr-labels"
    assert n.parent_schema_path == "configure router isis loopfree-alternate ti-lfa"

def test_typedef_enum_resolved(nodes):
    n = nodes["configure router isis admin-state"]
    assert (n.type_name, n.base_type, n.enums, n.default) == ("admin-state", "enumeration", ("enable", "disable"), "disable")

def test_kinds_keys_and_choice_transparency(nodes):
    assert nodes["configure router isis loopfree-alternate"].kind == "presence-container"
    assert nodes["configure router"].keys == ("router-name",)
    assert nodes["configure router router-name"].is_key is True
    assert nodes["configure router isis export-policy"].kind == "leaf-list"
    assert "configure router isis level-1-only" in nodes
    assert nodes["configure"].parent_schema_path == ""
```

- [ ] **Step 4: Verifica che falliscano.** Run: `uv run pytest tests/test_yang_tree.py -v` → FAIL (ImportError).

- [ ] **Step 5: Implementa `config.py` e `iter_nodes`.** pyang: `FileRepository(":".join(search_dirs), use_env=False)`, `Context.add_module(name, text)`, `ctx.validate()`; solleva `KbError` se `ctx.errors` contiene livelli per cui `pyang.error.is_error(level)` è vero. Visita ricorsiva di `i_children` dal modulo; `choice`/`case` sono trasparenti (non entrano nei percorsi); salta il nodo `groups` figlio diretto di `configure`. Tipi: segui la catena `type.i_typedef` fino al built-in per `base_type`; range da `type.i_type_spec` o dalla sottoistruzione `range` lungo la catena; enum dagli `enum` del tipo risolto. In `mdcli_path` ogni list è seguita da `<chiave>` per ciascuna chiave. Sul modello reale (Task 3) il parsing richiede ~8 s.

- [ ] **Step 6: Verifica che passino.** Run: `uv run pytest tests/test_yang_tree.py -v` → 4 PASS.

- [ ] **Step 7: Commit.** `git add -A && git commit -m "feat(kb): scaffold e parsing albero YANG"`

---

### Task 2: Database KB + ricerca dei comandi

**Files:**
- Create: `src/sros_agent/kb/db.py`, `src/sros_agent/kb/commands.py`
- Create: `tests/conftest.py` (fixture `mini_db`: DB temporaneo con i nodi del mini modulo)
- Test: `tests/test_db.py`, `tests/test_commands.py`

**Interfaces:**
- Consumes: `YangNode`, `iter_nodes`, `KbError` (Task 1)
- Produces:
  ```python
  def open_db(path: Path) -> sqlite3.Connection        # carica sqlite-vec; row_factory = sqlite3.Row
  def create_schema(conn, embed_dim: int = 768) -> None
  def set_meta(conn, **values: str) -> None
  def get_meta(conn) -> dict[str, str]
  def insert_yang_nodes(conn, nodes: Iterable[YangNode]) -> int
  def fts_query(text: str, mode: Literal["and", "or"]) -> str | None   # sanificazione per MATCH
  @dataclass(frozen=True)
  class Resolution: schema_path: str | None; bad_token: str | None
  def resolve_mdcli(conn, text: str) -> Resolution
  def lookup_command(conn, query: str, k: int = 20) -> list[YangNode]
  def list_children(conn, path: str) -> list[YangNode]
  ```

Schema (in `create_schema`):
- `meta(key TEXT PRIMARY KEY, value TEXT)`
- `yang_nodes(id INTEGER PRIMARY KEY, schema_path TEXT UNIQUE, mdcli_path, yang_path, parent_schema_path, name, kind, is_key INTEGER, keys TEXT /*json*/, type_name, base_type, range, enums TEXT /*json*/, pattern, default_value, mandatory INTEGER, units, description)` + indice su `parent_schema_path`
- `yang_fts USING fts5(schema_path, description, content='yang_nodes', content_rowid='id', tokenize="unicode61 tokenchars '-'")`
- `doc_chunks(id INTEGER PRIMARY KEY, chunk_id TEXT UNIQUE, guide_id, guide_title, section_number, title, page_start INTEGER, page_end INTEGER, text)`
- `doc_fts USING fts5(title, text, content='doc_chunks', content_rowid='id', tokenize="unicode61 tokenchars '-'")`
- `doc_vec USING vec0(embedding float[<embed_dim>])` con rowid = `doc_chunks.id`

- [ ] **Step 1: Scrivi i test che falliscono.**

```python
# test_db.py
def test_open_db_without_extension_support_raises(monkeypatch, tmp_path):
    # simula un Python senza enable_load_extension (i tipi built-in non si possono patchare)
    monkeypatch.setattr("sros_agent.kb.db._supports_extensions", lambda conn: False)
    with pytest.raises(KbError, match="uv"):
        open_db(tmp_path / "x.sqlite")

def test_meta_roundtrip(tmp_path):
    conn = open_db(tmp_path / "x.sqlite"); create_schema(conn)
    set_meta(conn, release="25.10.r1"); assert get_meta(conn)["release"] == "25.10.r1"

@pytest.mark.parametrize("q", ['"Base"', "ti-lfa", "sr-te-lsp (TE)", "10.0.0.1", "AND OR NOT", ""])
def test_fts_query_never_breaks_match(mini_db, q):
    expr = fts_query(q, "or")
    if expr: mini_db.execute("SELECT rowid FROM yang_fts WHERE yang_fts MATCH ?", (expr,)).fetchall()

# test_commands.py
def test_resolve_full_context_line(mini_db):
    r = resolve_mdcli(mini_db, 'configure router "Base" isis 0 loopfree-alternate ti-lfa max-sr-frr-labels 2')
    assert r == Resolution("configure router isis loopfree-alternate ti-lfa max-sr-frr-labels", None)

def test_resolve_reports_bad_token(mini_db):
    r = resolve_mdcli(mini_db, '/configure router "Base" isis 0 loopfree-alternat')
    assert r == Resolution("configure router isis", "loopfree-alternat")

def test_lookup_by_keywords(mini_db):
    hits = lookup_command(mini_db, "ti-lfa labels")
    assert hits[0].schema_path.endswith("ti-lfa max-sr-frr-labels")

def test_lookup_by_path_returns_node_then_children(mini_db):
    hits = lookup_command(mini_db, 'configure router "Base" isis 0 loopfree-alternate')
    assert hits[0].schema_path == "configure router isis loopfree-alternate"
    assert "configure router isis loopfree-alternate ti-lfa" in [h.schema_path for h in hits[1:]]

def test_list_children(mini_db):
    names = [n.name for n in list_children(mini_db, "configure router isis")]
    assert {"isis-instance", "admin-state", "loopfree-alternate", "level-1-only", "export-policy"} <= set(names)
```

- [ ] **Step 2: Verifica che falliscano.** Run: `uv run pytest tests/test_db.py tests/test_commands.py -v` → FAIL.

- [ ] **Step 3: Implementa `db.py`.** `open_db`: se `_supports_extensions(conn) -> bool` (vero se `conn.enable_load_extension(True)` riesce) è falso → `KbError("Questo Python non può caricare estensioni SQLite: usa l'interprete gestito da uv (uv python install 3.12)")`; poi `sqlite_vec.load(conn)`. `fts_query`: estrai i token con `[A-Za-z0-9_.\-]+`, scarta quelli vuoti, racchiudi ognuno tra doppi apici e uniscili con spazio (`and`) o ` OR ` (`or`); `None` se non resta nulla.

- [ ] **Step 4: Implementa `commands.py`.** `resolve_mdcli`: tokenizza con `shlex.split`, togli lo `/` iniziale; avanza nel percorso se `percorso + " " + token` esiste in `yang_nodes`; dopo essere entrato in una list salta esattamente `len(keys)` token (valori di chiave); arrivato a un leaf/leaf-list, i token restanti sono valori e la risoluzione termina; il primo token non risolvibile è `bad_token`. `lookup_command`: se la query inizia con `configure` o `/configure` → nodo risolto + figli diretti (massimo `k`); altrimenti FTS su `yang_fts` in modalità `and`, poi `or` se vuota, ordinata per `bm25` e a parità per lunghezza di `schema_path`. `list_children`: risolve `path`, poi `WHERE parent_schema_path = ?` ordinato per `id`.

- [ ] **Step 5: Verifica che passino.** Run: `uv run pytest tests/test_db.py tests/test_commands.py -v` → tutti PASS.

- [ ] **Step 6: Commit.** `git commit -am "feat(kb): schema SQLite e ricerca comandi MD-CLI"`

---

### Task 3: Download YANG 25.10.r1 + test sul modello reale

**Files:**
- Create: `src/sros_agent/kb/yang_fetch.py`
- Test: `tests/test_yang_real.py` (marker `network` e `slow`)

**Interfaces:**
- Consumes: `ReleasePaths`, `iter_nodes`
- Produces: `def fetch_yang(paths: ReleasePaths) -> Path` (restituisce `paths.module_file`; non fa nulla se esiste già)

- [ ] **Step 1: Scrivi il test che fallisce.**

```python
@pytest.mark.network
@pytest.mark.slow
def test_real_nokia_conf_25_10_r1(tmp_path):
    paths = release_paths("25.10.r1", tmp_path)
    nodes = {n.schema_path: n for n in iter_nodes(fetch_yang(paths), paths.search_dirs)}
    ti = nodes["configure router isis loopfree-alternate ti-lfa max-sr-frr-labels"]
    assert (ti.range, ti.default, ti.base_type) == ("0..3", "2", "uint32")
    assert nodes["configure router"].keys == ("router-name",)
    assert len(nodes) > 20000
    assert not any(p.startswith("configure groups") for p in nodes)
```

- [ ] **Step 2: Verifica che fallisca.** Run: `uv run pytest -m network tests/test_yang_real.py -v` → FAIL (ImportError).

- [ ] **Step 3: Implementa `fetch_yang`.** `git clone --depth 1 --branch sros_<release> --filter=blob:none --no-checkout <repo> <yang_dir>`, poi `git sparse-checkout set --no-cone 'YANG/*.yang' 'YANG/ietf/' 'YANG/nokia-combined/nokia-conf.yang'` e `git checkout`. Se `git` fallisce → `KbError` con l'output di stderr.

- [ ] **Step 4: Verifica che passi.** Run: `uv run pytest -m network tests/test_yang_real.py -v` → PASS (circa 1–2 minuti).

- [ ] **Step 5: Commit.** `git commit -am "feat(kb): download YANG sros_25.10.r1"`

---

### Task 4: Manifest delle guide + download dei PDF

**Files:**
- Create: `kb/manifests/25.10.r1.yaml`, `src/sros_agent/kb/doc_fetch.py`
- Test: `tests/test_doc_fetch.py`

**Interfaces:**
- Produces:
  ```python
  @dataclass(frozen=True)
  class Guide: id: str; title: str; file: str
  @dataclass(frozen=True)
  class Manifest: release: str; base_url: str; guides: list[Guide]
  def load_manifest(path: Path) -> Manifest
  @dataclass
  class FetchReport: downloaded: list[str]; present: list[str]; missing: list[tuple[str, str]]   # (guide_id, "404" | "not-pdf" | "error: …")
  def fetch_guides(manifest: Manifest, dest: Path, client: httpx.Client | None = None) -> FetchReport
  ```

Contenuto del manifest (`base_url: https://documentation.nokia.com/sr/25-10/7750-sr/pdf/`). I nomi segnati ✓ seguono lo schema verificato su altre release; gli altri sono candidati e il report dirà quali correggere:

| id | title | file |
|---|---|---|
| mdcli-user | MD-CLI User Guide | `MD-CLI_User_Guide_25.10.R1.pdf` ✓ |
| mdcli-cmdref | MD-CLI Command Reference Guide | `MD-CLI_Command_Reference_Guide_25.10.R1.pdf` |
| basic-system | Basic System Configuration Guide | `Basic_System_Configuration_Guide_25.10.R1.pdf` ✓ |
| system-mgmt | System Management Guide | `System_Management_Guide_25.10.R1.pdf` ✓ |
| interface | Interface Configuration Guide | `Interface_Configuration_Guide_25.10.R1.pdf` |
| router | Router Configuration Guide | `Router_Configuration_Guide_25.10.R1.pdf` |
| unicast-routing | Unicast Routing Protocols Guide | `Unicast_Routing_Protocols_Guide_25.10.R1.pdf` |
| mpls | MPLS Guide | `MPLS_Guide_25.10.R1.pdf` |
| segment-routing | Segment Routing and PCE User Guide | `Segment_Routing_and_PCE_User_Guide_25.10.R1.pdf` |
| services-overview | Services Overview Guide | `Services_Overview_Guide_25.10.R1.pdf` |
| l2-services | Layer 2 Services and EVPN Guide | `Layer_2_Services_and_EVPN_Guide_25.10.R1.pdf` |
| l3-services | Layer 3 Services Guide | `Layer_3_Services_Guide_25.10.R1.pdf` |
| multicast | Multicast Routing Guide | `Multicast_Routing_Guide_25.10.R1.pdf` |
| qos | Quality of Service Guide | `Quality_of_Service_Guide_25.10.R1.pdf` |
| oam | OAM and Diagnostics Guide | `OAM_and_Diagnostics_Guide_25.10.R1.pdf` |
| services-config-ref | Services Configuration Reference Guide | `Services_Configuration_Reference_Guide_25.10.R1.pdf` |
| advanced-config | Advanced Configuration Guide – MD-CLI | `Advanced_Configuration_Guide_MD-CLI_25.10.R1.pdf` |
| sr-sim | SR-SIM Installation, Setup, and Deployment Guide | `SR-SIM_Installation_and_Setup_Guide_25.10.R1.pdf` ✓ |

- [ ] **Step 1: Scrivi i test che falliscono** con `httpx.MockTransport`: `a.pdf` → 200 con corpo `b"%PDF-1.7 …"`, `b.pdf` → 404, `c.pdf` → 200 `text/html` (pagina di login), `d.pdf` già presente in `dest`.

```python
def test_fetch_report(tmp_path):
    (tmp_path / "d.pdf").write_bytes(b"%PDF-1.7 old")
    rep = fetch_guides(manifest_abcd, tmp_path, client=httpx.Client(transport=mock))
    assert rep.downloaded == ["a"] and rep.present == ["d"]
    assert sorted(rep.missing) == [("b", "404"), ("c", "not-pdf")]
    assert not (tmp_path / "c.pdf").exists()

def test_load_real_manifest():
    m = load_manifest(Path("kb/manifests/25.10.r1.yaml"))
    assert m.release == "25.10.r1" and len(m.guides) == 18
```

- [ ] **Step 2: Verifica che falliscano.** Run: `uv run pytest tests/test_doc_fetch.py -v` → FAIL.

- [ ] **Step 3: Implementa `doc_fetch.py` e scrivi il manifest.** Un file è considerato PDF solo se il corpo inizia con `%PDF`; scrittura su `<file>.part` seguita da rinomina; timeout di 120 s; i file presenti non vengono riscaricati.

- [ ] **Step 4: Verifica che passino.** Run: `uv run pytest tests/test_doc_fetch.py -v` → PASS.

- [ ] **Step 5: Commit.** `git commit -am "feat(kb): manifest guide 25.10.r1 e download PDF"`

---

### Task 5: Estrazione delle sezioni dai PDF

**Files:**
- Create: `src/sros_agent/kb/pdf_extract.py`
- Modify: `tests/conftest.py` (fixture `sample_pdf`)
- Test: `tests/test_pdf_extract.py`

**Interfaces:**
- Produces:
  ```python
  @dataclass(frozen=True)
  class Section: guide_id: str; guide_title: str; section_number: str | None; title: str
                 page_start: int; page_end: int; text: str     # pagine 1-based
  def extract_sections(pdf: Path, guide_id: str, guide_title: str) -> list[Section]
  def clean_page_texts(pages: list[str]) -> list[str]
  ```

Fixture `sample_pdf` (generata con PyMuPDF in `conftest.py`): 3 pagine, ognuna con intestazione `SPACER TEXT` e piè di pagina `© 2025 Nokia. Use subject to Terms available at: www.nokia.com/terms.`. Corpo pagina 1: `1 Getting started` / `Intro text alpha.` / `1.1 About this guide` / `This guide describes MD-CLI.`; pagina 2: `2 IS-IS` / `IS-IS overview beta.`; pagina 3: `2.3 TI-LFA` / `Use max-sr-frr-labels to limit the backup path.`. TOC: `[[1,"1 Getting started",1],[2,"1.1 About this guide",1],[1,"2 IS-IS",2],[2,"2.3 TI-LFA",3]]`. Fixture `sample_pdf_no_toc`: stesso contenuto senza TOC.

- [ ] **Step 1: Scrivi i test che falliscono.**

```python
def test_sections_follow_toc(sample_pdf):
    s = {x.title: x for x in extract_sections(sample_pdf, "g", "Guide")}
    assert list(s) == ["Getting started", "About this guide", "IS-IS", "TI-LFA"]
    assert s["TI-LFA"].section_number == "2.3" and s["TI-LFA"].page_start == 3
    assert "alpha" in s["Getting started"].text and "describes MD-CLI" not in s["Getting started"].text
    assert "describes MD-CLI" in s["About this guide"].text

def test_boilerplate_removed(sample_pdf):
    for x in extract_sections(sample_pdf, "g", "Guide"):
        assert "SPACER TEXT" not in x.text and "Use subject to Terms" not in x.text

def test_no_toc_falls_back_to_pages(sample_pdf_no_toc):
    s = extract_sections(sample_pdf_no_toc, "g", "Guide")
    assert [x.title for x in s] == ["Page 1", "Page 2", "Page 3"] and s[0].section_number is None
```

- [ ] **Step 2: Verifica che falliscano.** Run: `uv run pytest tests/test_pdf_extract.py -v` → FAIL.

- [ ] **Step 3: Implementa.** Testo per pagina con `pymupdf4llm.to_markdown(doc, page_chunks=True)`. `clean_page_texts` rimuove le righe che corrispondono a `SPACER TEXT`, `© \d{4} Nokia`, `Use subject to Terms available at`, `3HE \d{5} \w+ TQZZA` e, se il documento ha almeno 3 pagine, le righe identiche presenti in almeno il 60% delle pagine. Sezioni dalle voci di `doc.get_toc()`: il titolo `^(\d+(?:\.\d+)*)\s+(.*)$` dà numero e titolo. Ogni sezione va dalla riga del proprio titolo (cercata nella pagina dopo aver tolto `#`, `*` e spazi) fino al titolo della voce successiva; se il titolo non si trova, si parte dall'inizio pagina.

- [ ] **Step 4: Verifica che passino.** Run: `uv run pytest tests/test_pdf_extract.py -v` → PASS.

- [ ] **Step 5: Commit.** `git commit -am "feat(kb): estrazione sezioni dai PDF"`

---

### Task 6: Chunking, embedding e indicizzazione dei documenti

**Files:**
- Create: `src/sros_agent/kb/chunking.py`, `src/sros_agent/kb/embed.py`, `src/sros_agent/kb/docs.py` (solo `insert_chunks`)
- Test: `tests/test_chunking.py`, `tests/test_embed.py`, `tests/test_docs_insert.py`

**Interfaces:**
- Consumes: `Section` (Task 5), `open_db`/`create_schema` (Task 2)
- Produces:
  ```python
  @dataclass(frozen=True)
  class Chunk: chunk_id: str; guide_id: str; guide_title: str; section_number: str | None
               title: str; page_start: int; page_end: int; text: str
  def chunk_sections(sections: list[Section], max_chars: int = 6000, overlap: int = 500) -> list[Chunk]
  class EmbedderUnavailable(KbError)
  class Embedder(Protocol):
      model: str; dim: int
      def check(self) -> None                                  # solleva EmbedderUnavailable
      def embed_documents(self, texts: list[str]) -> list[list[float]]
      def embed_query(self, text: str) -> list[float]
  class OllamaEmbedder:   # __init__(self, url="http://localhost:11434", model="nomic-embed-text", dim=768, client: httpx.Client | None = None)
  class FakeEmbedder:     # dim=768; vettore normalizzato dei conteggi dei token (hash del token mod 768)
  def insert_chunks(conn, chunks: list[Chunk], embedder: Embedder, batch_size: int = 32) -> int
  ```

- [ ] **Step 1: Scrivi i test che falliscono.** In `conftest.py` aggiungi l'helper `sec(text="…", number="2.3", page=1, title="TI-LFA")` che crea una `Section` della guida `g`, e la fixture `three_sections` (tre sezioni brevi, una che contiene "ti-lfa").

```python
def test_short_section_single_chunk():
    c = chunk_sections([sec(text="x" * 100, number="2.3")])
    assert len(c) == 1 and c[0].chunk_id == "g:2.3:0"

def test_long_section_split_with_overlap():
    c = chunk_sections([sec(text="word " * 3000)], max_chars=6000, overlap=500)
    assert len(c) == 3 and all(len(x.text) <= 6000 for x in c)
    assert c[0].text[-400:] in c[1].text            # sovrapposizione mantenuta
    assert c[0].title == c[1].title                 # metadati ereditati

def test_no_number_uses_page_in_id():
    assert chunk_sections([sec(number=None, page=7)])[0].chunk_id == "g:p7:0"

def test_ollama_prefixes_and_errors():
    seen = []
    def handler(req):
        seen.append(json.loads(req.content))
        return httpx.Response(200, json={"embeddings": [[0.0] * 768]})
    e = OllamaEmbedder(client=httpx.Client(transport=httpx.MockTransport(handler)))
    e.embed_query("ti-lfa")
    assert seen[0]["input"] == ["search_query: ti-lfa"] and seen[0]["model"] == "nomic-embed-text"
    def refuse(req): raise httpx.ConnectError("connection refused")
    down = OllamaEmbedder(client=httpx.Client(transport=httpx.MockTransport(refuse)))
    with pytest.raises(EmbedderUnavailable, match="ollama"):
        down.check()

def test_insert_chunks_fills_all_tables(tmp_path):
    conn = open_db(tmp_path / "k.sqlite"); create_schema(conn)
    n = insert_chunks(conn, chunk_sections(three_sections), FakeEmbedder())
    assert n == 3
    for t in ("doc_chunks", "doc_vec"):
        assert conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] == 3
    assert conn.execute("SELECT count(*) FROM doc_fts WHERE doc_fts MATCH '\"ti-lfa\"'").fetchone()[0] >= 1
```

- [ ] **Step 2: Verifica che falliscano.** Run: `uv run pytest tests/test_chunking.py tests/test_embed.py tests/test_docs_insert.py -v` → FAIL.

- [ ] **Step 3: Implementa.** Chunking: le sezioni fino a `max_chars` restano intere; quelle più lunghe si tagliano a finestre di `max_chars` con passo `max_chars - overlap`, spezzando sull'ultimo spazio o a capo. `OllamaEmbedder`: `POST /api/embed` con `{"model", "input": [...]}` e risposta `embeddings`; prefisso `search_document: ` per i documenti e `search_query: ` per le query. `check()` fa un embed di prova e trasforma errori di connessione e HTTP 404 in `EmbedderUnavailable` con un messaggio che contiene "ollama" e il comando `ollama pull nomic-embed-text`. `insert_chunks`: per ogni batch inserisce in `doc_chunks`, `doc_fts` e `doc_vec` (`serialize_float32` di sqlite-vec) nella stessa transazione.

- [ ] **Step 4: Verifica che passino.** Run: come sopra → PASS.

- [ ] **Step 5: Commit.** `git commit -am "feat(kb): chunking, embedding locali e indicizzazione documenti"`

---

### Task 7: Ricerca ibrida nei documenti

**Files:**
- Modify: `src/sros_agent/kb/docs.py`
- Test: `tests/test_docs_search.py`

**Interfaces:**
- Consumes: `insert_chunks`, `Embedder`, `EmbedderUnavailable`, `fts_query`
- Produces:
  ```python
  @dataclass(frozen=True)
  class DocHit: chunk_id: str; guide_id: str; guide_title: str; section_number: str | None
                title: str; page_start: int; snippet: str; score: float; mode: str   # "hybrid" | "fts-only"
  def search_docs(conn, embedder: Embedder | None, query: str, guide: str | None = None, k: int = 8) -> list[DocHit]
  def get_section(conn, chunk_id: str) -> dict | None   # tutti i campi di doc_chunks
  ```

- [ ] **Step 1: Scrivi i test che falliscono** (fixture `docs_db`: KB con chunk delle guide `unicast-routing` (sezioni su TI-LFA e su IS-IS levels) e `l3-services` (sezione su VPRN route distinguisher), indicizzati con `FakeEmbedder`).

```python
def test_hybrid_finds_ti_lfa(docs_db):
    hits = search_docs(docs_db, FakeEmbedder(), "ti-lfa backup path labels")
    assert hits[0].title == "TI-LFA" and hits[0].mode == "hybrid"

def test_guide_filter(docs_db):
    assert {h.guide_id for h in search_docs(docs_db, FakeEmbedder(), "route", guide="l3-services")} == {"l3-services"}

def test_fallback_when_embedder_down(docs_db):
    class Down(FakeEmbedder):
        def embed_query(self, text): raise EmbedderUnavailable("ollama down")
    hits = search_docs(docs_db, Down(), "ti-lfa")
    assert hits and all(h.mode == "fts-only" for h in hits)

@pytest.mark.parametrize("q", ['"Base"', "sr-te-lsp (TE)", "10.0.0.1", ""])
def test_odd_queries_do_not_raise(docs_db, q):
    search_docs(docs_db, FakeEmbedder(), q)

def test_get_section_roundtrip(docs_db):
    cid = search_docs(docs_db, FakeEmbedder(), "ti-lfa")[0].chunk_id
    assert "max-sr-frr-labels" in get_section(docs_db, cid)["text"]
    assert get_section(docs_db, "nope") is None
```

- [ ] **Step 2: Verifica che falliscano.** Run: `uv run pytest tests/test_docs_search.py -v` → FAIL.

- [ ] **Step 3: Implementa `search_docs`.** Prende i primi 50 risultati FTS (`fts_query(q, "or")`, ordinati per `bm25`) e i primi 50 KNN da `doc_vec` (`embedding MATCH ? AND k = 50`) e li fonde con RRF: `score = Σ 1/(60 + rank)`. Il filtro `guide` si applica dopo la fusione, ripetendo con limiti più alti se restano meno di `k` risultati. `embedder` None o `EmbedderUnavailable` → solo FTS, `mode="fts-only"`. Query vuota → `[]`. `snippet` = primi 400 caratteri del chunk.

- [ ] **Step 4: Verifica che passino.** Run: `uv run pytest tests/test_docs_search.py -v` → PASS.

- [ ] **Step 5: Commit.** `git commit -am "feat(kb): ricerca ibrida FTS+vettoriale nei documenti"`

---

### Task 8: Build della KB e CLI `sros-kb`

**Files:**
- Create: `src/sros_agent/kb/build.py`, `Makefile`
- Test: `tests/test_build.py`

**Interfaces:**
- Consumes: tutto quanto definito nei Task 1–7
- Produces:
  ```python
  @dataclass
  class BuildReport: release: str; yang_nodes: int; guides_indexed: list[str]
                     guides_missing: list[str]; chunks: int; seconds: float
  def build_kb(release: str, root: Path, embedder: Embedder | None, skip_docs: bool = False) -> BuildReport
  def main(argv: list[str] | None = None) -> int
  # sottocomandi: sros-kb fetch-docs --release R | sros-kb build --release R [--skip-docs] | sros-kb eval --release R
  ```

- [ ] **Step 1: Scrivi i test che falliscono.** Fixture `kb_root`: `tmp_path` con il mini modulo YANG copiato in `kb/sources/yang/25.10.r1/YANG/nokia-combined/nokia-conf.yang` (così `fetch_yang` non scarica nulla), `sample_pdf` copiato in `kb/sources/pdf/25.10.r1/` come `MPLS_Guide_25.10.R1.pdf`, e un manifest con due guide (mpls e una assente).

```python
def test_build_end_to_end(kb_root):
    rep = build_kb("25.10.r1", kb_root, FakeEmbedder())
    assert rep.yang_nodes > 10 and rep.guides_indexed == ["mpls"] and rep.guides_missing == ["unicast-routing"]
    conn = open_db(kb_root / "kb/sros-25.10.r1.sqlite")
    assert get_meta(conn)["release"] == "25.10.r1" and get_meta(conn)["embed_model"] == FakeEmbedder().model
    assert lookup_command(conn, "ti-lfa labels")[0].name == "max-sr-frr-labels"
    assert search_docs(conn, FakeEmbedder(), "ti-lfa")[0].guide_id == "mpls"

def test_rebuild_is_atomic_and_uses_cache(kb_root):
    build_kb("25.10.r1", kb_root, FakeEmbedder())
    reader = open_db(kb_root / "kb/sros-25.10.r1.sqlite")                 # connessione aperta, come il server MCP
    build_kb("25.10.r1", kb_root, FakeEmbedder())
    assert reader.execute("SELECT count(*) FROM yang_nodes").fetchone()[0] > 10
    assert any((kb_root / "kb/sources/sections/25.10.r1").glob("*.json"))

def test_build_fails_fast_when_ollama_down(kb_root):
    class Down(FakeEmbedder):
        def check(self): raise EmbedderUnavailable("ollama down")
    with pytest.raises(EmbedderUnavailable):
        build_kb("25.10.r1", kb_root, Down())
    assert not (kb_root / "kb/sros-25.10.r1.sqlite").exists()

def test_skip_docs_needs_no_embedder(kb_root):
    assert build_kb("25.10.r1", kb_root, None, skip_docs=True).chunks == 0
```

- [ ] **Step 2: Verifica che falliscano.** Run: `uv run pytest tests/test_build.py -v` → FAIL.

- [ ] **Step 3: Implementa `build_kb` e `main`.** Ordine: `embedder.check()` per primo (se servono i documenti), poi `fetch_yang`, poi scrittura su `db_path.with_suffix(".sqlite.tmp")`: schema, meta, nodi YANG. Per ogni PDF in `pdf_dir`: il titolo viene dal manifest; un PDF non elencato usa come id lo stem in minuscolo. Le sezioni vengono messe in cache in `sections_cache/<guide_id>.json`, riusata se più recente del PDF. Seguono chunk e `insert_chunks`. Alla fine `os.replace` sul file definitivo. `guides_missing` = guide del manifest senza PDF. `main` stampa il report in forma leggibile ed esce con 1 su `KbError`. Il `Makefile` ha i target `test`, `test-all` (include `slow`/`network`), `docs` (fetch-docs), `kb` (build) ed `eval`, con `RELEASE ?= 25.10.r1`.

- [ ] **Step 4: Verifica che passino.** Run: `uv run pytest tests/test_build.py -v` → PASS.

- [ ] **Step 5: Commit.** `git commit -am "feat(kb): build atomica della KB e CLI sros-kb"`

---

### Task 9: Server MCP `sros-agent` + registrazione in Claude Code

**Files:**
- Create: `src/sros_agent/server.py`, `.mcp.json`
- Modify: `README.md` (setup: `uv sync`, `ollama pull nomic-embed-text`, `make docs kb`, avvio di Claude Code nella cartella)
- Test: `tests/test_server.py`

**Interfaces:**
- Consumes: `open_db`, `get_meta`, `lookup_command`, `list_children`, `resolve_mdcli`, `search_docs`, `get_section`, `OllamaEmbedder`
- Produces:
  ```python
  def create_server(db_path: Path, embedder: Embedder | None) -> MCPServer   # from mcp.server import MCPServer
  def main() -> None   # SROS_KB_DB (default kb/sros-25.10.r1.sqlite), OLLAMA_URL; run("stdio")
  ```
  Strumenti MCP (restituiscono dati serializzabili in JSON):
  | Nome | Parametri | Ritorno |
  |---|---|---|
  | `kb_info` | — | `{release, built_at, embed_model, yang_nodes, doc_chunks, guides}` |
  | `search_docs` | `query: str, guide: str \| None = None, k: int = 8` | lista di `DocHit` come dict |
  | `get_section` | `chunk_id: str` | dict, oppure `{"error": "not found"}` |
  | `lookup_command` | `query: str, k: int = 20` | lista di `YangNode` come dict |
  | `list_children` | `path: str` | `{"resolved": schema_path, "bad_token": …, "children": [...]}` |

  Le descrizioni degli strumenti dicono esplicitamente che la KB riguarda **SR OS 25.10.R1** e che i percorsi accettano la sintassi MD-CLI full-context.

`.mcp.json`:
```json
{"mcpServers": {"sros-agent": {"command": "uv", "args": ["run", "sros-agent"],
  "env": {"SROS_KB_DB": "kb/sros-25.10.r1.sqlite"}}}}
```

- [ ] **Step 1: Scrivi i test che falliscono.** In `conftest.py` aggiungi la fixture `built_kb`, che esegue `build_kb("25.10.r1", kb_root, FakeEmbedder())` e restituisce il percorso del DB. I test usano `FakeEmbedder`.

```python
async def test_tools_listed(built_kb):
    names = {t.name for t in await create_server(built_kb, FakeEmbedder()).list_tools()}
    assert names == {"kb_info", "search_docs", "get_section", "lookup_command", "list_children"}

async def test_kb_info_reports_release(built_kb):
    out = await call(create_server(built_kb, FakeEmbedder()), "kb_info", {})
    assert out["release"] == "25.10.r1" and out["yang_nodes"] > 10

async def test_list_children_with_bad_token(built_kb):
    out = await call(create_server(built_kb, FakeEmbedder()), "list_children",
                     {"path": 'configure router "Base" isis 0 loopfree-alternat'})
    assert out["resolved"] == "configure router isis" and out["bad_token"] == "loopfree-alternat"

def test_missing_db_gives_clear_error(tmp_path):
    with pytest.raises(KbError, match="make kb"):
        create_server(tmp_path / "none.sqlite", None)
```
(`call` è un helper in `conftest.py` che esegue `server.call_tool(name, args)` e decodifica il JSON del risultato.)

- [ ] **Step 2: Verifica che falliscano.** Run: `uv run pytest tests/test_server.py -v` → FAIL.

- [ ] **Step 3: Implementa `server.py` e `.mcp.json`; aggiorna il README.** Se il DB manca → `KbError("KB non trovata: … — esegui `make kb`")`. In `main`: `OllamaEmbedder` senza `check()` bloccante (la ricerca ripiega su FTS da sola).

- [ ] **Step 4: Verifica che passino.** Run: `uv run pytest tests/test_server.py -v` → PASS. Poi `uv run pytest` → tutta la suite PASS.

- [ ] **Step 5: Commit.** `git commit -am "feat: server MCP sros-agent e registrazione Claude Code"`

---

### Task 10: KB reale sul Mac + valutazione di accettazione F1

**Files:**
- Create: `kb/eval/25.10.r1.yaml`, `src/sros_agent/kb/eval.py`
- Test: `tests/test_eval.py`

**Interfaces:**
- Consumes: `lookup_command`, `search_docs`, `release_paths`
- Produces:
  ```python
  @dataclass
  class EvalResult: command_hits: int; command_total: int; doc_hits: int; doc_total: int; failures: list[str]
  def run_eval(conn, embedder: Embedder | None, eval_file: Path) -> EvalResult
  ```
  Formato di `kb/eval/25.10.r1.yaml`:
  ```yaml
  commands:   # successo se expect è in lookup_command(q)[:5] (per schema_path)
    - {q: "ti-lfa max-sr-frr-labels", expect: "configure router isis loopfree-alternate ti-lfa max-sr-frr-labels"}
  docs:       # successo se un risultato di search_docs(q)[:5] ha guide_id in expect_guides e contiene tutti gli expect_terms
    - {q: "TI-LFA backup path computation with segment routing in IS-IS", expect_guides: [unicast-routing, segment-routing], expect_terms: ["ti-lfa"]}
  ```

**Criterio di "fatto" (dalla spec, riga F1; soglie scelte da me):** 20 domande, 10 sui comandi e 10 sui documenti. Comandi 10/10; documenti almeno 9/10 nei primi 5 risultati. Ogni fallimento viene rivisto con Massimiliano.

- [ ] **Step 1: Scrivi il test che fallisce** su `docs_db`/`mini_db` con un file eval sintetico di 2+2 voci: `run_eval` conta correttamente successi e fallimenti, e `failures` contiene la `q` delle voci fallite.

- [ ] **Step 2: Verifica che fallisca, implementa `run_eval` e il sottocomando `sros-kb eval`, poi verifica che passi.** Run: `uv run pytest tests/test_eval.py -v` → PASS. Commit: `git commit -am "feat(kb): valutazione con domande campione"`

- [ ] **Step 3: Costruisci la KB reale sul Mac.** Run: `ollama pull nomic-embed-text && make docs && make kb`. Atteso: il report di `fetch-docs` elenca le guide scaricate; per ogni guida in `missing`, correggi il nome nel manifest dopo averlo verificato sul Doc Center, oppure scarica il PDF a mano in `kb/sources/pdf/25.10.r1/`, e ripeti. Il report di build deve mostrare `yang_nodes > 20000` e 18 guide indicizzate.

- [ ] **Step 4: Scrivi le 20 domande** in `kb/eval/25.10.r1.yaml`. Comandi: TI-LFA `max-sr-frr-labels` (verificato), IS-IS segment-routing, IS-IS interface, MPLS LSP, SR-TE LSP, LDP interface-parameters, BGP neighbor, VPRN bgp-evpn mpls, Epipe, QoS sap-ingress. Documenti: un argomento per ciascuna guida principale (IS-IS/TI-LFA, SR-TE e PCE, RSVP-TE, LDP, BGP route reflector, VPRN, EVPN-MPLS, VPLS, QoS, OAM lsp-ping). Prima di salvare, conferma ogni `expect` dei comandi con `uv run sros-kb` / `list_children`: un `expect` sbagliato è un errore del file eval, non della KB.

- [ ] **Step 5: Esegui la valutazione.** Run: `make eval`. Atteso: `commands 10/10`, `docs ≥ 9/10`. Se non ci arrivi, intervieni nell'ordine su pulizia del testo (Task 5), dimensione dei chunk (Task 6) e peso FTS/vettoriale (Task 7), poi ripeti.

- [ ] **Step 6: Prova da Claude Code.** Apri Claude Code nella cartella del repo, verifica che il server `sros-agent` sia attivo e chiedi: "Come configuro TI-LFA su IS-IS con segment routing in SR OS 25.10? Dammi i comandi MD-CLI." Atteso: Claude usa `search_docs` e `lookup_command`, cita guida e sezione, e i percorsi proposti risolvono senza `bad_token` in `list_children`.

- [ ] **Step 7: Commit.** `git add kb/eval kb/manifests && git commit -m "test(kb): accettazione F1 su SR OS 25.10.R1"`
