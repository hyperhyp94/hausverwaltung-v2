#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Hausverwaltung v2 - Flask Server
Phase 1: REST-API Skelett + Statische Datei-Auslieferung
"""

import os
import json
from datetime import datetime
from flask import Flask, jsonify, request, send_from_directory
import requests

# Flask App initialisieren
app = Flask(__name__)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, 'data')
BILLING_DIR = os.path.join(DATA_DIR, 'abrechnungen')

# Paperless-Konfiguration
PAPERLESS_URL = os.environ.get('PAPERLESS_URL', 'http://192.168.1.134:8081')
PAPERLESS_TOKEN = os.environ.get('PAPERLESS_TOKEN', '')

# Hilfsfunktionen
def load_json(filename):
    """Lädt JSON-Datei aus data/ Verzeichnis"""
    try:
        filepath = os.path.join(DATA_DIR, filename)
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return []
    except json.JSONDecodeError:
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

def fetch_paperless_doc(doc_id):
    """Holt Metadaten eines Paperless-Dokuments"""
    if not PAPERLESS_TOKEN:
        return None

    try:
        url = f"{PAPERLESS_URL}/api/documents/{doc_id}/"
        headers = {"Authorization": f"Token {PAPERLESS_TOKEN}"}
        response = requests.get(url, headers=headers, timeout=10)

        if response.status_code == 200:
            return response.json()
        return None
    except Exception as e:
        print(f"Paperless API Error: {e}")
        return None

def fetch_paperless_content(doc_id):
    """Lädt den Inhalt (PDF) eines Paperless-Dokuments"""
    if not PAPERLESS_TOKEN:
        return None

    try:
        url = f"{PAPERLESS_URL}/api/documents/{doc_id}/download/"
        headers = {"Authorization": f"Token {PAPERLESS_TOKEN}"}
        response = requests.get(url, headers=headers, timeout=30)

        if response.status_code == 200:
            return response.content
        return None
    except Exception as e:
        print(f"Paperless Content Error: {e}")
        return None

# CORS-Header für LAN-Zugriff
@app.after_request
def add_cors_headers(response):
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type'
    return response

# Statische Dateien
@app.route('/')
def index():
    return send_from_directory(BASE_DIR, 'index.html')

@app.route('/META.json')
def meta():
    return send_from_directory(BASE_DIR, 'META.json')

# API-Routen

# Properties
@app.route('/api/properties', methods=['GET', 'POST'])
def api_properties():
    if request.method == 'GET':
        properties = load_json('properties.json')
        return jsonify(properties), 200

    elif request.method == 'POST':
        data = request.get_json()
        if not data:
            return jsonify({"error": "Bad Request - No JSON data"}), 400

        properties = load_json('properties.json')
        new_id = generate_id('prop', properties)

        new_property = {
            "id": new_id,
            "name": data.get('name', ''),
            "adresse": data.get('adresse', {}),
            "baujahr": data.get('baujahr'),
            "gesamtflaeche_m2": data.get('gesamtflaeche_m2'),
            "heizungsart": data.get('heizungsart', ''),
            "created_at": datetime.utcnow().isoformat() + 'Z'
        }

        properties.append(new_property)
        save_json('properties.json', properties)
        return jsonify(new_property), 201

@app.route('/api/properties/<id>', methods=['GET', 'PUT', 'DELETE'])
def api_property(id):
    properties = load_json('properties.json')

    if request.method == 'GET':
        prop = next((p for p in properties if p['id'] == id), None)
        if not prop:
            return jsonify({"error": "Property not found"}), 404
        return jsonify(prop), 200

    elif request.method == 'PUT':
        data = request.get_json()
        if not data:
            return jsonify({"error": "Bad Request - No JSON data"}), 400

        prop_idx = next((i for i, p in enumerate(properties) if p['id'] == id), None)
        if prop_idx is None:
            return jsonify({"error": "Property not found"}), 404

        properties[prop_idx].update({
            k: v for k, v in data.items() if k != 'id'
        })

        save_json('properties.json', properties)
        return jsonify(properties[prop_idx]), 200

    elif request.method == 'DELETE':
        prop_idx = next((i for i, p in enumerate(properties) if p['id'] == id), None)
        if prop_idx is None:
            return jsonify({"error": "Property not found"}), 404

        deleted_prop = properties.pop(prop_idx)
        save_json('properties.json', properties)
        return jsonify({"message": "Property deleted", "id": id}), 200

@app.route('/api/properties/<id>/units', methods=['GET'])
def api_property_units(id):
    properties = load_json('properties.json')
    prop = next((p for p in properties if p['id'] == id), None)
    if not prop:
        return jsonify({"error": "Property not found"}), 404

    units = load_json('units.json')
    property_units = [u for u in units if u.get('property_id') == id]
    return jsonify(property_units), 200

# Units
@app.route('/api/units', methods=['GET', 'POST'])
def api_units():
    if request.method == 'GET':
        units = load_json('units.json')
        tenants = load_json('tenants.json')

        # Anreichern mit Mieter-Namen
        for unit in units:
            tenant_id = unit.get('current_tenant_id')
            if tenant_id:
                tenant = next((t for t in tenants if t['id'] == tenant_id), None)
                if tenant:
                    unit['tenant_name'] = f"{tenant.get('name', '')} {tenant.get('nachname', '')}".strip()

        return jsonify(units), 200

    elif request.method == 'POST':
        data = request.get_json()
        if not data:
            return jsonify({"error": "Bad Request - No JSON data"}), 400

        units = load_json('units.json')
        new_id = generate_id('unit', units)

        new_unit = {
            "id": new_id,
            "property_id": data.get('property_id', ''),
            "bezeichnung": data.get('bezeichnung', ''),
            "lage": data.get('lage', ''),
            "flaeche_m2": data.get('flaeche_m2'),
            "zimmer": data.get('zimmer'),
            "current_tenant_id": data.get('current_tenant_id'),
            "kaltmiete_eur": data.get('kaltmiete_eur'),
            "nebenkosten_vorauszahlung_eur": data.get('nebenkosten_vorauszahlung_eur'),
            "warmmiete_eur": data.get('warmmiete_eur')
        }

        units.append(new_unit)
        save_json('units.json', units)
        return jsonify(new_unit), 201

@app.route('/api/units/<id>', methods=['GET', 'PUT'])
def api_unit(id):
    units = load_json('units.json')

    if request.method == 'GET':
        unit = next((u for u in units if u['id'] == id), None)
        if not unit:
            return jsonify({"error": "Unit not found"}), 404

        # Anreichern mit Mieter-Name
        tenant_id = unit.get('current_tenant_id')
        if tenant_id:
            tenants = load_json('tenants.json')
            tenant = next((t for t in tenants if t['id'] == tenant_id), None)
            if tenant:
                unit['tenant_name'] = f"{tenant.get('name', '')} {tenant.get('nachname', '')}".strip()

        return jsonify(unit), 200

    elif request.method == 'PUT':
        data = request.get_json()
        if not data:
            return jsonify({"error": "Bad Request - No JSON data"}), 400

        unit_idx = next((i for i, u in enumerate(units) if u['id'] == id), None)
        if unit_idx is None:
            return jsonify({"error": "Unit not found"}), 404

        units[unit_idx].update({
            k: v for k, v in data.items() if k != 'id'
        })

        save_json('units.json', units)
        return jsonify(units[unit_idx]), 200

@app.route('/api/units/<id>/contract', methods=['GET'])
def api_unit_contract(id):
    units = load_json('units.json')
    unit = next((u for u in units if u['id'] == id), None)
    if not unit:
        return jsonify({"error": "Unit not found"}), 404

    contracts = load_json('contracts.json')
    # Aktueller Vertrag = unit_id matches und ende ist null
    current_contract = next((c for c in contracts if c.get('unit_id') == id and c.get('ende') is None), None)

    if not current_contract:
        return jsonify({"error": "No active contract found"}), 404

    return jsonify(current_contract), 200

# Tenants
@app.route('/api/tenants', methods=['GET', 'POST'])
def api_tenants():
    if request.method == 'GET':
        tenants = load_json('tenants.json')
        units = load_json('units.json')

        # Anreichern mit Unit-Info
        for tenant in tenants:
            unit = next((u for u in units if u.get('current_tenant_id') == tenant['id']), None)
            if unit:
                tenant['unit_bezeichnung'] = unit.get('bezeichnung', '')
                tenant['unit_id'] = unit.get('id', '')

        return jsonify(tenants), 200

    elif request.method == 'POST':
        data = request.get_json()
        if not data:
            return jsonify({"error": "Bad Request - No JSON data"}), 400

        tenants = load_json('tenants.json')
        new_id = generate_id('tenant', tenants)

        new_tenant = {
            "id": new_id,
            "name": data.get('name', ''),
            "nachname": data.get('nachname', ''),
            "email": data.get('email'),
            "telefon": data.get('telefon'),
            "personen_im_haushalt": data.get('personen_im_haushalt', 1),
            "einzug": data.get('einzug'),
            "auszug": data.get('auszug'),
            "aktiv": data.get('aktiv', True)
        }

        tenants.append(new_tenant)
        save_json('tenants.json', tenants)
        return jsonify(new_tenant), 201

@app.route('/api/tenants/<id>', methods=['GET', 'PUT'])
def api_tenant(id):
    tenants = load_json('tenants.json')

    if request.method == 'GET':
        tenant = next((t for t in tenants if t['id'] == id), None)
        if not tenant:
            return jsonify({"error": "Tenant not found"}), 404

        # Anreichern mit Unit-Info
        units = load_json('units.json')
        unit = next((u for u in units if u.get('current_tenant_id') == id), None)
        if unit:
            tenant['unit_bezeichnung'] = unit.get('bezeichnung', '')
            tenant['unit_id'] = unit.get('id', '')

        return jsonify(tenant), 200

    elif request.method == 'PUT':
        data = request.get_json()
        if not data:
            return jsonify({"error": "Bad Request - No JSON data"}), 400

        tenant_idx = next((i for i, t in enumerate(tenants) if t['id'] == id), None)
        if tenant_idx is None:
            return jsonify({"error": "Tenant not found"}), 404

        tenants[tenant_idx].update({
            k: v for k, v in data.items() if k != 'id'
        })

        save_json('tenants.json', tenants)
        return jsonify(tenants[tenant_idx]), 200

# Contracts
@app.route('/api/contracts', methods=['GET', 'POST'])
def api_contracts():
    if request.method == 'GET':
        contracts = load_json('contracts.json')
        return jsonify(contracts), 200

    elif request.method == 'POST':
        data = request.get_json()
        if not data:
            return jsonify({"error": "Bad Request - No JSON data"}), 400

        contracts = load_json('contracts.json')
        new_id = generate_id('contract', contracts)

        new_contract = {
            "id": new_id,
            "unit_id": data.get('unit_id', ''),
            "tenant_id": data.get('tenant_id', ''),
            "beginn": data.get('beginn'),
            "ende": data.get('ende'),
            "kaltmiete_eur": data.get('kaltmiete_eur'),
            "nebenkosten_vorauszahlung_eur": data.get('nebenkosten_vorauszahlung_eur'),
            "kaution_eur": data.get('kaution_eur'),
            "paperless_doc_id": data.get('paperless_doc_id'),
            "notizen": data.get('notizen', '')
        }

        contracts.append(new_contract)
        save_json('contracts.json', contracts)
        return jsonify(new_contract), 201

@app.route('/api/contracts/<id>', methods=['GET', 'PUT'])
def api_contract(id):
    contracts = load_json('contracts.json')

    if request.method == 'GET':
        contract = next((c for c in contracts if c['id'] == id), None)
        if not contract:
            return jsonify({"error": "Contract not found"}), 404
        return jsonify(contract), 200

    elif request.method == 'PUT':
        data = request.get_json()
        if not data:
            return jsonify({"error": "Bad Request - No JSON data"}), 400

        contract_idx = next((i for i, c in enumerate(contracts) if c['id'] == id), None)
        if contract_idx is None:
            return jsonify({"error": "Contract not found"}), 404

        contracts[contract_idx].update({
            k: v for k, v in data.items() if k != 'id'
        })

        save_json('contracts.json', contracts)
        return jsonify(contracts[contract_idx]), 200

# Expenses
@app.route('/api/expenses', methods=['GET', 'POST'])
def api_expenses():
    if request.method == 'GET':
        expenses = load_json('expenses.json')

        # Filter nach Jahr (Query-Parameter)
        year = request.args.get('year')
        if year:
            try:
                year = int(year)
                expenses = [e for e in expenses if e.get('abrechnungsjahr') == year]
            except ValueError:
                pass

        return jsonify(expenses), 200

    elif request.method == 'POST':
        data = request.get_json()
        if not data:
            return jsonify({"error": "Bad Request - No JSON data"}), 400

        expenses = load_json('expenses.json')
        new_id = generate_id('exp', expenses)

        new_expense = {
            "id": new_id,
            "property_id": data.get('property_id', ''),
            "kategorie": data.get('kategorie', ''),
            "bezeichnung": data.get('bezeichnung', ''),
            "betrag_eur": data.get('betrag_eur', 0),
            "datum": data.get('datum'),
            "abrechnungsjahr": data.get('abrechnungsjahr'),
            "umlageschluessel": data.get('umlageschluessel', ''),
            "paperless_doc_id": data.get('paperless_doc_id')
        }

        expenses.append(new_expense)
        save_json('expenses.json', expenses)
        return jsonify(new_expense), 201

@app.route('/api/expenses/<id>', methods=['GET', 'PUT', 'DELETE'])
def api_expense(id):
    expenses = load_json('expenses.json')

    if request.method == 'GET':
        expense = next((e for e in expenses if e['id'] == id), None)
        if not expense:
            return jsonify({"error": "Expense not found"}), 404
        return jsonify(expense), 200

    elif request.method == 'PUT':
        data = request.get_json()
        if not data:
            return jsonify({"error": "Bad Request - No JSON data"}), 400

        expense_idx = next((i for i, e in enumerate(expenses) if e['id'] == id), None)
        if expense_idx is None:
            return jsonify({"error": "Expense not found"}), 404

        expenses[expense_idx].update({
            k: v for k, v in data.items() if k != 'id'
        })

        save_json('expenses.json', expenses)
        return jsonify(expenses[expense_idx]), 200

    elif request.method == 'DELETE':
        expense_idx = next((i for i, e in enumerate(expenses) if e['id'] == id), None)
        if expense_idx is None:
            return jsonify({"error": "Expense not found"}), 404

        deleted_expense = expenses.pop(expense_idx)
        save_json('expenses.json', expenses)
        return jsonify({"message": "Expense deleted", "id": id}), 200

@app.route('/api/expenses/summary', methods=['GET'])
def api_expenses_summary():
    expenses = load_json('expenses.json')

    # Filter nach Jahr (Query-Parameter)
    year = request.args.get('year')
    if year:
        try:
            year = int(year)
            expenses = [e for e in expenses if e.get('abrechnungsjahr') == year]
        except ValueError:
            pass

    # Berechne Summen
    total = sum(e.get('betrag_eur', 0) for e in expenses)

    by_category = {}
    for expense in expenses:
        category = expense.get('kategorie', 'unbekannt')
        by_category[category] = by_category.get(category, 0) + expense.get('betrag_eur', 0)

    return jsonify({
        "total": total,
        "by_category": by_category
    }), 200

# Readings
@app.route('/api/readings', methods=['GET', 'POST'])
def api_readings():
    if request.method == 'GET':
        readings = load_json('readings.json')

        # Filter nach unit_id und typ (Query-Parameter)
        unit_id = request.args.get('unit_id')
        typ = request.args.get('typ')

        if unit_id:
            readings = [r for r in readings if r.get('unit_id') == unit_id]
        if typ:
            readings = [r for r in readings if r.get('typ') == typ]

        return jsonify(readings), 200

    elif request.method == 'POST':
        data = request.get_json()
        if not data:
            return jsonify({"error": "Bad Request - No JSON data"}), 400

        readings = load_json('readings.json')
        new_id = generate_id('reading', readings)

        new_reading = {
            "id": new_id,
            "unit_id": data.get('unit_id', ''),
            "typ": data.get('typ', ''),  # wasser, strom, heizung
            "zaehlerstand": data.get('zaehlerstand', 0),
            "datum": data.get('datum'),
            "notiz": data.get('notiz', '')
        }

        readings.append(new_reading)
        save_json('readings.json', readings)
        return jsonify(new_reading), 201

# Billing
@app.route('/api/billing/preview', methods=['GET'])
def api_billing_preview():
    einheit_id = request.args.get('einheit_id')
    jahr = request.args.get('jahr')

    if not einheit_id or not jahr:
        return jsonify({"error": "Bad Request - einheit_id and jahr required"}), 400

    try:
        jahr = int(jahr)
    except ValueError:
        return jsonify({"error": "Bad Request - jahr must be integer"}), 400

    # Lade Daten
    units = load_json('units.json')
    unit = next((u for u in units if u['id'] == einheit_id), None)
    if not unit:
        return jsonify({"error": "Unit not found"}), 404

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
            total_personen_calc = sum(t.get('personen_im_haushalt', 1) for t in tenants)
            anteil = personen / total_personen_calc if total_personen_calc > 0 else 0
        elif schluessel == 'nach_einheit':
            anteil = 1 / anzahl_einheiten if anzahl_einheiten > 0 else 0
        else:
            anteil = 0

        kosten_einheit = betrag * anteil
        gesamt_umlage += kosten_einheit

        kosten_detail.append({
            "kategorie": expense.get('kategorie'),
            "bezeichnung": expense.get('bezeichnung'),
            "gesamt": betrag,
            "schluessel": schluessel,
            "anteil_prozent": round(anteil * 100, 2),
            "kosten_einheit": round(kosten_einheit, 2)
        })

    # Vorauszahlungen berechnen
    vorauszahlung_jahr = unit.get('nebenkosten_vorauszahlung_eur', 0) * 12

    return jsonify({
        "einheit": unit.get('bezeichnung'),
        "jahr": jahr,
        "kosten_detail": kosten_detail,
        "gesamt_umlage": round(gesamt_umlage, 2),
        "vorauszahlung_jahr": vorauszahlung_jahr,
        "nachzahlung": round(gesamt_umlage - vorauszahlung_jahr, 2)
    }), 200

@app.route('/api/billing/generate', methods=['POST'])
def api_billing_generate():
    data = request.get_json()
    if not data:
        return jsonify({"error": "Bad Request - No JSON data"}), 400

    einheit_id = data.get('einheit_id')
    jahr = data.get('jahr')

    if not einheit_id or not jahr:
        return jsonify({"error": "Bad Request - einheit_id and jahr required"}), 400

    try:
        jahr = int(jahr)
    except ValueError:
        return jsonify({"error": "Bad Request - jahr must be integer"}), 400

    # Lade Daten wie in preview
    units = load_json('units.json')
    unit = next((u for u in units if u['id'] == einheit_id), None)
    if not unit:
        return jsonify({"error": "Unit not found"}), 404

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
            total_personen_calc = sum(t.get('personen_im_haushalt', 1) for t in tenants)
            anteil = personen / total_personen_calc if total_personen_calc > 0 else 0
        elif schluessel == 'nach_einheit':
            anteil = 1 / anzahl_einheiten if anzahl_einheiten > 0 else 0
        else:
            anteil = 0

        kosten_einheit = betrag * anteil
        gesamt_umlage += kosten_einheit

        kosten_detail.append({
            "kategorie": expense.get('kategorie'),
            "bezeichnung": expense.get('bezeichnung'),
            "gesamt": betrag,
            "schluessel": schluessel,
            "anteil_prozent": round(anteil * 100, 2),
            "kosten_einheit": round(kosten_einheit, 2)
        })

    vorauszahlung_jahr = unit.get('nebenkosten_vorauszahlung_eur', 0) * 12
    nachzahlung = gesamt_umlage - vorauszahlung_jahr

    # Generiere HTML für Abrechnung
    mieter_name = f"{unit_tenant.get('name', '')} {unit_tenant.get('nachname', '')}".strip() if unit_tenant else "Unbekannt"

    kosten_rows = "\n".join([
        f"<tr><td>{k['kategorie']}</td><td>{k['bezeichnung']}</td><td style='text-align:right'>{k['kosten_einheit']:.2f} €</td></tr>"
        for k in kosten_detail
    ])

    html_content = f"""<!DOCTYPE html>
<html lang="de">
<head>
    <meta charset="UTF-8">
    <title>Nebenkostenabrechnung {jahr} - {unit.get('bezeichnung')}</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 40px; }}
        h1 {{ color: #333; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 20px; }}
        th, td {{ border: 1px solid #ccc; padding: 8px; text-align: left; }}
        th {{ background-color: #f0f0f0; }}
        .summary {{ margin-top: 30px; padding: 15px; background-color: #f9f9f9; border: 1px solid #ddd; }}
    </style>
</head>
<body>
    <h1>Nebenkostenabrechnung {jahr}</h1>
    <p><strong>Einheit:</strong> {unit.get('bezeichnung', '-')}</p>
    <p><strong>Mieter:</strong> {mieter_name}</p>
    <p><strong>Personen im Haushalt:</strong> {personen}</p>
    <p><strong>Fläche:</strong> {unit.get('flaeche_m2', '-')} m²</p>

    <h2>Kostenaufstellung</h2>
    <table>
        <thead>
            <tr>
                <th>Kategorie</th>
                <th>Bezeichnung</th>
                <th style="text-align:right">Anteil Mieter</th>
            </tr>
        </thead>
        <tbody>
            {kosten_rows}
        </tbody>
    </table>

    <div class="summary">
        <p><strong>Gesamt Nebenkosten:</strong> {gesamt_umlage:.2f} €</p>
        <p><strong>Vorauszahlungen {jahr}:</strong> {vorauszahlung_jahr:.2f} €</p>
        <p><strong>{"Nachzahlung" if nachzahlung >= 0 else "Guthaben"}:</strong> {abs(nachzahlung):.2f} €</p>
    </div>

    <p style="margin-top: 40px; font-size: 0.9em; color: #666;">
        Erstellt am {datetime.utcnow().strftime('%d.%m.%Y')}
    </p>
</body>
</html>"""

    # Speichere als HTML-Datei
    os.makedirs(BILLING_DIR, exist_ok=True)
    filename = f"abrechnung_{einheit_id}_{jahr}.html"
    filepath = os.path.join(BILLING_DIR, filename)

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(html_content)

    return jsonify({
        "message": "Abrechnung erfolgreich erstellt",
        "pdf_path": filepath,
        "url": f"/api/billing/download/{filename}",
        "filename": filename
    }), 200

@app.route('/api/billing/download/<filename>', methods=['GET'])
def api_billing_download(filename):
    """Download einer generierten Abrechnung"""
    try:
        return send_from_directory(BILLING_DIR, filename, as_attachment=True)
    except FileNotFoundError:
        return jsonify({"error": "File not found"}), 404

# Documents
@app.route('/api/documents', methods=['GET'])
def api_documents():
    documents = load_json('documents.json')
    return jsonify(documents), 200

@app.route('/api/documents/<id>/content', methods=['GET'])
def api_document_content(id):
    documents = load_json('documents.json')
    doc = next((d for d in documents if d['id'] == id), None)
    if not doc:
        return jsonify({"error": "Document not found"}), 404

    paperless_id = doc.get('paperless_id')
    if not paperless_id:
        return jsonify({"error": "No Paperless ID"}), 404

    # Lade tatsächlichen Content von Paperless
    content = fetch_paperless_content(paperless_id)
    if content is None:
        return jsonify({"error": "Could not fetch content from Paperless"}), 503

    # Sende PDF-Inhalt direkt zurück
    from flask import Response
    return Response(
        content,
        mimetype='application/pdf',
        headers={"Content-Disposition": f"inline; filename=document_{paperless_id}.pdf"}
    )

@app.route('/api/documents/link', methods=['POST'])
def api_documents_link():
    data = request.get_json()
    if not data:
        return jsonify({"error": "Bad Request - No JSON data"}), 400

    documents = load_json('documents.json')
    new_id = generate_id('doc', documents)

    new_doc = {
        "id": new_id,
        "paperless_id": data.get('paperless_id'),
        "typ": data.get('typ', ''),  # mietvertrag, nebenkosten, rechnung, etc.
        "bezug_typ": data.get('bezug_typ', ''),  # contract, property, unit, expense
        "bezug_id": data.get('bezug_id', ''),
        "titel": data.get('titel', ''),
        "hinzugefuegt_am": datetime.utcnow().isoformat() + 'Z'
    }

    documents.append(new_doc)
    save_json('documents.json', documents)
    return jsonify(new_doc), 201

# Fehlerbehandlung
@app.errorhandler(404)
def not_found(error):
    return jsonify({"error": "Not Found"}), 404

@app.errorhandler(500)
def internal_error(error):
    return jsonify({"error": "Internal Server Error"}), 500

if __name__ == '__main__':
    port = int(os.environ.get('TOOL_PORT', '5001'))
    print(f"Hausverwaltung v2 läuft auf http://0.0.0.0:{port}")
    app.run(host='0.0.0.0', port=port, debug=False)
