# PLAN.md — Hausverwaltung v2

> **Status:** Entwurf
> **Erstellt:** 2026-06-17
> **Ziel-Port:** 5001 (wie v1)

---

## 1. Vision: Was ist v2?

### v1 (aktuell)
- Reine UI-Anzeige mit Flask + Jinja2-Templates
- Statische JSON-Dateien, manuell gepflegt
- Keine API für externe Steuerung
- Hermes kann nur anschauen, nicht steuern

### v2 (Ziel)
| Aspekt | v1 | v2 |
|--------|----|----|
| API | Keine | REST + MCP-Server |
| Hermes-Integration | Lesend via UI | Vollzugriff via MCP-Tools |
| Paperless | Manuelle Links | Live-Abfrage via Gateway |
| Nebenkostenabrechnung | Nicht möglich | PDF-Generierung inkl. Verbrauchsdaten |
| Datenstruktur | Flach (3 JSONs) | Normalisiert (6 Entitäten) |
| UI | 4 statische Seiten | Dashboard + interaktive Views |

**Kernidee:** Hausverwaltung v2 ist ein **MCP-Server mit Web-UI** — nicht umgekehrt. Hermes ist der primäre Nutzer, die Web-UI sekundär.

---

## 2. Architektur-Entscheidungen

### 2.1 MCP-Server-Integration

Das Tool exponiert sich als MCP-Server über stdio. Hermes kommuniziert direkt mit dem Tool.

```
┌─────────────────────────────────────────────────────────────────┐
│                         Hermes (Claude)                         │
└─────────────────────────────────────────────────────────────────┘
            │                                      │
            │ MCP (stdio)                         │ MCP (stdio)
            ▼                                      ▼
┌─────────────────────┐                ┌─────────────────────────┐
│  hausverwaltung     │                │  paperless-mcp          │
│  (dieses Tool)      │◄──────────────►│  (bereits vorhanden)    │
│  Port 5001 (UI)     │  HTTP intern   │  Port 8081              │
└─────────────────────┘                └─────────────────────────┘
            │
            │ HTTP (LAN)
            ▼
┌─────────────────────┐
│  Browser/Mobil UI   │
│  192.168.1.134:5001 │
└─────────────────────┘
```

**Architektur-Entscheidung:** Das Tool hat zwei Interfaces:
1. **HTTP-Server (Flask)** für UI + REST-API auf Port 5001
2. **MCP-Modul** das dieselbe Logik nutzt, aber als MCP-Tools exponiert

### 2.2 Paperless-Integration

Paperless-Daten werden **nicht dupliziert**, sondern bei Bedarf live abgefragt:

| Datentyp | Speicherort | Methode |
|----------|-------------|---------|
| Dokument-Metadaten | Paperless | HTTP-Request via Token |
| Dokument-Verknüpfung | hausverwaltung/data/ | Nur IDs speichern |
| OCR-Textinhalt | Paperless | On-Demand abrufen |

**Technisch:**
- Paperless-Token liegt im MCP-Gateway (bereits konfiguriert)
- Hausverwaltung fragt via localhost:8081 (Paperless-API) ab
- Relevante Dokument-IDs: 256, 257 (Mietverträge), 259 (Nebenkosten)

### 2.3 Nebenkostenabrechnung

Ablauf der Nebenkostenabrechnung:

```
1. Einheit + Abrechnungsjahr auswählen
   └──► Daten aus data/expenses.json + data/tenants.json laden

2. Verbrauchsdaten eingeben/importieren
   └──► Heizöl-Verbrauch, Wasser-Zählerstand etc.

3. Umlageschlüssel anwenden
   └──► Nach m², Personenzahl oder Verbrauch

4. PDF generieren
   └──► Via MCP-Tool "pdf:brief_erstellen" oder lokales ReportLab

5. Optional: Via email MCP-Tool versenden
```

**Verteilschlüssel-Typen:**
- `nach_flaeche` — Anteilig nach m²
- `nach_personen` — Kopfzahl im Haushalt
- `nach_einheit` — 50/50 bei 2 Einheiten
- `nach_verbrauch` — Bei Zwischenzähler

---

## 3. Datenmodell

### 3.1 Übersicht Entitäten

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  Property   │────►│   Unit      │────►│   Tenant    │
│  (Objekt)   │ 1:n │  (Einheit)  │ 1:1 │  (Mieter)   │
└─────────────┘     └─────────────┘     └─────────────┘
                           │
                           │ 1:n
                           ▼
                    ┌─────────────┐
                    │  Contract   │
                    │ (Vertrag)   │
                    └─────────────┘

┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Expense   │     │   Reading   │     │  Document   │
│  (Ausgabe)  │     │ (Zähler)    │     │  (Verweis)  │
└─────────────┘     └─────────────┘     └─────────────┘
```

### 3.2 JSON-Strukturen

#### data/properties.json
```json
[
  {
    "id": "prop-001",
    "name": "Musterstraße 1",
    "adresse": {
      "strasse": "Musterstraße",
      "hausnummer": "1",
      "plz": "12345",
      "ort": "Musterstadt"
    },
    "baujahr": 1985,
    "gesamtflaeche_m2": 240,
    "heizungsart": "oel",
    "created_at": "2024-01-15T10:00:00Z"
  }
]
```

#### data/units.json
```json
[
  {
    "id": "unit-eg",
    "property_id": "prop-001",
    "bezeichnung": "EG",
    "lage": "Erdgeschoss",
    "flaeche_m2": 120,
    "zimmer": 4,
    "current_tenant_id": "tenant-001",
    "kaltmiete_eur": 635,
    "nebenkosten_vorauszahlung_eur": 225,
    "warmmiete_eur": 860
  },
  {
    "id": "unit-1og",
    "property_id": "prop-001",
    "bezeichnung": "1.OG",
    "lage": "1. Obergeschoss",
    "flaeche_m2": 120,
    "zimmer": 4,
    "current_tenant_id": "tenant-002",
    "kaltmiete_eur": 850,
    "nebenkosten_vorauszahlung_eur": 250,
    "warmmiete_eur": 1100
  }
]
```

#### data/tenants.json
```json
[
  {
    "id": "tenant-001",
    "name": "Mario",
    "nachname": "",
    "email": null,
    "telefon": null,
    "personen_im_haushalt": 1,
    "einzug": "2020-01-01",
    "auszug": null,
    "aktiv": true
  },
  {
    "id": "tenant-002",
    "name": "Sabrina",
    "nachname": "Kleemann",
    "email": null,
    "telefon": null,
    "personen_im_haushalt": 2,
    "einzug": "2022-06-01",
    "auszug": null,
    "aktiv": true
  }
]
```

#### data/contracts.json
```json
[
  {
    "id": "contract-001",
    "unit_id": "unit-eg",
    "tenant_id": "tenant-001",
    "beginn": "2020-01-01",
    "ende": null,
    "kaltmiete_eur": 635,
    "nebenkosten_vorauszahlung_eur": 225,
    "kaution_eur": 1905,
    "paperless_doc_id": 256,
    "notizen": "Unbefristet"
  },
  {
    "id": "contract-002",
    "unit_id": "unit-1og",
    "tenant_id": "tenant-002",
    "beginn": "2022-06-01",
    "ende": null,
    "kaltmiete_eur": 850,
    "nebenkosten_vorauszahlung_eur": 250,
    "kaution_eur": 2550,
    "paperless_doc_id": 257,
    "notizen": "Unbefristet"
  }
]
```

#### data/expenses.json
```json
[
  {
    "id": "exp-001",
    "property_id": "prop-001",
    "kategorie": "heizoel",
    "bezeichnung": "Heizöl 3000L",
    "betrag_eur": 3240.00,
    "datum": "2024-03-15",
    "abrechnungsjahr": 2024,
    "umlageschluessel": "nach_flaeche",
    "paperless_doc_id": null
  },
  {
    "id": "exp-002",
    "property_id": "prop-001",
    "kategorie": "versicherung",
    "bezeichnung": "Gebäudeversicherung 2024",
    "betrag_eur": 1824.00,
    "datum": "2024-01-02",
    "abrechnungsjahr": 2024,
    "umlageschluessel": "nach_flaeche",
    "paperless_doc_id": null
  }
]
```

**Kategorien für Ausgaben:**
| Kategorie | Umlageschlüssel (Standard) |
|-----------|---------------------------|
| heizoel | nach_flaeche |
| wasser | nach_personen |
| muell | nach_personen |
| grundsteuer | nach_flaeche |
| versicherung | nach_flaeche |
| strom_allgemein | nach_einheit |
| reinigung | nach_einheit |
| wartung | nach_flaeche |
| reparatur | nicht umlagefähig |

#### data/readings.json (Zählerstände)
```json
[
  {
    "id": "read-001",
    "unit_id": "unit-eg",
    "typ": "wasser",
    "datum": "2024-01-01",
    "stand": 1234.56,
    "einheit": "m3"
  },
  {
    "id": "read-002",
    "unit_id": "unit-eg",
    "typ": "wasser",
    "datum": "2024-12-31",
    "stand": 1289.12,
    "einheit": "m3"
  }
]
```

#### data/documents.json (Paperless-Verknüpfungen)
```json
[
  {
    "id": "doc-001",
    "paperless_id": 256,
    "typ": "mietvertrag",
    "bezug_typ": "contract",
    "bezug_id": "contract-001",
    "titel": "Mietvertrag Mario EG",
    "hinzugefuegt_am": "2024-01-15T10:00:00Z"
  },
  {
    "id": "doc-002",
    "paperless_id": 259,
    "typ": "nebenkosten",
    "bezug_typ": "property",
    "bezug_id": "prop-001",
    "titel": "Nebenkostenabrechnung 2023",
    "hinzugefuegt_am": "2024-02-01T10:00:00Z"
  }
]
```

---

## 4. API-Design

### 4.1 REST-Endpunkte (Flask)

#### Properties
| Methode | Pfad | Beschreibung |
|---------|------|--------------|
| GET | /api/properties | Liste aller Objekte |
| GET | /api/properties/{id} | Einzelnes Objekt |
| POST | /api/properties | Objekt anlegen |
| PUT | /api/properties/{id} | Objekt aktualisieren |
| DELETE | /api/properties/{id} | Objekt löschen |

#### Units
| Methode | Pfad | Beschreibung |
|---------|------|--------------|
| GET | /api/units | Liste aller Einheiten |
| GET | /api/units/{id} | Einzelne Einheit mit Mieter |
| GET | /api/properties/{id}/units | Einheiten eines Objekts |
| POST | /api/units | Einheit anlegen |
| PUT | /api/units/{id} | Einheit aktualisieren |

#### Tenants
| Methode | Pfad | Beschreibung |
|---------|------|--------------|
| GET | /api/tenants | Liste aller Mieter |
| GET | /api/tenants/{id} | Einzelner Mieter |
| POST | /api/tenants | Mieter anlegen |
| PUT | /api/tenants/{id} | Mieter aktualisieren |

#### Contracts
| Methode | Pfad | Beschreibung |
|---------|------|--------------|
| GET | /api/contracts | Liste aller Verträge |
| GET | /api/contracts/{id} | Einzelner Vertrag |
| GET | /api/units/{id}/contract | Aktueller Vertrag einer Einheit |
| POST | /api/contracts | Vertrag anlegen |
| PUT | /api/contracts/{id} | Vertrag aktualisieren |

#### Expenses
| Methode | Pfad | Beschreibung |
|---------|------|--------------|
| GET | /api/expenses | Alle Ausgaben (Filter: ?year=2024) |
| GET | /api/expenses/{id} | Einzelne Ausgabe |
| GET | /api/expenses/summary?year=2024 | Zusammenfassung nach Kategorie |
| POST | /api/expenses | Ausgabe anlegen |
| PUT | /api/expenses/{id} | Ausgabe aktualisieren |
| DELETE | /api/expenses/{id} | Ausgabe löschen |

#### Readings (Zählerstände)
| Methode | Pfad | Beschreibung |
|---------|------|--------------|
| GET | /api/readings?unit_id=X&year=2024 | Zählerstände filtern |
| POST | /api/readings | Zählerstand erfassen |

#### Abrechnung
| Methode | Pfad | Beschreibung |
|---------|------|--------------|
| GET | /api/billing/preview?unit_id=X&year=2024 | Vorschau der Abrechnung |
| POST | /api/billing/generate | PDF erstellen, gibt Pfad zurück |

#### Documents (Paperless-Brücke)
| Methode | Pfad | Beschreibung |
|---------|------|--------------|
| GET | /api/documents | Verknüpfte Dokumente |
| POST | /api/documents/link | Paperless-Dokument verknüpfen |
| GET | /api/documents/{id}/content | Inhalt von Paperless abrufen |

### 4.2 MCP-Tool-Definitionen

Diese Tools werden für Hermes exponiert:

#### hausverwaltung_uebersicht
```json
{
  "name": "hausverwaltung_uebersicht",
  "description": "Zeigt Übersicht aller Objekte, Einheiten und Mieter",
  "parameters": {}
}
```
**Rückgabe:** Strukturierte Übersicht mit Mieteinnahmen, Leerstand, offene Posten

#### hausverwaltung_einheit
```json
{
  "name": "hausverwaltung_einheit",
  "description": "Details einer Einheit inkl. Mieter und Vertrag",
  "parameters": {
    "einheit_id": { "type": "string", "required": true }
  }
}
```

#### hausverwaltung_ausgabe_erfassen
```json
{
  "name": "hausverwaltung_ausgabe_erfassen",
  "description": "Neue Ausgabe für ein Objekt erfassen",
  "parameters": {
    "property_id": { "type": "string", "required": true },
    "kategorie": { "type": "string", "enum": ["heizoel", "wasser", "muell", ...] },
    "bezeichnung": { "type": "string", "required": true },
    "betrag_eur": { "type": "number", "required": true },
    "datum": { "type": "string", "format": "date" },
    "paperless_doc_id": { "type": "integer" }
  }
}
```

#### hausverwaltung_nebenkostenabrechnung
```json
{
  "name": "hausverwaltung_nebenkostenabrechnung",
  "description": "Erstellt Nebenkostenabrechnung für eine Einheit",
  "parameters": {
    "einheit_id": { "type": "string", "required": true },
    "jahr": { "type": "integer", "required": true },
    "als_pdf": { "type": "boolean", "default": true }
  }
}
```
**Rückgabe:**
- Bei `als_pdf=false`: JSON mit Berechnung
- Bei `als_pdf=true`: Dateipfad zur generierten PDF

#### hausverwaltung_dokument_verknuepfen
```json
{
  "name": "hausverwaltung_dokument_verknuepfen",
  "description": "Verknüpft ein Paperless-Dokument mit einem Objekt/Vertrag/Mieter",
  "parameters": {
    "paperless_id": { "type": "integer", "required": true },
    "bezug_typ": { "type": "string", "enum": ["property", "unit", "tenant", "contract", "expense"] },
    "bezug_id": { "type": "string", "required": true },
    "typ": { "type": "string", "enum": ["mietvertrag", "nebenkosten", "rechnung", "korrespondenz", "sonstiges"] }
  }
}
```

#### hausverwaltung_zaehlerstand
```json
{
  "name": "hausverwaltung_zaehlerstand",
  "description": "Erfasst einen Zählerstand (Wasser, Strom, etc.)",
  "parameters": {
    "einheit_id": { "type": "string", "required": true },
    "typ": { "type": "string", "enum": ["wasser", "strom", "gas", "heizung"] },
    "stand": { "type": "number", "required": true },
    "datum": { "type": "string", "format": "date" }
  }
}
```

#### hausverwaltung_finanzen
```json
{
  "name": "hausverwaltung_finanzen",
  "description": "Finanzübersicht: Einnahmen vs. Ausgaben",
  "parameters": {
    "jahr": { "type": "integer" },
    "property_id": { "type": "string" }
  }
}
```
**Rückgabe:** Mieteinnahmen, Ausgaben nach Kategorie, Gewinn/Verlust

---

## 5. UI-Design

### 5.1 Seitenstruktur

```
┌─────────────────────────────────────────────────────────────┐
│  [🏠]  Hausverwaltung              [Dashboard] [Finanzen]  │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  ┌─────────────────────────────────────────────────────┐   │
│  │                    CONTENT AREA                      │   │
│  │                                                      │   │
│  └─────────────────────────────────────────────────────┘   │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### 5.2 Views

#### Dashboard (/)
- Gesamtübersicht: Objekte, Einheiten, Mieteinnahmen
- Kacheln für jede Einheit mit Kurzinfo (Mieter, Miete)
- Offene Aufgaben (z.B. "Nebenkostenabrechnung 2024 fällig")
- Letzte Aktivitäten

#### Objekte (/properties)
- Liste aller Objekte (aktuell nur 1: Musterstraße)
- Klick öffnet Detail mit allen Einheiten
- Einheiten-Karten mit Mieter-Info

#### Einheit-Detail (/units/{id})
- Alle Infos zur Einheit
- Aktueller Mieter + Vertrag
- Zählerstände-Historie
- Verknüpfte Dokumente (aus Paperless)

#### Mieter (/tenants)
- Liste aller Mieter (aktiv/ausgezogen)
- Klick zeigt Vertragshistorie

#### Finanzen (/finances)
- Jahresauswahl (Dropdown)
- Tabelle: Einnahmen (Mieten) vs. Ausgaben
- Kreisdiagramm: Ausgaben nach Kategorie
- Summenzeile: Überschuss/Defizit

#### Ausgaben (/expenses)
- Filterable Liste aller Ausgaben
- Button "Neue Ausgabe"
- Kategorisierung + Paperless-Verknüpfung

#### Nebenkostenabrechnung (/billing)
- Einheit + Jahr auswählen
- Live-Vorschau der Berechnung
- Button "PDF erstellen"
- Historie erstellter Abrechnungen

#### Dokumente (/documents)
- Alle verknüpften Paperless-Dokumente
- Filter nach Typ (Mietvertrag, Rechnung, etc.)
- Quick-Link zu Paperless

### 5.3 Responsive Design

- Mobile-First für Sven's Mobilgeräte
- Keine horizontalen Scrollbalken
- Hamburger-Menü auf kleinen Screens
- Touch-freundliche Buttons (min. 44px)

---

## 6. Bauphasen

### Phase 1: Grundgerüst (Dateien: 3)
| Datei | Inhalt |
|-------|--------|
| server.py | Flask-App mit REST-API-Skelett, statische Datei-Auslieferung |
| index.html | SPA-Shell mit Navigation, leere Content-Bereiche |
| META.json | Tool-Metadaten für Registry |

**Ergebnis:** App startet, zeigt leere UI, API antwortet mit 501

### Phase 2: Datenmodell (Dateien: 6)
| Datei | Inhalt |
|-------|--------|
| data/properties.json | Initiale Daten (Musterstraße) |
| data/units.json | EG + 1.OG |
| data/tenants.json | Mario + Sabrina |
| data/contracts.json | Aktive Verträge |
| data/expenses.json | Ausgaben 2024 (aus v1 migriert) |
| data/documents.json | Paperless-Verknüpfungen (IDs 256, 257, 259) |

**Ergebnis:** Echte Daten verfügbar

### Phase 3: CRUD-API (server.py erweitern)
- Alle REST-Endpunkte aus Kapitel 4.1 implementieren
- JSON-Datei-basierte Persistenz
- Validierung der Eingaben

**Ergebnis:** Voll funktionale REST-API

### Phase 4: UI-Views (index.html erweitern)
- Dashboard mit Kacheln
- Alle Views aus Kapitel 5.2
- Client-seitiges Routing (Hash-basiert: #/properties, #/tenants etc.)
- Fetch-Calls zur API

**Ergebnis:** Nutzbare Web-UI

### Phase 5: Paperless-Integration
- Dokument-Verknüpfung speichern/laden
- Live-Abruf von Paperless (via HTTP zu localhost:8081)
- Dokument-Vorschau in UI

**Ergebnis:** Dokumente aus Paperless eingebunden

### Phase 6: Nebenkostenabrechnung
- Berechnungslogik (Umlageschlüssel anwenden)
- Vorschau-Ansicht
- PDF-Generierung (via MCP pdf:brief_erstellen oder lokales ReportLab)

**Ergebnis:** Abrechnungen erstellbar

### Phase 7: MCP-Server
- MCP-Modul mit Tool-Definitionen
- Wiederverwendung der API-Logik
- stdio-Interface für Hermes

**Ergebnis:** Hermes kann Tool nutzen

### Phase 8: Feinschliff
- Fehlerbehandlung verbessern
- Loading-States in UI
- Mobile-Optimierung testen
- Dokumentation (kurze README)

---

## 7. Risiken und Pitfalls

### 7.1 Technische Risiken

| Risiko | Wahrscheinlichkeit | Auswirkung | Mitigation |
|--------|-------------------|------------|------------|
| Paperless-API ändert sich | Niedrig | Mittel | Abstraktionsschicht, API-Version prüfen |
| JSON-Dateien werden korrupt | Niedrig | Hoch | Backup vor Schreiboperationen |
| MCP-Protokoll-Inkompatibilität | Mittel | Hoch | Gegen bekannte MCP-Server testen |
| Performance bei vielen Daten | Niedrig (2 Einheiten) | Niedrig | Bei Bedarf SQLite erwägen |
| PDF-Generierung fehlerhaft | Mittel | Mittel | Mehrere Test-PDFs, Fallback auf HTML |

### 7.2 Konzeptionelle Risiken

| Risiko | Mitigation |
|--------|------------|
| Umlageschlüssel zu simpel | Erweiterbare Struktur, individuelle Schlüssel pro Ausgabe möglich |
| Abrechnungsjahr vs. Kalenderjahr | Klar dokumentieren: Immer Kalenderjahr (01.01.–31.12.) |
| Mehrere Mieter pro Einheit | Aktuell nicht vorgesehen, Datenmodell erlaubt aber Erweiterung |
| Leerstand-Handling | Einheit ohne current_tenant_id = Leerstand, anteilige Berechnung |

### 7.3 Betriebsrisiken

| Risiko | Mitigation |
|--------|------------|
| Service startet nicht nach Reboot | systemd linger + Restart=always |
| Port-Konflikt | Port 5001 ist reserviert für dieses Tool |
| Firewall blockiert Zugriff | UFW bereits konfiguriert für LAN |

### 7.4 Bekannte Einschränkungen (bewusst akzeptiert)

1. **Keine Multi-User-Auth** — internes LAN, Single-User-Szenario
2. **Keine Volltextsuche** — dafür Paperless nutzen
3. **Kein Audit-Log** — bei Bedarf später ergänzen
4. **Nur EUR** — keine Fremdwährungen
5. **Keine automatische Mieter-Korrespondenz** — manuell via email MCP-Tool

---

## 8. Abhängigkeiten (externe)

| Komponente | Zweck | Kritikalität |
|------------|-------|--------------|
| Flask | Web-Server | Pflicht |
| Paperless-NGX (Port 8081) | Dokumente | Optional (läuft ohne) |
| MCP-Gateway | Hermes-Integration | Optional für UI |
| pdf MCP-Tool | PDF-Generierung | Optional (Fallback: HTML) |

**Keine weiteren Python-Dependencies** außer Flask (bereits in venv).

---

## 9. Erfolgsmetriken

Das Projekt gilt als erfolgreich, wenn:

- [ ] Hermes kann via MCP alle Einheiten und Mieter abfragen
- [ ] Hermes kann eine Nebenkostenabrechnung als PDF erstellen
- [ ] Web-UI zeigt Dashboard mit allen Einheiten
- [ ] Ausgaben können erfasst und kategorisiert werden
- [ ] Paperless-Dokumente sind verknüpft und abrufbar
- [ ] Tool läuft stabil als systemd-Service
- [ ] UI funktioniert auf Mobilgeräten (Sven's Anforderung)

---

## Anhang A: Bestehende Daten (Migration von v1)

### Einheiten
| Einheit | Mieter | Kaltmiete | Warmmiete | Fläche |
|---------|--------|-----------|-----------|--------|
| EG | Mario | 635 € | 860 € | ~120 m² |
| 1.OG | Sabrina Kleemann | 850 € | 1.100 € | 120 m² |

### Ausgaben 2024
| Kategorie | Betrag |
|-----------|--------|
| Heizöl | 3.240,00 € |
| Versicherung | 1.824,00 € |
| Wasser | 1.456,83 € |
| Müllabfuhr | 892,00 € |
| Grundsteuer | 1.156,00 € |
| Strom (Allgemein) | 724,00 € |
| Reinigung | 482,00 € |
| **Gesamt** | **9.774,83 €** |

### Paperless-Dokumente
| ID | Typ | Bezug |
|----|-----|-------|
| 256 | Mietvertrag | Mario (EG) |
| 257 | Mietvertrag | Sabrina (1.OG) |
| 259 | Nebenkostenabrechnung | Objekt gesamt |

---

*Dieser Plan ist vollständig. Nach Freigabe beginnt Phase 1.*
