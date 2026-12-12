# Agente di design IP/MPLS su Nokia SR OS 25.10.R1 — Documento di design

*Versione 1.0 — 12 dicembre 2026 — stato: approvato da Massimiliano*

---

## 1. Intento e perché

Massimiliano vuole un **agente personale** che, ricevuta in input una **proposta di design di rete IP/MPLS**, sia in grado di:

1. tradurla in un'**infrastruttura simulata** (topologia containerlab con nodi SR-SIM);
2. generare e applicare le **configurazioni MD-CLI** di ogni nodo;
3. **testare** le funzionalità previste dal design sulla rete simulata;
4. produrre un **documento di design** secondo le sue linee guida, con i risultati dei test come evidenza.

Il cuore del sistema è una **base di conoscenza locale** della documentazione Nokia SR OS MD-CLI, allineata alla stessa release del simulatore, così che l'agente scriva configurazioni corrette al primo colpo e motivi le scelte di design sulla documentazione ufficiale.

L'utente è uno solo (Massimiliano). L'agente è uno strumento di lavoro, non un prodotto.

## 2. Obiettivi, non-obiettivi, anti-obiettivi

**Obiettivi**
- Base di conoscenza SR OS **25.10.R1** interrogabile in locale: albero dei comandi MD-CLI (da YANG) + guide di prodotto (prosa).
- Controllo **offline** della sintassi MD-CLI prima di toccare il simulatore.
- Strumenti per **avviare, configurare, interrogare e distruggere** un lab containerlab con SR-SIM 25.10.R1.
- Un flusso ripetibile *proposta → intento strutturato → topologia → config → test → documento*.
- Struttura parametrica per release: aggiungere una release futura = rilanciare la pipeline con un altro tag.

**Non-obiettivi**
- Interfaccia web, multi-utente, autenticazione.
- Supporto a CLI classica, SR Linux o altri vendor (eventuale estensione futura).
- Deploy su apparati reali.
- Copertura di hardware/MDA fisici oltre a quanto SR-SIM emula.

**Anti-obiettivi** (fallimento anche se "funziona")
- Documentazione Nokia o database esposti fuori dall'ambiente privato (repo pubblico, Codespaces condivisi con studenti, servizi di terze parti non necessari).
- Configurazioni "inventate": comandi non presenti nell'albero YANG 25.10.R1.
- Un documento di design che afferma cose non verificate in lab senza dichiararlo.
- Release mescolate (documentazione di una release, simulatore di un'altra).

## 3. Vincoli

- **Release unica:** documentazione, YANG e immagine SR-SIM tutti su **25.10.R1** (l'immagine che Massimiliano usa già nel lab Smart Grid). Il repo YANG Nokia ha i tag `sros_25.10.r1` … `sros_25.10.r8` (verificato); si usa `sros_25.10.r1`.
- **Riservatezza:** le guide Nokia riportano la dicitura "proprietary and confidential, may not be distributed". Database e PDF restano in locale e in un repo **privato**; i PDF non vanno committati (`.gitignore`), solo gli script che li elaborano.
- **Ambiente di esecuzione:** Mac di Massimiliano con OrbStack + containerlab, dove SR-SIM 25.10.R1 già funziona (lab Smart Grid, 7 nodi). Tutto containerizzato per poterlo spostare sul futuro server cloud europeo senza riscritture.
- **Motore dell'agente:** Claude Code (già in uso). Gli strumenti vengono esposti come server MCP locale.
- **Download documentazione:** il Doc Center (`documentation.nokia.com/sr/25-10/...`) è pubblico; lo scaricamento avviene dalla macchina di Massimiliano (o dal browser integrato), non dalla sandbox cloud.
- **Licenza SR-SIM:** già disponibile nel lab esistente; riutilizzata.

## 4. Approcci considerati

| | Approccio | Pro | Contro |
|---|---|---|---|
| **A** ✅ | **Claude Code + server MCP locale** con base di conoscenza strutturata (YANG in SQLite + guide indicizzate) e strumenti di lab | Preciso (sintassi validata su YANG), riusabile, gli strumenti valgono anche da Claude desktop | Lavoro iniziale maggiore |
| B | Solo file Markdown + skill, ricerca testuale e containerlab da shell | Pronto in un giorno | Ricerca imprecisa su migliaia di pagine; nessuna validazione strutturata: gli errori emergono solo sul simulatore, con cicli di minuti |
| C | Agente custom (LangGraph o simili + DB vettoriale + API) | Controllo totale | Reimplementa ciò che Claude Code già fa; manutenzione sproporzionata per un utente solo |

**Scelto: A**, costruito a strati (prima la base di conoscenza, poi il lab, poi il flusso completo). Decisione di Massimiliano del 12/12/2026.

## 5. Architettura

```
┌──────────────────────────── Mac (OrbStack) ─────────────────────────────┐
│                                                                          │
│  Claude Code ──(MCP)──► sros-agent (server MCP, Python)                 │
│     │  skill               ├─ KB tools ───► kb/sros-25.10.r1.sqlite      │
│     │  "ip-mpls-design"    │                 ├─ yang_nodes (+FTS5)       │
│     │                      │                 └─ doc_chunks (+FTS5 +vec)  │
│     ▼                      └─ Lab tools ──► containerlab ──► SR-SIM ×N   │
│  designs/<nome>/                                                         │
│    input/ intent.yaml topology.clab.yml configs/ tests/ doc/             │
└──────────────────────────────────────────────────────────────────────────┘
```

### 5.1 Base di conoscenza (`kb/`)

**Sorgente 1 — Albero dei comandi (YANG)**
- Repo `nokia/7x50_YangModels`, tag `sros_25.10.r1`, moduli `nokia-conf` (configurazione) e, se utile per i test, `nokia-state`.
- Parsing con libyang/pyang in una tabella `yang_nodes`: percorso in forma MD-CLI (es. `configure router "Base" isis 0 interface`), percorso YANG, tipo di nodo (container / list / leaf / leaf-list / presence), chiavi, tipo dati, range/pattern/enum, default, mandatory, `when`/`must`, descrizione, release.
- Indice FTS5 su percorso + descrizione.
- Questa tabella è la **fonte di verità sulla sintassi**: ogni comando che l'agente scrive deve esistere qui.

**Sorgente 2 — Guide di prodotto (prosa)**
- PDF 25.10.R1 dal Doc Center. Insieme iniziale (da confermare sulla *Guide to Documentation 25.10.R1*):
  MD-CLI User Guide · MD-CLI Command Reference · Basic System Configuration · Interface Configuration · Router Configuration · Unicast Routing Protocols · MPLS · Segment Routing and PCE · Services Overview · Layer 2 Services and EVPN · Layer 3 Services · Multicast Routing · Quality of Service · OAM and Diagnostics · System Management · Services Configuration Reference (esempi MD-CLI full-context) · Advanced Configuration Guide (MD-CLI) · SR-SIM Installation, Setup, and Deployment.
- Conversione PDF → Markdown con estrazione attenta al layout; rimozione di intestazioni/piè di pagina ripetuti (es. "SPACER TEXT", note di copyright).
- Suddivisione per sezione (titoli numerati) con metadati: guida, capitolo, sezione, pagina, release.
- Indice ibrido: FTS5 (parole chiave, ottimo per nomi di comandi e acronimi) + embedding locali (ricerca per significato), fusi con Reciprocal Rank Fusion.
- Embedding calcolati **in locale** (nessun invio della documentazione a servizi di embedding esterni).

**Output:** un file SQLite per release, `kb/sros-25.10.r1.sqlite`, rigenerabile con un comando (`make kb RELEASE=25.10.r1`).

### 5.2 Server MCP `sros-agent`

**Strumenti di conoscenza**
| Strumento | Cosa fa |
|---|---|
| `search_docs(query, guide?, k)` | Ricerca ibrida nelle guide; restituisce estratti con guida/sezione/pagina |
| `get_section(id)` | Testo completo di una sezione |
| `lookup_command(query_or_path)` | Nodi YANG/MD-CLI corrispondenti, con tipo, valori ammessi, default |
| `list_children(path)` | Figli di un contesto MD-CLI (navigazione dell'albero) |
| `validate_config(mdcli_text)` | Validazione **offline** di una config in formato *flat* (`info flat`): ogni riga deve corrispondere a un percorso YANG esistente, con chiavi e valori del tipo giusto. Restituisce errori riga per riga con suggerimenti. Solo sintassi e tipi, non semantica. |

**Strumenti di lab**
| Strumento | Cosa fa |
|---|---|
| `lab_deploy(design)` / `lab_destroy(design)` / `lab_status(design)` | Avvio, arresto e stato della topologia containerlab di un design |
| `apply_config(node, mdcli_text)` | Carica la config sul nodo, esegue `validate` e poi `commit`; restituisce eventuali errori del router (validazione semantica reale) |
| `run_command(node, command)` | Esegue comandi `show` / `tools` / OAM (`oam lsp-ping`, `oam lsp-trace`, `ping`…) e restituisce l'output |
| `inject_fault(design, link_or_node, action)` | Abbatte/ripristina un link o un nodo per i test di resilienza |

### 5.3 Flusso di lavoro (skill Claude Code `ip-mpls-design`)

1. **Lettura della proposta** (testo libero, Markdown, PDF o Word, eventuale schema di topologia).
2. **Intento strutturato** → `intent.yaml`: nodi e ruoli (P, PE, RR, ABR…), link, indirizzamento, IGP, trasporto (SR-MPLS / LDP / RSVP-TE / SR-TE), BGP, servizi (VPRN, EVPN, VPLS, Epipe…), QoS, requisiti di resilienza. **Massimiliano lo approva prima di procedere**: è il punto in cui si correggono le interpretazioni.
3. **Topologia** → `topology.clab.yml` con nodi SR-SIM 25.10.R1.
4. **Configurazioni** → `configs/<nodo>.cfg`, generate consultando la KB (`lookup_command`, `search_docs`) e validate con `validate_config` finché non sono pulite.
5. **Deploy e applicazione** → `lab_deploy` + `apply_config`; gli errori del router tornano al passo 4.
6. **Piano di test** → `tests/plan.md`, derivato da `intent.yaml` (adiacenze IGP, SID/label, LDP, sessioni BGP, tabelle VPRN/EVPN, raggiungibilità end-to-end, OAM, failover con `inject_fault` e misura della convergenza).
7. **Esecuzione test** → `tests/results/` con output grezzo e verdetto per ogni test; i fallimenti attivano un ciclo di correzione (con limite di tentativi, poi si chiede a Massimiliano).
8. **Documento di design** → `doc/design.md` (vedi 5.4), ogni affermazione verificata collegata al test corrispondente; ciò che non è stato verificato è dichiarato tale.

### 5.4 Documento di design (struttura provvisoria)

Le linee guida di Massimiliano non sono ancora definite: si parte da questa struttura standard, da sostituire quando le linee guida saranno pronte (vedi §8).

1. Sintesi · 2. Requisiti e ipotesi · 3. Topologia fisica e logica · 4. Piano di indirizzamento · 5. IGP e Segment Routing · 6. Trasporto MPLS / TE · 7. BGP · 8. Servizi · 9. QoS · 10. Sicurezza del control plane · 11. Alta affidabilità e convergenza · 12. Risultati dei test · Appendice: configurazioni complete · Riferimenti alla documentazione 25.10.R1

Formato di lavoro: Markdown nel repo; esportazione (Word/PDF o doc condivisibile) a valle.

### 5.5 Struttura del repository (privato, GitHub)

```
sros-design-agent/
  docs/superpowers/specs/        # questo documento
  kb/build/                      # pipeline: fetch YANG, parse, PDF→MD, chunk, index
  kb/sources/                    # PDF e YANG scaricati  (git-ignored)
  kb/*.sqlite                    # database per release   (git-ignored)
  mcp/sros_agent/                # server MCP
  skills/ip-mpls-design/         # skill Claude Code
  designs/<nome>/                # un caso di design per cartella
  tests/                         # test della pipeline e del server
```

## 6. Fasi di consegna e criteri di successo

| Fase | Contenuto | Criterio di "fatto" |
|---|---|---|
| **F1 — KB** | YANG 25.10.r1 in SQLite + guide indicizzate + strumenti MCP di conoscenza | Da Claude Code, 20 domande campione (es. "come si configura TI-LFA in IS-IS", "parametri di `bgp-evpn mpls`") restituiscono la sezione giusta e i percorsi MD-CLI esatti |
| **F2 — Validatore** | `validate_config` | Accetta le config reali del lab Smart Grid senza falsi errori; individua errori introdotti a mano (percorso inesistente, valore fuori range, enum errato) |
| **F3 — Lab** | Strumenti di lab | Deploy, config, `show` e fault injection funzionanti su una topologia di prova a 4 nodi |
| **F4 — Flusso completo** | Skill + documento | Da una proposta campione (es. core SR-ISIS + VPRN su 6 nodi) si arriva a lab funzionante, test superati e `design.md` generato senza interventi manuali oltre all'approvazione di `intent.yaml` |
| **F5 — Linee guida** | Template del documento secondo le linee guida di Massimiliano | Da definire insieme |

F1 è già utile da sola: Claude Code diventa subito un consulente SR OS 25.10.R1 affidabile.

## 7. Scelte fatte da Claude (da verificare)

- Release YANG `sros_25.10.r1` (stessa dell'immagine SR-SIM), non l'ultima manutenzione `r8`.
- Tutto locale su Mac/OrbStack, portabile sul server cloud.
- Repo GitHub privato; PDF e database fuori dal versionamento.
- Embedding locali (es. tramite Ollama) invece di servizi esterni.
- Insieme iniziale di guide come al §5.1.
- `intent.yaml` come passaggio intermedio con approvazione obbligatoria.
- Dimensione indicativa delle topologie: fino a ~10 nodi SR-SIM sul Mac (oggi ne girano 7); design più grandi ridotti a un sottoinsieme rappresentativo, dichiarato nel documento.
- Piattaforma emulata di default: 7750 SR-1, salvo diversa indicazione nella proposta.
- Struttura provvisoria del documento come al §5.4.

## 8. Lasciato al builder

- Libreria di parsing YANG (libyang vs pyang) e strumento di conversione PDF → Markdown, scelti dopo un test su 2–3 guide.
- Modello di embedding locale e dimensione dei chunk.
- Trasporto verso SR-SIM per `apply_config` (SSH MD-CLI, NETCONF o pySROS) — da scegliere guardando come è collegato oggi il lab Smart Grid (che usa già gNMI).
- Come containerlab viene invocato da macOS/OrbStack: replicare il metodo del lab Smart Grid esistente.

## 9. Questioni aperte (rinviate)

- **Linee guida del documento di design:** da definire con Massimiliano dopo F4, partendo da un documento generato.
- **Formato preferito della proposta in input:** si accetta qualsiasi formato; eventuale template di proposta da valutare dopo i primi casi reali.
