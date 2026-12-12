from collections import deque

from ..common.protocol import ACTION_OBSERVED, SIMULATOR, STATE_SNAPSHOT, UI

DOSE_SECONDS = 1.0
REFUSAL_SECONDS = 0.8
WATER_SECONDS = 0.32
FAN_RADIANS_PER_SECOND = 6.3


class CameraView:
    """Хранит последний снимок и время начала подтверждённых эффектов камеры."""

    def __init__(self, session_id):
        """Подготовить пустой снимок и независимые часы анимации для нового сеанса."""
        self.session_id = session_id
        self.snapshot = None
        self.seen_effects = set()
        self.dose_starts = deque()
        self.refusal = None
        self.water_from = 0
        self.water_since = 0
        self.fan_phase = 0
        self.fan_since = 0

    def receive(self, event, now):
        """Принять от симулятора снимок или факт полива только для активного сеанса."""
        data = event.parameters
        if (event.source != SIMULATOR or event.destination != UI or data["session_id"] != self.session_id):
            return False
        if event.operation == STATE_SNAPSHOT:
            return self._snapshot(data, now)
        if event.operation == ACTION_OBSERVED and data["action"] == "water_dose":
            return self._water_effect(data, now)
        return False

    def _snapshot(self, data, now):
        """Принять следующую ревизию и сохранить непрерывность перехода уровня воды и фазы вентилятора."""
        previous = self.snapshot
        if previous is not None and data["revision"] <= previous["revision"]:
            return False
        if previous is None:
            self.water_from = data["water_l"]
        elif previous["water_l"] != data["water_l"]:
            # Новый переход начинается с уровня, который зритель видит в этот момент.
            self.water_from = self.water_level(now)
            self.water_since = now

        if previous is None or previous["fan_on"] != data["fan_on"]:
            self.fan_phase = self.fan_angle(now)
            self.fan_since = now
        self.snapshot = data
        return True

    def _water_effect(self, data, now):
        """Учесть эффект один раз и запланировать струю после выдачи или показать причину отказа."""
        effect = data["effect_id"]
        if effect in self.seen_effects:
            return False
        self.seen_effects.add(effect)
        # Начало полива привязано к подтверждённой порции из action_observed.
        if data["accepted"] and data["actual_litres"] > 0:
            while self.dose_starts and self.dose_starts[0] + DOSE_SECONDS <= now:
                self.dose_starts.popleft()
            start = max(now, self.dose_starts[-1] + DOSE_SECONDS) if self.dose_starts else now
            self.dose_starts.append(start)
        elif data["reason"] in ("reserve", "sample_already_used"):
            self.refusal = (data["reason"], now)
        return True

    def water_level(self, now):
        """Вычислить отображаемый уровень между предыдущим и подтверждённым значением."""
        fraction = min(1, max(0, (now - self.water_since) / WATER_SECONDS))
        return self.water_from + (self.snapshot["water_l"] - self.water_from) * fraction

    def fan_angle(self, now):
        if self.snapshot is not None and self.snapshot["fan_on"]:
            return self.fan_phase + (now - self.fan_since) * FAN_RADIANS_PER_SECOND
        return self.fan_phase

    def dose_phase(self, now):
        return next((now - start for start in self.dose_starts if start <= now < start + DOSE_SECONDS), None)

    def reserve_visible(self, now):
        return self.visible_refusal(now) == "reserve"

    def visible_refusal(self, now):
        if self.refusal is not None:
            reason, start = self.refusal
            if 0 <= now - start < REFUSAL_SECONDS:
                return reason
        return None

    def soil_stale(self):
        sample = self.snapshot["measurements"].get("soil")
        return sample is None or not 0 <= sample["age_ticks"] <= self.snapshot["max_sample_age_ticks"]
