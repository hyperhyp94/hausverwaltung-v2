#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MCP Server für Hausverwaltung v2
Eigenständiger MCP-Server für Hermes (JSON-RPC via stdio)
"""

import os
import sys
import json
from datetime import datetime, timezone


# === KONSTANTEN ===
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, 'data')


# === HELPER FUNKTIONEN ===
def load_json(filename):
    """Lädt JSON-Datei aus data/ Verzeichnis"""
    try:
        filepath = os.path.join(DATA_DIR, filename)
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_json(filename, data):
    """Speichert Daten als JSON in data/ Verzeichnis"""
    os.makedirs(DATA_DIR, exist_ok=True)
    filepath = os.path.join(DATA_DIR, filename)
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def generate_id(prefix, existing_items):
    """Generiert neue ID im Format prefix-001, prefix-002, etc."""
    if not existing_items:
        return f"{prefix}-001"

    max_num = 0
    for item in existing_items:
        item_id = item.get('id', '')
        if item_id.startswith(f"{prefix}-"):
            try:
                num = int(item_id.split('-')[1])
                max_num = max(max_num, num)
            except (IndexError, ValueError):
                continue

    return f"{prefix}-{str(max_num + 1).zfill(3)}"


# === MCP TOOLS ===

def hausverwaltung_uebersicht():
    """Dashboard: Objekte, Einheiten, Mieter, Monatseinnahmen"""
    properties = load_json('properties.json')
    units = load_json('units.json')
    tenants = load_json('tenants.json')

    # Berechne Monatseinnahmen (Warmmiete aller Einheiten)
    monatseinnahmen = sum(u.get('warmmiete_eur', 0) for u in units)

    # Berechne aktive Mieter
    aktive_mieter = sum(1 for t in tenants if t.get('aktiv', True))

    return {
        'anzahl_objekte': len(properties),
        'anzahl_einheiten': len(units),
        'anzahl_mieter': len(tenants),
        'aktive_mieter': aktive_mieter,
        'monatseinnahmen_eur': round(monatseinnahmen, 2),
        'jahreseinnahmen_eur': round(monatseinnahmen * 12, 2)
    }


def hausverwaltung_einheit(einheit_id):
    """Details einer Einheit inkl. Mieter + Vertrag"""
    units = load_json('units.json')
    unit = next((u for u in units if u['id'] == einheit_id), None)

    if not unit:
        return {'error': f'Einheit {einheit_id} nicht gefunden'}

    # Lade Mieter
    tenants = load_json('tenants.json')
    tenant_id = unit.get('current_tenant_id')
    tenant = None
    if tenant_id:
        tenant = next((t for t in tenants if t['id'] == tenant_id), None)

    # Lade Vertrag
    contracts = load_json('contracts.json')
    contract = next((c for c in contracts if c.get('unit_id') == einheit_id and c.get('ende') is None), None)

    # Lade Property
    properties = load_json('properties.json')
    property_id = unit.get('property_id')
    property_obj = next((p for p in properties if p['id'] == property_id), None) if property_id else None

    return {
        'einheit': unit,
        'mieter': tenant,
        'vertrag': contract,
        'objekt': property_obj
    }


def hausverwaltung_ausgabe_erfassen(property_id, kategorie, bezeichnung, betrag_eur, datum):
    """Neue Ausgabe erfassen"""
    expenses = load_json('expenses.json')
    new_id = generate_id('exp', expenses)

    # Extrahiere Jahr aus Datum (Format: YYYY-MM-DD)
    try:
        jahr = int(datum.split('-')[0])
    except (ValueError, AttributeError):
        jahr = datetime.now().year

    new_expense = {
        'id': new_id,
        'property_id': property_id,
        'kategorie': kategorie,
        'bezeichnung': bezeichnung,
        'betrag_eur': float(betrag_eur),
        'datum': datum,
        'abrechnungsjahr': jahr,
        'umlageschluessel': 'nach_flaeche',  # Standard
        'paperless_doc_id': None
    }

    expenses.append(new_expense)
    save_json('expenses.json', expenses)

    return {
        'erfolg': True,
        'ausgabe': new_expense
    }


def hausverwaltung_nebenkostenabrechnung(einheit_id, jahr):
    """Berechnung der Nebenkostenabrechnung für eine Einheit"""
    jahr = int(jahr)

    # Lade Einheit
    units = load_json('units.json')
    unit = next((u for u in units if u['id'] == einheit_id), None)
    if not unit:
        return {'error': f'Einheit {einheit_id} nicht gefunden'}

    # Lade Ausgaben des Jahres
    expenses = load_json('expenses.json')
    year_expenses = [e for e in expenses if e.get('abrechnungsjahr') == jahr]

    # Berechne Umlagen
    all_units = load_json('units.json')
    total_flaeche = sum(u.get('flaeche_m2', 0) for u in all_units)

    tenants = load_json('tenants.json')
    unit_tenant = next((t for t in tenants if t['id'] == unit.get('current_tenant_id')), None)
    personen = unit_tenant.get('personen_im_haushalt', 1) if unit_tenant else 1
    anzahl_einheiten = len(all_units)

    kosten_detail = []
    gesamt_umlage = 0

    for expense in year_expenses:
        betrag = expense.get('betrag_eur', 0)
        schluessel = expense.get('umlageschluessel', '')

        if schluessel == 'nach_flaeche':
            anteil = (unit.get('flaeche_m2', 0) / total_flaeche) if total_flaeche > 0 else 0
        elif schluessel == 'nach_personen':
            total_personen = sum(t.get('personen_im_haushalt', 1) for t in tenants)
            anteil = personen / total_personen if total_personen > 0 else 0
        elif schluessel == 'nach_einheit':
            anteil = 1 / anzahl_einheiten if anzahl_einheiten > 0 else 0
        else:
            anteil = 0

        kosten_einheit = betrag * anteil
        gesamt_umlage += kosten_einheit

        kosten_detail.append({
            'kategorie': expense.get('kategorie'),
            'bezeichnung': expense.get('bezeichnung'),
            'gesamt_eur': round(betrag, 2),
            'schluessel': schluessel,
            'anteil_prozent': round(anteil * 100, 2),
            'kosten_einheit_eur': round(kosten_einheit, 2)
        })

    # Vorauszahlungen berechnen
    vorauszahlung_monat = unit.get('nebenkosten_vorauszahlung_eur', 0)
    vorauszahlung_jahr = vorauszahlung_monat * 12
    nachzahlung = gesamt_umlage - vorauszahlung_jahr

    return {
        'einheit_id': einheit_id,
        'einheit': unit.get('bezeichnung'),
        'jahr': jahr,
        'kosten_detail': kosten_detail,
        'gesamt_umlage_eur': round(gesamt_umlage, 2),
        'vorauszahlung_jahr_eur': round(vorauszahlung_jahr, 2),
        'nachzahlung_eur': round(nachzahlung, 2),
        'guthaben': nachzahlung < 0
    }


def hausverwaltung_dokument_verknuepfen(paperless_id, bezug_typ, bezug_id, typ):
    """Verknüpft ein Paperless-Dokument mit einem Bezug (contract, property, unit, expense)"""
    documents = load_json('documents.json')
    new_id = generate_id('doc', documents)

    new_doc = {
        'id': new_id,
        'paperless_id': int(paperless_id),
        'typ': typ,  # mietvertrag, rechnung, nebenkosten, etc.
        'bezug_typ': bezug_typ,  # contract, property, unit, expense
        'bezug_id': bezug_id,
        'titel': f'{typ} (Paperless #{paperless_id})',
        'hinzugefuegt_am': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
    }

    documents.append(new_doc)
    save_json('documents.json', documents)

    return {
        'erfolg': True,
        'dokument': new_doc
    }


def hausverwaltung_zaehlerstand(einheit_id, typ, stand, datum):
    """Erfasst einen Zählerstand (wasser, strom, heizung)"""
    readings = load_json('readings.json')
    new_id = generate_id('reading', readings)

    new_reading = {
        'id': new_id,
        'unit_id': einheit_id,
        'typ': typ,  # wasser, strom, heizung
        'zaehlerstand': float(stand),
        'datum': datum,
        'notiz': ''
    }

    readings.append(new_reading)
    save_json('readings.json', readings)

    return {
        'erfolg': True,
        'zaehlerstand': new_reading
    }


def hausverwaltung_finanzen(jahr):
    """Finanzübersicht: Einnahmen vs Ausgaben, Gewinn/Verlust"""
    jahr = int(jahr)

    # Einnahmen berechnen (Warmmiete * 12 Monate)
    units = load_json('units.json')
    monatseinnahmen = sum(u.get('warmmiete_eur', 0) for u in units)
    jahreseinnahmen = monatseinnahmen * 12

    # Ausgaben des Jahres
    expenses = load_json('expenses.json')
    year_expenses = [e for e in expenses if e.get('abrechnungsjahr') == jahr]
    jahresausgaben = sum(e.get('betrag_eur', 0) for e in year_expenses)

    # Nach Kategorie aufschlüsseln
    ausgaben_nach_kategorie = {}
    for expense in year_expenses:
        kategorie = expense.get('kategorie', 'unbekannt')
        ausgaben_nach_kategorie[kategorie] = ausgaben_nach_kategorie.get(kategorie, 0) + expense.get('betrag_eur', 0)

    # Gewinn/Verlust
    gewinn = jahreseinnahmen - jahresausgaben

    return {
        'jahr': jahr,
        'einnahmen_eur': round(jahreseinnahmen, 2),
        'ausgaben_eur': round(jahresausgaben, 2),
        'gewinn_eur': round(gewinn, 2),
        'gewinn_prozent': round((gewinn / jahreseinnahmen * 100) if jahreseinnahmen > 0 else 0, 2),
        'ausgaben_nach_kategorie': {k: round(v, 2) for k, v in ausgaben_nach_kategorie.items()}
    }


# === MCP PROTOKOLL ===

def handle_request(request):
    """Verarbeitet eine MCP-Anfrage und gibt die Antwort zurück"""
    method = request.get('method')
    params = request.get('params', {})

    try:
        if method == 'hausverwaltung_uebersicht':
            result = hausverwaltung_uebersicht()

        elif method == 'hausverwaltung_einheit':
            einheit_id = params.get('einheit_id')
            if not einheit_id:
                return {'error': 'missing parameter einheit_id'}
            result = hausverwaltung_einheit(einheit_id)

        elif method == 'hausverwaltung_ausgabe_erfassen':
            required = ['property_id', 'kategorie', 'bezeichnung', 'betrag_eur', 'datum']
            for param in required:
                if param not in params:
                    return {'error': f'missing parameter {param}'}
            result = hausverwaltung_ausgabe_erfassen(
                params['property_id'],
                params['kategorie'],
                params['bezeichnung'],
                params['betrag_eur'],
                params['datum']
            )

        elif method == 'hausverwaltung_nebenkostenabrechnung':
            einheit_id = params.get('einheit_id')
            jahr = params.get('jahr')
            if not einheit_id or not jahr:
                return {'error': 'missing parameter einheit_id or jahr'}
            result = hausverwaltung_nebenkostenabrechnung(einheit_id, jahr)

        elif method == 'hausverwaltung_dokument_verknuepfen':
            required = ['paperless_id', 'bezug_typ', 'bezug_id', 'typ']
            for param in required:
                if param not in params:
                    return {'error': f'missing parameter {param}'}
            result = hausverwaltung_dokument_verknuepfen(
                params['paperless_id'],
                params['bezug_typ'],
                params['bezug_id'],
                params['typ']
            )

        elif method == 'hausverwaltung_zaehlerstand':
            required = ['einheit_id', 'typ', 'stand', 'datum']
            for param in required:
                if param not in params:
                    return {'error': f'missing parameter {param}'}
            result = hausverwaltung_zaehlerstand(
                params['einheit_id'],
                params['typ'],
                params['stand'],
                params['datum']
            )

        elif method == 'hausverwaltung_finanzen':
            jahr = params.get('jahr')
            if not jahr:
                return {'error': 'missing parameter jahr'}
            result = hausverwaltung_finanzen(jahr)

        else:
            return {'error': 'unknown method'}

        return result

    except Exception as e:
        return {'error': f'internal error: {str(e)}'}


def main():
    """Hauptfunktion: Liest JSON-Line von stdin, gibt JSON-Line auf stdout"""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue

        try:
            request = json.loads(line)
            response = handle_request(request)
            print(json.dumps(response, ensure_ascii=False))
            sys.stdout.flush()
        except json.JSONDecodeError:
            print(json.dumps({'error': 'invalid json'}))
            sys.stdout.flush()


if __name__ == '__main__':
    main()
