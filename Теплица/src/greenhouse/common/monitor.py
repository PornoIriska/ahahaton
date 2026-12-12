from src.system.event_types import Event
from src.system.security_monitor import BaseSecurityMonitor
from src.system.security_policy_type import SecurityPolicy

from .protocol import DIAGNOSTIC, MONITOR, UI


class GreenhouseMonitor(BaseSecurityMonitor):
    def __init__(self, queues_dir, log_level, policies):
        super().__init__(queues_dir, log_level)
        self._policies = tuple(policies)

    def _check_event(self, event):
        """Проверить маршрут по политике и поставить запрошенную или отказную диагностику в очередь монитора."""
        route = SecurityPolicy(event.source, event.destination, event.operation)
        allowed = route in self._policies
        parameters = event.parameters if isinstance(event.parameters, dict) else {}
        audit = event.source == UI and parameters.get("audit_route") is True

        if event.source != MONITOR and (audit or not allowed):
            self._events_q.put(Event(MONITOR, UI, DIAGNOSTIC, {
                "session_id": parameters.get("session_id"),
                "tick": parameters.get("tick"),
                "request_id": parameters.get("request_id"),
                "reason": "route_allowed" if allowed else "route_denied",
                "route": {
                    "source": route.source,
                    "destination": route.destination,
                    "operation": route.operation,
                },
            }))
        return allowed
