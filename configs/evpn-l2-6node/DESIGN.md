# Network Design Document - EVPN L2 over SR-ISIS (6 nodi)

| Versione | Data       | Piattaforma         |
|----------|------------|----------------------|
| 2.0      | 2026-12-13 | Nokia SR OS 25.10.R1 |

---

## 1. Architettura Fisica

### 1.1 Inventario nodi

| Hostname | Ruolo                  | System IP    | Note                              |
|----------|------------------------|--------------|-----------------------------------|
| PE1      | Provider Edge          | 10.0.0.1/32  | Accesso cliente lato Ovest        |
| PE2      | Provider Edge          | 10.0.0.2/32  | Accesso cliente lato Est          |
| P1       | Provider / Route Refl. | 10.0.0.11/32 | Core, BGP RR                      |
| P2       | Provider / Route Refl. | 10.0.0.12/32 | Core, BGP RR                      |
| P3       | Provider (transit)     | 10.0.0.13/32 | Core, puro label-swap SR-MPLS     |
| P4       | Provider (transit)     | 10.0.0.14/32 | Core, puro label-swap SR-MPLS     |

### 1.2 Topologia fisica

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'lineColor': '#555'}}}%%
graph LR
    %% --- PE1 a sinistra ---
    subgraph ACCESS_W["Accesso Ovest"]
        PE1["<b>PE1</b><br/>10.0.0.1/32<br/>SID idx 1"]
    end

    %% --- Core al centro: due colonne verticali formano il quadrato ---
    subgraph CORE["Core full-mesh"]
        direction LR
        subgraph COL_W["&ensp;"]
            direction TB
            P1["<b>P1 — RR</b><br/>10.0.0.11/32<br/>SID idx 11"]
            P2["<b>P2 — RR</b><br/>10.0.0.12/32<br/>SID idx 12"]
        end
        subgraph COL_E["&ensp;"]
            direction TB
            P3["<b>P3</b><br/>10.0.0.13/32<br/>SID idx 13"]
            P4["<b>P4</b><br/>10.0.0.14/32<br/>SID idx 14"]
        end
    end

    %% --- PE2 a destra ---
    subgraph ACCESS_E["Accesso Est"]
        PE2["<b>PE2</b><br/>10.0.0.2/32<br/>SID idx 2"]
    end

    %% --- Link PE access (tratteggiati) ---
    PE1 -.- |".0/31"| P1
    PE1 -.- |".2/31"| P2

    P3 -.- |".4/31"| PE2
    P4 -.- |".6/31"| PE2

    %% --- Core: lati del quadrato (spessi) ---
    P1 === |".8/31"| P2
    P1 === |".10/31"| P3
    P2 === |".16/31"| P4
    P3 === |".18/31"| P4

    %% --- Core: diagonali del quadrato (tratteggiate) ---
    P1 -.- |".12/31"| P4
    P2 -.- |".14/31"| P3

    %% --- Stili nodi ---
    classDef pe fill:#4a90d9,stroke:#2c5f8a,color:#fff,stroke-width:2px
    classDef rr fill:#d94a4a,stroke:#8a2c2c,color:#fff,stroke-width:2px
    classDef p  fill:#f5a623,stroke:#c47d0e,color:#fff,stroke-width:2px

    class PE1,PE2 pe
    class P1,P2 rr
    class P3,P4 p

    %% --- Stili subgraph ---
    style ACCESS_W fill:none,stroke:#4a90d9,stroke-width:1px,stroke-dasharray:5 5
    style ACCESS_E fill:none,stroke:#4a90d9,stroke-width:1px,stroke-dasharray:5 5
    style CORE fill:#f0f0f0,stroke:#999,stroke-width:2px,rx:8
    style COL_W fill:none,stroke:none
    style COL_E fill:none,stroke:none
```

**Legenda:** le label sui link sono abbreviazioni di `10.1.1.x/31` (dettaglio completo nella tabella 1.3)
- Linee spesse (`===`) : lati del quadrato core
- Linee tratteggiate (`-.-`) : diagonali core e link di accesso PE
- 🔴 Rosso = P router / Route Reflector &ensp; 🟠 Arancione = P transit &ensp; 🔵 Blu = PE

**Connettivita`:**
- **PE1** dual-homed a **P1** e **P2** (lato Ovest)
- **PE2** dual-homed a **P3** e **P4** (lato Est)
- **Core full-mesh**: P1-P2, P1-P3, P1-P4, P2-P3, P2-P4, P3-P4 (6 link)

### 1.3 Tabella link point-to-point

Tutti i link inter-router utilizzano subnet /31 (RFC 3021).

| #  | Link   | Nodo A | Porta A   | IP A           | Nodo B | Porta B   | IP B           |
|----|--------|--------|-----------|----------------|--------|-----------|----------------|
| 1  | PE1-P1 | PE1    | 1/1/c1/1  | 10.1.1.0/31    | P1     | 1/1/c1/1  | 10.1.1.1/31    |
| 2  | PE1-P2 | PE1    | 1/1/c2/1  | 10.1.1.2/31    | P2     | 1/1/c1/1  | 10.1.1.3/31    |
| 3  | PE2-P3 | PE2    | 1/1/c1/1  | 10.1.1.4/31    | P3     | 1/1/c1/1  | 10.1.1.5/31    |
| 4  | PE2-P4 | PE2    | 1/1/c2/1  | 10.1.1.6/31    | P4     | 1/1/c1/1  | 10.1.1.7/31    |
| 5  | P1-P2  | P1     | 1/1/c2/1  | 10.1.1.8/31    | P2     | 1/1/c2/1  | 10.1.1.9/31    |
| 6  | P1-P3  | P1     | 1/1/c3/1  | 10.1.1.10/31   | P3     | 1/1/c2/1  | 10.1.1.11/31   |
| 7  | P1-P4  | P1     | 1/1/c4/1  | 10.1.1.12/31   | P4     | 1/1/c2/1  | 10.1.1.13/31   |
| 8  | P2-P3  | P2     | 1/1/c3/1  | 10.1.1.14/31   | P3     | 1/1/c3/1  | 10.1.1.15/31   |
| 9  | P2-P4  | P2     | 1/1/c4/1  | 10.1.1.16/31   | P4     | 1/1/c3/1  | 10.1.1.17/31   |
| 10 | P3-P4  | P3     | 1/1/c4/1  | 10.1.1.18/31   | P4     | 1/1/c4/1  | 10.1.1.19/31   |

### 1.4 Criteri di resilienza fisica

- Ogni PE e` **dual-homed** a due router P distinti (nessun single point of failure sul primo hop).
- Il core **full-mesh** (6 link tra 4 nodi P) garantisce che la perdita di qualsiasi singolo nodo o link lasci tutti i PE raggiungibili.
- Tra PE1 e PE2 esistono molteplici path paralleli (es. PE1→P1→P3→PE2, PE1→P1→P4→PE2, PE1→P2→P3→PE2, ecc.) che IS-IS puo` sfruttare per ECMP e fast-reroute.

---

## 2. Architettura Logica

### 2.1 Piano di protocollo - IGP: IS-IS

| Parametro                  | Valore         | Motivazione                                           |
|----------------------------|----------------|-------------------------------------------------------|
| Istanza                    | isis 0         | Istanza singola, sufficiente per una rete flat        |
| Level capability           | Level 2 only   | Area singola, nessun bisogno di L1/L2 leaking         |
| Area address               | 49.0001        | NET area unica                                        |
| Interface type (p2p links) | point-to-point | Elimina elezione DIS, convergenza piu` rapida          |
| Interface system           | passive        | Annuncia la loopback senza adiacenza                  |
| Traffic engineering        | true           | Richiesto per SR-TE e visibilita` LSDB con TE metrics |
| Advertise router capability| area           | Propaga le SR capabilities nell'area                  |

### 2.2 Piano di protocollo - Segment Routing

| Parametro        | Valore      | Motivazione                                                     |
|------------------|-------------|-----------------------------------------------------------------|
| SRGB (sr-labels) | 32000-64000 | Range identico su tutti i nodi; 32001 label disponibili         |
| Prefix SID range | global      | Ogni node-SID e` globalmente significativo nella rete           |
| Node-SID type    | index       | Portabile: label effettiva = SRGB start + index                |
| Admin state      | enable      | Attivazione esplicita richiesta (default: disable)              |

**Tabella Node-SID:**

| Nodo | Index | Label effettiva (32000 + index) |
|------|-------|---------------------------------|
| PE1  | 1     | 32001                           |
| PE2  | 2     | 32002                           |
| P1   | 11    | 32011                           |
| P2   | 12    | 32012                           |
| P3   | 13    | 32013                           |
| P4   | 14    | 32014                           |

Il data plane SR-MPLS opera senza stato nei nodi P (puro label swap/pop), eliminando la necessita` di LDP o RSVP-TE.

### 2.3 Piano di protocollo - BGP EVPN

| Parametro       | Valore           | Motivazione                                                        |
|-----------------|------------------|--------------------------------------------------------------------|
| AS number       | 65000            | iBGP, singolo AS                                                   |
| Address family  | evpn             | Unica famiglia necessaria per servizi L2                           |
| Route Reflector | P1 + P2          | Posizione centrale nella topologia; elimina full-mesh iBGP tra PE  |
| Cluster ID      | 10.0.0.100       | Condiviso tra P1 e P2 per RR ridondanti (evita loop di riflessione)|
| RR clients      | PE1, PE2         | I 2 PE sono client                                                 |
| RR-to-RR mesh   | P1 <-> P2        | Gruppo separato senza cluster (peering standard iBGP tra RR)      |
| P3, P4          | Nessun BGP       | Transit puro, non partecipano al control plane EVPN               |

**Schema sessioni BGP:**

```
     PE1 ──── P1 ════ P2
     PE1 ──── P2      P1 ──── PE2
                       P2 ──── PE2
```

Ogni PE ha 2 sessioni (verso P1 e verso P2). Ogni RR ha 2 sessioni client + 1 sessione inter-RR. Totale sessioni: 5.

### 2.4 Piano servizi - VPLS EVPN L2

| Parametro                    | Valore             | Motivazione                                              |
|------------------------------|--------------------|----------------------------------------------------------|
| Service type                 | VPLS               | Servizio L2 multipoint                                   |
| Service ID                   | 100                | Identificativo numerico del servizio                     |
| Service name                 | EVPN-L2-100        | Nome descrittivo                                         |
| EVI                          | 100                | EVPN Instance, identifica il dominio MAC nel control plane|
| BGP-EVPN dataplane           | mpls (instance 1)  | Transport MPLS su tunnel SR-ISIS                         |
| Auto-bind tunnel resolution  | filter             | Selezione esplicita del tipo di tunnel                   |
| Resolution filter            | sr-isis            | Usa esclusivamente tunnel SR-ISIS per il next-hop        |
| Ingress replication BUM label| true               | Stessa label per unicast e BUM (semplifica il piano label)|
| ECMP                         | 2                  | Bilanciamento su 2 path paralleli nel core               |
| SAP (esempio)                | 1/1/c3/1:100       | Dot1q VLAN 100 sul port di accesso                      |

**Flusso del traffico L2 (PE1 -> PE2):**

```
[CE] --dot1q--> [PE1] --EVPN lookup--> push SR label 32002 (PE2)
                                        push service label
     --SR-MPLS--> [P1] swap 32002 --> [P3] pop 32002 (PHP) --> [PE2]
                                        pop service label --> [CE]
```

I nodi P eseguono solo label swap/pop SR-MPLS senza alcuna conoscenza del servizio.

---

## 3. Configurazioni per blocchi logici

Le configurazioni complete per nodo si trovano nei file `.cfg` della stessa directory.
Di seguito la struttura per blocchi logici trasversali a tutti i nodi.

### 3.1 Blocco 1 - Livello Fisico (interfacce e IP)

Configurazione delle interfacce system e point-to-point su tutti i nodi.

#### PE1
```
configure {
    router "Base" {
        interface "system" {
            ipv4 {
                primary {
                    address 10.0.0.1
                    prefix-length 32
                }
            }
        }
        interface "to-P1" {
            port 1/1/c1/1
            ipv4 {
                primary {
                    address 10.1.1.0
                    prefix-length 31
                }
            }
        }
        interface "to-P2" {
            port 1/1/c2/1
            ipv4 {
                primary {
                    address 10.1.1.2
                    prefix-length 31
                }
            }
        }
    }
}
```

#### PE2
```
configure {
    router "Base" {
        interface "system" {
            ipv4 {
                primary {
                    address 10.0.0.2
                    prefix-length 32
                }
            }
        }
        interface "to-P3" {
            port 1/1/c1/1
            ipv4 {
                primary {
                    address 10.1.1.4
                    prefix-length 31
                }
            }
        }
        interface "to-P4" {
            port 1/1/c2/1
            ipv4 {
                primary {
                    address 10.1.1.6
                    prefix-length 31
                }
            }
        }
    }
}
```

#### P1
```
configure {
    router "Base" {
        interface "system" {
            ipv4 {
                primary {
                    address 10.0.0.11
                    prefix-length 32
                }
            }
        }
        interface "to-PE1" {
            port 1/1/c1/1
            ipv4 {
                primary {
                    address 10.1.1.1
                    prefix-length 31
                }
            }
        }
        interface "to-P2" {
            port 1/1/c2/1
            ipv4 {
                primary {
                    address 10.1.1.8
                    prefix-length 31
                }
            }
        }
        interface "to-P3" {
            port 1/1/c3/1
            ipv4 {
                primary {
                    address 10.1.1.10
                    prefix-length 31
                }
            }
        }
        interface "to-P4" {
            port 1/1/c4/1
            ipv4 {
                primary {
                    address 10.1.1.12
                    prefix-length 31
                }
            }
        }
    }
}
```

#### P2
```
configure {
    router "Base" {
        interface "system" {
            ipv4 {
                primary {
                    address 10.0.0.12
                    prefix-length 32
                }
            }
        }
        interface "to-PE1" {
            port 1/1/c1/1
            ipv4 {
                primary {
                    address 10.1.1.3
                    prefix-length 31
                }
            }
        }
        interface "to-P1" {
            port 1/1/c2/1
            ipv4 {
                primary {
                    address 10.1.1.9
                    prefix-length 31
                }
            }
        }
        interface "to-P3" {
            port 1/1/c3/1
            ipv4 {
                primary {
                    address 10.1.1.14
                    prefix-length 31
                }
            }
        }
        interface "to-P4" {
            port 1/1/c4/1
            ipv4 {
                primary {
                    address 10.1.1.16
                    prefix-length 31
                }
            }
        }
    }
}
```

#### P3
```
configure {
    router "Base" {
        interface "system" {
            ipv4 {
                primary {
                    address 10.0.0.13
                    prefix-length 32
                }
            }
        }
        interface "to-PE2" {
            port 1/1/c1/1
            ipv4 {
                primary {
                    address 10.1.1.5
                    prefix-length 31
                }
            }
        }
        interface "to-P1" {
            port 1/1/c2/1
            ipv4 {
                primary {
                    address 10.1.1.11
                    prefix-length 31
                }
            }
        }
        interface "to-P2" {
            port 1/1/c3/1
            ipv4 {
                primary {
                    address 10.1.1.15
                    prefix-length 31
                }
            }
        }
        interface "to-P4" {
            port 1/1/c4/1
            ipv4 {
                primary {
                    address 10.1.1.18
                    prefix-length 31
                }
            }
        }
    }
}
```

#### P4
```
configure {
    router "Base" {
        interface "system" {
            ipv4 {
                primary {
                    address 10.0.0.14
                    prefix-length 32
                }
            }
        }
        interface "to-PE2" {
            port 1/1/c1/1
            ipv4 {
                primary {
                    address 10.1.1.7
                    prefix-length 31
                }
            }
        }
        interface "to-P1" {
            port 1/1/c2/1
            ipv4 {
                primary {
                    address 10.1.1.13
                    prefix-length 31
                }
            }
        }
        interface "to-P2" {
            port 1/1/c3/1
            ipv4 {
                primary {
                    address 10.1.1.17
                    prefix-length 31
                }
            }
        }
        interface "to-P3" {
            port 1/1/c4/1
            ipv4 {
                primary {
                    address 10.1.1.19
                    prefix-length 31
                }
            }
        }
    }
}
```

---

### 3.2 Blocco 2 - Livello Protocollo (IS-IS + SR + BGP)

#### 3.2.1 MPLS Label Range (tutti i nodi)

Configurazione identica su tutti i 6 nodi:

```
configure {
    router "Base" {
        mpls-labels {
            sr-labels {
                start 32000
                end 64000
            }
        }
    }
}
```

#### 3.2.2 IS-IS con Segment Routing

##### PE1
```
configure {
    router "Base" {
        isis 0 {
            admin-state enable
            level-capability 2
            area-address [49.0001]
            traffic-engineering true
            advertise-router-capability area
            segment-routing {
                admin-state enable
                prefix-sid-range {
                    global
                }
            }
            interface "system" {
                passive true
                ipv4-node-sid {
                    index 1
                }
            }
            interface "to-P1" {
                interface-type point-to-point
            }
            interface "to-P2" {
                interface-type point-to-point
            }
        }
    }
}
```

##### PE2
```
configure {
    router "Base" {
        isis 0 {
            admin-state enable
            level-capability 2
            area-address [49.0001]
            traffic-engineering true
            advertise-router-capability area
            segment-routing {
                admin-state enable
                prefix-sid-range {
                    global
                }
            }
            interface "system" {
                passive true
                ipv4-node-sid {
                    index 2
                }
            }
            interface "to-P3" {
                interface-type point-to-point
            }
            interface "to-P4" {
                interface-type point-to-point
            }
        }
    }
}
```

##### P1
```
configure {
    router "Base" {
        isis 0 {
            admin-state enable
            level-capability 2
            area-address [49.0001]
            traffic-engineering true
            advertise-router-capability area
            segment-routing {
                admin-state enable
                prefix-sid-range {
                    global
                }
            }
            interface "system" {
                passive true
                ipv4-node-sid {
                    index 11
                }
            }
            interface "to-PE1" {
                interface-type point-to-point
            }
            interface "to-P2" {
                interface-type point-to-point
            }
            interface "to-P3" {
                interface-type point-to-point
            }
            interface "to-P4" {
                interface-type point-to-point
            }
        }
    }
}
```

##### P2
```
configure {
    router "Base" {
        isis 0 {
            admin-state enable
            level-capability 2
            area-address [49.0001]
            traffic-engineering true
            advertise-router-capability area
            segment-routing {
                admin-state enable
                prefix-sid-range {
                    global
                }
            }
            interface "system" {
                passive true
                ipv4-node-sid {
                    index 12
                }
            }
            interface "to-PE1" {
                interface-type point-to-point
            }
            interface "to-P1" {
                interface-type point-to-point
            }
            interface "to-P3" {
                interface-type point-to-point
            }
            interface "to-P4" {
                interface-type point-to-point
            }
        }
    }
}
```

##### P3
```
configure {
    router "Base" {
        isis 0 {
            admin-state enable
            level-capability 2
            area-address [49.0001]
            traffic-engineering true
            advertise-router-capability area
            segment-routing {
                admin-state enable
                prefix-sid-range {
                    global
                }
            }
            interface "system" {
                passive true
                ipv4-node-sid {
                    index 13
                }
            }
            interface "to-PE2" {
                interface-type point-to-point
            }
            interface "to-P1" {
                interface-type point-to-point
            }
            interface "to-P2" {
                interface-type point-to-point
            }
            interface "to-P4" {
                interface-type point-to-point
            }
        }
    }
}
```

##### P4
```
configure {
    router "Base" {
        isis 0 {
            admin-state enable
            level-capability 2
            area-address [49.0001]
            traffic-engineering true
            advertise-router-capability area
            segment-routing {
                admin-state enable
                prefix-sid-range {
                    global
                }
            }
            interface "system" {
                passive true
                ipv4-node-sid {
                    index 14
                }
            }
            interface "to-PE2" {
                interface-type point-to-point
            }
            interface "to-P1" {
                interface-type point-to-point
            }
            interface "to-P2" {
                interface-type point-to-point
            }
            interface "to-P3" {
                interface-type point-to-point
            }
        }
    }
}
```

#### 3.2.3 BGP EVPN

Solo sui nodi con ruolo BGP (P1, P2 come RR; PE1, PE2 come client). P3 e P4 non partecipano a BGP.

##### P1 (Route Reflector)
```
configure {
    router "Base" {
        autonomous-system 65000
        bgp {
            router-id 10.0.0.11
            group "EVPN-RR" {
                family {
                    evpn true
                }
                type internal
                cluster {
                    cluster-id 10.0.0.100
                }
            }
            neighbor "10.0.0.1" {
                group "EVPN-RR"
                description "PE1"
            }
            neighbor "10.0.0.2" {
                group "EVPN-RR"
                description "PE2"
            }
            group "EVPN-RR-MESH" {
                family {
                    evpn true
                }
                type internal
            }
            neighbor "10.0.0.12" {
                group "EVPN-RR-MESH"
                description "RR-P2"
            }
        }
    }
}
```

##### P2 (Route Reflector)
```
configure {
    router "Base" {
        autonomous-system 65000
        bgp {
            router-id 10.0.0.12
            group "EVPN-RR" {
                family {
                    evpn true
                }
                type internal
                cluster {
                    cluster-id 10.0.0.100
                }
            }
            neighbor "10.0.0.1" {
                group "EVPN-RR"
                description "PE1"
            }
            neighbor "10.0.0.2" {
                group "EVPN-RR"
                description "PE2"
            }
            group "EVPN-RR-MESH" {
                family {
                    evpn true
                }
                type internal
            }
            neighbor "10.0.0.11" {
                group "EVPN-RR-MESH"
                description "RR-P1"
            }
        }
    }
}
```

##### PE1 (RR client)
```
configure {
    router "Base" {
        autonomous-system 65000
        bgp {
            router-id 10.0.0.1
            group "EVPN-PE" {
                family {
                    evpn true
                }
                type internal
            }
            neighbor "10.0.0.11" {
                group "EVPN-PE"
                description "RR-P1"
            }
            neighbor "10.0.0.12" {
                group "EVPN-PE"
                description "RR-P2"
            }
        }
    }
}
```

##### PE2 (RR client)
```
configure {
    router "Base" {
        autonomous-system 65000
        bgp {
            router-id 10.0.0.2
            group "EVPN-PE" {
                family {
                    evpn true
                }
                type internal
            }
            neighbor "10.0.0.11" {
                group "EVPN-PE"
                description "RR-P1"
            }
            neighbor "10.0.0.12" {
                group "EVPN-PE"
                description "RR-P2"
            }
        }
    }
}
```

---

### 3.3 Blocco 3 - Livello Servizi (VPLS EVPN L2)

Configurazione presente solo sui PE (PE1, PE2). I router P non hanno alcuna configurazione di servizio.

##### PE1 / PE2 (identica su entrambi, cambia solo il SAP fisico)
```
configure {
    service {
        vpls "EVPN-L2-100" {
            admin-state enable
            service-id 100
            customer "1"
            bgp-evpn {
                evi 100
                mpls 1 {
                    admin-state enable
                    ingress-replication-bum-label true
                    ecmp 2
                    auto-bind-tunnel {
                        resolution filter
                        resolution-filter {
                            sr-isis true
                        }
                    }
                }
            }
            sap 1/1/c3/1:100 {
            }
        }
    }
}
```

> **Nota:** il SAP `1/1/c3/1:100` e` un esempio. Su ciascun PE la porta e/o il VLAN tag andranno adattati all'interfaccia fisica di accesso cliente effettiva.

---

## 4. Comandi di verifica

### 4.1 IS-IS e Segment Routing
```
show router isis adjacency
show router isis database detail
show router isis prefix-sids
show router tunnel-table protocol isis
show router mpls-labels label-range
```

### 4.2 BGP EVPN
```
show router bgp summary
show router bgp routes evpn mac
show router bgp routes evpn auto-disc
show router bgp routes evpn inclusive-mcast
```

### 4.3 Servizio VPLS
```
show service id 100 base
show service id 100 fdb detail
show service id 100 sap
show service id 100 bgp-evpn
```
