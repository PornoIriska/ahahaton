from queue import Empty

from src.system.custom_process import BaseCustomProcess
from src.system.event_types import Event

from .protocol import MONITOR


class EventProcess(BaseCustomProcess):
    """Общий цикл прикладного процесса. Наследники обрабатывают события в handle."""

    def run(self):
        while not self._quit:
            self._check_control_q()
            if not self._quit:
                self._check_events_q()

    def _check_events_q(self):
        """Прочитать событие с коротким таймаутом и проверить общие поля перед передачей обработчику."""
        try:
            event = self._events_q.get(timeout=0.05)
        except Empty:
            return

        if not isinstance(event, Event) or not isinstance(event.parameters, dict):
            return
        data = event.parameters
        # Здесь проверяем общие поля. Содержание операции проверяет её получатель.
        if not isinstance(data.get("session_id"), str) or not isinstance(data.get("request_id"), str):
            return
        if type(data.get("tick")) is not int:
            return
        self.handle(event)

    def emit(self, destination, operation, parameters):
        """Передать событие монитору для проверки и доставки."""
        event = Event(self._event_source_name, destination, operation, parameters)
        self._queues_dir.get_queue(MONITOR).put(event)
