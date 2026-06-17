"""Property-Datenmodell mit JSON-Persistenz"""
import json
import os
from typing import List, Dict, Optional
from datetime import datetime

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data')
PROPERTIES_FILE = os.path.join(DATA_DIR, 'properties.json')


class Property:
    """Objekt/Immobilie mit Einheiten"""

    def __init__(self, data: Dict):
        self.objekt_id = data.get('objekt_id')
        self.objektart = data.get('objektart', 'wohnung')
        self.adresse = data.get('adresse', {})
        self.flaechen = data.get('flaechen', {})
        self.zimmer = data.get('zimmer', {})
        self.baujahr = data.get('baujahr')
        self.letzte_modernisierung = data.get('letzte_modernisierung')
        self.energieausweis = data.get('energieausweis', {})
        self.ausstattung = data.get('ausstattung', {})
        self.verwaltung = data.get('verwaltung', {})
        self.einheiten = data.get('einheiten', [])

    def to_dict(self) -> Dict:
        """Konvertiere zu Dict"""
        return {
            'objekt_id': self.objekt_id,
            'objektart': self.objektart,
            'adresse': self.adresse,
            'flaechen': self.flaechen,
            'zimmer': self.zimmer,
            'baujahr': self.baujahr,
            'letzte_modernisierung': self.letzte_modernisierung,
            'energieausweis': self.energieausweis,
            'ausstattung': self.ausstattung,
            'verwaltung': self.verwaltung,
            'einheiten': self.einheiten
        }

    @staticmethod
    def _ensure_data_dir():
        """Stelle sicher dass data/ existiert"""
        os.makedirs(DATA_DIR, exist_ok=True)
        if not os.path.exists(PROPERTIES_FILE):
            with open(PROPERTIES_FILE, 'w') as f:
                json.dump([], f)

    @staticmethod
    def _read_all() -> List[Dict]:
        """Lese alle Properties aus JSON"""
        Property._ensure_data_dir()
        try:
            with open(PROPERTIES_FILE, 'r') as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return []

    @staticmethod
    def _write_all(properties: List[Dict]):
        """Schreibe alle Properties nach JSON"""
        Property._ensure_data_dir()
        with open(PROPERTIES_FILE, 'w') as f:
            json.dump(properties, f, indent=2, ensure_ascii=False)

    @staticmethod
    def get_all() -> List['Property']:
        """Hole alle Properties"""
        data = Property._read_all()
        return [Property(p) for p in data]

    @staticmethod
    def get_by_id(objekt_id: str) -> Optional['Property']:
        """Hole Property by ID"""
        data = Property._read_all()
        for p in data:
            if p.get('objekt_id') == objekt_id:
                return Property(p)
        return None

    @staticmethod
    def create(data: Dict) -> 'Property':
        """Erstelle neues Property"""
        properties = Property._read_all()

        # Generiere ID wenn nicht vorhanden
        if not data.get('objekt_id'):
            data['objekt_id'] = f"OBJ-{len(properties) + 1:04d}"

        properties.append(data)
        Property._write_all(properties)
        return Property(data)

    @staticmethod
    def update(objekt_id: str, data: Dict) -> Optional['Property']:
        """Update Property"""
        properties = Property._read_all()

        for i, p in enumerate(properties):
            if p.get('objekt_id') == objekt_id:
                # Behalte ID bei
                data['objekt_id'] = objekt_id
                properties[i] = data
                Property._write_all(properties)
                return Property(data)

        return None

    @staticmethod
    def delete(objekt_id: str) -> bool:
        """Lösche Property"""
        properties = Property._read_all()
        new_properties = [p for p in properties if p.get('objekt_id') != objekt_id]

        if len(new_properties) < len(properties):
            Property._write_all(new_properties)
            return True
        return False

    def get_einheit(self, einheit_id: str) -> Optional[Dict]:
        """Hole spezifische Einheit"""
        for einheit in self.einheiten:
            if einheit.get('einheit_id') == einheit_id:
                return einheit
        return None
