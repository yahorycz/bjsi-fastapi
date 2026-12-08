"""Test poprawy jakości: czytelne komunikaty błędów 422.

Domyślnie testowana jest wersja po poprawie (app_example.main).
Wersję przed poprawą testujemy poleceniem:
APP_MODULE=app_example.main_przed_poprawa python -m pytest tests/test_poprawa_422.py -v
"""
import importlib
import os

from fastapi.testclient import TestClient

MODULE = os.environ.get("APP_MODULE", "app_example.main")
client = TestClient(importlib.import_module(MODULE).app)


def komunikaty(odpowiedz):
    return odpowiedz.json().get("komunikaty", [])


def test_zly_typ_numeru_sali_daje_czytelny_komunikat():
    odp = client.post("/bookings", json={"room_id": "abc", "guest": "Ola", "day": "2026-12-24"})
    assert odp.status_code == 422
    assert any("numer sali" in k for k in komunikaty(odp))


def test_zly_format_daty_podpowiada_poprawny_format():
    odp = client.post("/bookings", json={"room_id": 1, "guest": "Ola", "day": "24.12.2026"})
    assert odp.status_code == 422
    assert any("RRRR-MM-DD" in k for k in komunikaty(odp))


def test_brak_pola_jest_opisany_i_detail_zostaje():
    odp = client.post("/bookings", json={"room_id": 1, "guest": "Ola"})
    assert odp.status_code == 422
    assert "detail" in odp.json()                       #zgodność wsteczna
    assert any("Brakuje pola" in k for k in komunikaty(odp))
