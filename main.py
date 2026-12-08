"""Booking API - mała aplikacja zbudowana na FastAPI, na której badamy integrację
elementów systemu (Temat 3).

Współpracujące elementy:
  * warstwa HTTP / routing FastAPI (endpointy),
  * walidacja danych wejściowych (Pydantic -> odpowiedź 422),
  * wstrzykiwanie zależności FastAPI (Depends),
  * moduł rezerwacji (BookingRepository - magazyn danych w pamięci),
  * moduł dostępności (AvailabilityService - korzysta z tego samego repozytorium),
  * powiadomienia (Notifier - "zewnętrzna" usługa e-mail; w testach zastępowana atrapą).

Uruchomienie:  uvicorn app_example.main:app --reload   ->  http://127.0.0.1:8000/docs
"""
from datetime import date
from itertools import count

from fastapi import Depends, FastAPI, HTTPException, Response, status
from pydantic import BaseModel, Field

ROOMS = {1: "Sala A", 2: "Sala B", 3: "Sala C"}


class BookingIn(BaseModel):
    room_id: int = Field(gt=0)
    guest: str = Field(min_length=1, max_length=50)
    day: date


class Booking(BookingIn):
    id: int


class BookingRepository:
    """Moduł rezerwacji - przechowuje rezerwacje w pamięci."""

    def __init__(self) -> None:
        self._items: dict[int, Booking] = {}
        self._ids = count(1)

    def add(self, data: BookingIn) -> Booking:
        booking = Booking(id=next(self._ids), **data.model_dump())
        self._items[booking.id] = booking
        return booking

    def get(self, booking_id: int) -> Booking | None:
        return self._items.get(booking_id)

    def delete(self, booking_id: int) -> bool:
        return self._items.pop(booking_id, None) is not None

    def find(self, room_id: int, day: date) -> list[Booking]:
        return [b for b in self._items.values() if b.room_id == room_id and b.day == day]

    def size(self) -> int:
        return len(self._items)


class AvailabilityService:
    """Moduł dostępności - odpowiada, czy pokój jest wolny w danym dniu."""

    def __init__(self, repository: BookingRepository) -> None:
        self.repository = repository

    def is_available(self, room_id: int, day: date) -> bool:
        return not self.repository.find(room_id, day)


class Notifier:
    """Prawdziwa usługa powiadomień (tu: wypisuje "e-mail" w konsoli serwera)."""

    def booking_created(self, booking: Booking) -> None:
        print(f"[EMAIL] Potwierdzenie rezerwacji #{booking.id} dla {booking.guest}: "
              f"pokój {booking.room_id}, dzień {booking.day}")


_repository = BookingRepository()
_notifier = Notifier()


def get_repository() -> BookingRepository:
    return _repository


def get_notifier() -> Notifier:
    return _notifier


def get_availability(repository: BookingRepository = Depends(get_repository)) -> AvailabilityService:
    return AvailabilityService(repository)


app = FastAPI(title="Booking API - przykład do testów integracyjnych")


def _ensure_room_exists(room_id: int) -> None:
    if room_id not in ROOMS:
        raise HTTPException(status_code=404, detail=f"Pokój {room_id} nie istnieje")


@app.post("/bookings", response_model=Booking, status_code=status.HTTP_201_CREATED)
def create_booking(
    data: BookingIn,
    repository: BookingRepository = Depends(get_repository),
    availability: AvailabilityService = Depends(get_availability),
    notifier: Notifier = Depends(get_notifier),
) -> Booking:
    _ensure_room_exists(data.room_id)
    if not availability.is_available(data.room_id, data.day):
        raise HTTPException(status_code=409, detail="Pokój jest już zarezerwowany w tym dniu")
    booking = repository.add(data)
    notifier.booking_created(booking)
    return booking


@app.get("/bookings/{booking_id}", response_model=Booking)
def read_booking(booking_id: int, repository: BookingRepository = Depends(get_repository)) -> Booking:
    booking = repository.get(booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Rezerwacja nie istnieje")
    return booking


@app.delete("/bookings/{booking_id}", status_code=status.HTTP_204_NO_CONTENT)
def cancel_booking(booking_id: int, repository: BookingRepository = Depends(get_repository)) -> Response:
    if not repository.delete(booking_id):
        raise HTTPException(status_code=404, detail="Rezerwacja nie istnieje")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/rooms/{room_id}/availability")
def room_availability(
    room_id: int,
    day: date,
    availability: AvailabilityService = Depends(get_availability),
) -> dict:
    _ensure_room_exists(room_id)
    return {"room_id": room_id, "day": day, "available": availability.is_available(room_id, day)}


#POPRAWA JAKOŚCI: czytelne komunikaty błędów walidacji (422)
from fastapi.exceptions import RequestValidationError
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

NAZWY_POL = {"room_id": "numer sali", "guest": "imię gościa", "day": "data rezerwacji"}
PODPOWIEDZI = {
    "room_id": "Podaj liczbę całkowitą większą od 0, np. 1.",
    "guest": "Podaj od 1 do 50 znaków, np. \"Piotr Kowalski\".",
    "day": "Podaj datę w formacie RRRR-MM-DD, np. 2026-12-24.",
}


@app.exception_handler(RequestValidationError)
async def czytelne_bledy_walidacji(request, exc):
    komunikaty = []
    for blad in exc.errors():
        pole = blad["loc"][-1] if blad["loc"] else ""
        if pole in NAZWY_POL:
            poczatek = "Brakuje pola" if blad["type"] == "missing" else "Niepoprawne pole"
            komunikaty.append(f"{poczatek} „{NAZWY_POL[pole]}” ({pole}). {PODPOWIEDZI[pole]}")
        else:
            komunikaty.append(f"Niepoprawne dane: {blad['msg']}")
    return JSONResponse(
        status_code=422,
        content={"komunikaty": komunikaty, "detail": jsonable_encoder(exc.errors())},
    )
