from queue import Empty
from uuid import uuid4

from src.system.event_types import Event

from ..common.protocol import (
    ARCHIVE, ARCHIVE_LIST, CONTROLLER, CONTROLLER_REQUESTS, SCENARIO_MANUAL_WATER, SCENARIO_RUNNER,
    SCENARIO_START, SCENARIO_STEP, SIMULATOR, UI, WORKSPACE_START,
)

DESTINATIONS = {
    **dict.fromkeys((SCENARIO_START, SCENARIO_STEP, SCENARIO_MANUAL_WATER, WORKSPACE_START), SCENARIO_RUNNER),
    ARCHIVE_LIST: ARCHIVE,
}


class UiClient:
    """Отправляет запросы пульта через монитор и читает ответы из своей очереди."""

    def __init__(self, inbox, monitor_queue, *, product_destination=CONTROLLER):
        self._inbox = inbox
        self._monitor_queue = monitor_queue
        self._product_destination = product_destination
        self.product_reply_sources = frozenset((product_destination, CONTROLLER))
        self.session_id = uuid4().hex

    def new_session(self):
        self.session_id = uuid4().hex

    def send(self, operation, *, tick=0, request_id=None, **parameters):
        """Выбрать получателя, добавить идентификаторы сеанса и запроса и отправить Event через монитор."""
        if operation in CONTROLLER_REQUESTS:
            destination = self._product_destination
        else:
            destination = DESTINATIONS.get(operation, SIMULATOR)
        request_id = request_id or uuid4().hex
        self._monitor_queue.put(Event(UI, destination, operation, {
            **parameters,
            "session_id": self.session_id,
            "request_id": request_id,
            "tick": tick,
        }))
        return request_id

    def receive(self, timeout=0):
        """Прочитать следующее событие пульта с заданным таймаутом."""
        try:
            if timeout == 0:
                return self._inbox.get_nowait()
            return self._inbox.get(timeout=timeout)
        except Empty:
            return None
