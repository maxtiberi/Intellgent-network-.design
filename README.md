# sros-agent

Base di conoscenza locale **Nokia SR OS 25.10.R1** e server MCP per un agente di design di rete IP/MPLS basato su Claude Code.

- **Albero dei comandi MD-CLI** dai modelli YANG ufficiali (`nokia/7x50_YangModels`, tag `sros_25.10.r1`): tipi, valori ammessi, default, descrizioni.
- **Guide di prodotto 25.10.R1** (PDF del Doc Center) indicizzate per parole chiave e per significato, con embedding calcolati in locale da Ollama.
- **Server MCP `sros-agent`** con gli strumenti `kb_info`, `search_docs`, `get_section`, `lookup_command`, `list_children`.

> **Riservatezza.** La documentazione Nokia è proprietaria: PDF, testi estratti e database restano in locale (`kb/sources/` e `kb/*.sqlite` sono esclusi da git). Il repository deve restare **privato**.

## Requisiti (Mac)

- [uv](https://docs.astral.sh/uv/) — usa il suo interprete Python (quello di sistema non carica le estensioni SQLite)
- [Ollama](https://ollama.com) con il modello di embedding: `ollama pull nomic-embed-text`
- `git`

## Setup

```bash
uv sync                 # dipendenze
make docs               # scarica i PDF 25.10.R1 in kb/sources/pdf/25.10.r1/
make kb                 # scarica i YANG, estrae e indicizza → kb/sros-25.10.r1.sqlite
make eval               # domande campione di accettazione
```

Se `make docs` segnala guide `MANCANTE` (nome file diverso o guida riservata), correggi il nome in `kb/manifests/25.10.r1.yaml` oppure scarica il PDF a mano nella cartella `kb/sources/pdf/25.10.r1/` e rilancia `make kb`. I PDF non elencati nel manifest vengono indicizzati comunque.

Solo albero dei comandi, senza guide né Ollama: `uv run sros-kb build --skip-docs`.

## Uso con Claude Code

Apri Claude Code nella cartella del repository: il file `.mcp.json` registra il server `sros-agent`. Esempio:

> Come configuro TI-LFA su IS-IS con segment routing in SR OS 25.10? Dammi i comandi MD-CLI.

## Test

```bash
make test       # suite veloce (dati sintetici)
make test-all   # include il test sul modello YANG reale (rete)
```

## Documenti

- Design: `docs/superpowers/specs/2026-12-12-agente-design-ipmpls-design.md`
- Piano F1: `docs/superpowers/plans/2026-12-12-f1-knowledge-base.md`
