from dataclasses import dataclass

from .care import care_plan, soil_readiness, valid_number

SENSOR_FIELDS = {"soil": ("soil_pct", "%"), "temperature": ("temp_c", "°C")}


@dataclass(frozen=True)
class Measurement:
    """Значение датчика и такт, в котором оно было измерено."""

    value: int | float
    measured_tick: int


def read_measurements(data):
    """Восстановить объекты проб из поля measurements в событии."""
    return {
        channel: Measurement(sample["value"], sample["measured_tick"])
        for channel, sample in data.items()
    }


class World:
    """Физическое состояние одной секции и последние показания её датчиков."""

    def __init__(self, profile, initial, *, auto_water, initial_measurement=None):
        """Создать начальное состояние и первые пробы, включая заданную сценарием старую пробу почвы."""
        self.profile = profile.copy()
        self.state = {**initial, "pump_on": False, "dose_count": 0}
        self.auto_water = auto_water
        self.tick = self.revision = 0
        self.last_dose_tick = None
        self.enabled = dict.fromkeys(SENSOR_FIELDS, True)
        self.measurements = {}
        self._dose_results = {}
        self._effect_number = 0
        self._sample()
        if initial_measurement is not None:
            self.measurements["soil"] = Measurement(
                initial_measurement["soil_pct"], initial_measurement["measured_tick"],
            )

    def snapshot(self):
        """Сформировать снимок физических величин и последних проб с их возрастом."""
        return {
            **self.state,
            "tick": self.tick,
            "revision": self.revision,
            "capacity_l": self.profile["capacity_l"],
            "reserve_l": self.profile["reserve_l"],
            "dose_l": self.profile["dose_l"],
            "fan_on_c": self.profile["fan_on_c"],
            "max_sample_age_ticks": self.profile["max_sample_age_ticks"],
            "measurements": {
                channel: {
                    "value": sample.value,
                    "unit": SENSOR_FIELDS[channel][1],
                    "measured_tick": sample.measured_tick,
                    "age_ticks": self.tick - sample.measured_tick,
                    "enabled": self.enabled[channel],
                }
                for channel, sample in self.measurements.items()
            },
        }

    def _sample(self):
        """Обновить пробы работающих датчиков и сохранить время замороженных."""
        # Отключённый датчик оставляет старое значение вместе с исходной меткой.
        for channel, (field, _) in SENSOR_FIELDS.items():
            if self.enabled[channel]:
                self.measurements[channel] = Measurement(self.state[field], self.tick)

    def begin_step(self, tick, sensor_updates, temp_delta_c=0):
        """Применить условия очередной минуты и снять пробы перед уходом."""
        if type(tick) is not int or tick != self.tick + 1:
            raise ValueError("expected_next_tick")
        if not valid_number(temp_delta_c) or any(
            channel not in SENSOR_FIELDS or type(enabled) is not bool
            for channel, enabled in sensor_updates.items()
        ):
            raise ValueError("invalid_conditions")

        cooling = self.profile["cooling_per_tick_c"] if self.state["fan_on"] else 0
        self.state["temp_c"] += temp_delta_c - cooling
        self.tick = tick
        self.enabled.update(sensor_updates)
        self._sample()

    def water_dose(self, request_id, litres, reason):
        """Проверить остаток, выдать целую порцию и запомнить результат."""
        if request_id in self._dose_results:
            return self._dose_results[request_id]

        before = self.state.copy()
        if reason is None:
            if not valid_number(litres) or litres != self.profile["dose_l"]:
                reason = "invalid_dose"
            elif self.state["water_l"] - litres < self.profile["reserve_l"]:
                reason = "reserve"

        issued = 0
        if reason is None:
            issued = litres
            self.state["water_l"] -= issued
            self.state["soil_pct"] = min(100, self.state["soil_pct"] + self.profile["dose_gain_pp"])
            self.state["dose_count"] += 1
            self.last_dose_tick = self.tick

        result = self._result("water_dose", before, reason, actual_litres=issued)
        self._dose_results[request_id] = result
        return result

    def _result(self, action, before, reason=None, **details):
        """Присвоить эффекту номер и зафиксировать состояние до и после действия."""
        self._effect_number += 1
        return {
            "action": action, "effect_id": self._effect_number, "accepted": reason is None,
            "reason": reason, "before": before, "after": self.state.copy(), **details,
        }

    def finish_step(self, request_id, plan):
        """Исполнить шаги плана, записать их результаты и увеличить ревизию."""
        results = []
        for index, instruction in enumerate(plan):
            action = None
            reason = instruction.get("refusal")
            if "litres" in instruction:
                action = self.water_dose(request_id, instruction["litres"], reason)
            elif "fan_on" in instruction:
                target = instruction["fan_on"]
                if target != self.state["fan_on"]:
                    before = self.state.copy()
                    self.state["fan_on"] = target
                    action = self._result("fan_set", before)

            if action is not None:
                reason = action["reason"]
                status = "confirmed" if action["accepted"] else "refused"
            elif reason is not None:
                status = "refused"
            else:
                status = "skipped"
                reason = instruction.get("skip", "fan_unchanged")
            results.append({
                "step": instruction["step"],
                "step_index": index,
                "status": status,
                "reason": reason,
                "action": action,
            })
        self.revision += 1
        return results

    def advance(self, tick, request_id, *, sensor_updates, manual_litres=None, temp_delta_c=0,
                check_soil=soil_readiness):
        """Пройти обе фазы такта за один вызов в тестах модели."""
        self.begin_step(tick, sensor_updates, temp_delta_c)
        plan = care_plan(
            self.profile, self.measurements, tick,
            fan_on=self.state["fan_on"],
            last_dose_tick=self.last_dose_tick,
            manual_litres=manual_litres,
            auto_water=self.auto_water,
            check_soil=check_soil,
        )
        results = self.finish_step(request_id, plan)
        return [result["action"] for result in results if result["action"] is not None]
