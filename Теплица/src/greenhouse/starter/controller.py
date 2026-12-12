"""Ранний контроллер объединяет профили, планирование и оформление паспорта."""

from copy import deepcopy
from dataclasses import dataclass

from ..common.care import care_plan, valid_number
from ..common.event_process import EventProcess
from ..common.profiles import ProfileBook
from ..common.protocol import (
    ARCHIVE, ARCHIVE_PUT, ARCHIVE_STORED, CARE_BEGIN, CARE_PLAN, CARE_RESULT, CARE_SAMPLE,
    CONTROLLER, CYCLE_START, IRRIGATION_REQUEST, PRODUCT_REPLY, PROFILE_ADD, PROFILE_LIST,
    PROFILE_REMOVE, SIMULATOR, UI, request_fields, request_key,
)
from ..common.world import read_measurements
from ..scenarios.fixtures import load_shift


def last_soil_reading(sample, tick, _profile):
    """Проверка ранней версии сохраняет учебную ошибку в сценарии sensor."""
    if sample is None or type(sample.measured_tick) is not int or sample.measured_tick > tick:
        return "stale"
    if not valid_number(sample.value) or not 0 <= sample.value <= 100:
        return "stale"
    # Последнее значение используется независимо от того, сколько минут прошло.
    return None


@dataclass
class PendingCareRequest:
    key: tuple[str, str]
    command: str
    profile: dict
    archive_summary: dict | None = None


class StarterController(EventProcess):
    def __init__(self, queues_dir, log_level):
        super().__init__("[УХОД]", queues_dir, CONTROLLER, CONTROLLER, log_level)

    def run(self):
        # Этот метод выполняется в дочернем процессе. Здесь живут профили и ответы.
        base, _ = load_shift()
        self.profiles = ProfileBook(base)
        self.replies = {}
        self.pending = None
        super().run()

    def handle(self, event):
        """Разделить пробы, подтверждения симулятора и архива и команды пульта."""
        data = event.parameters
        fields = request_fields(data)
        operation = event.operation
        if operation == CARE_SAMPLE:
            # Пробы приходят и при цикле ухода, и при такте испытания.
            self._plan(fields, data)
        elif operation in (CARE_RESULT, ARCHIVE_STORED):
            self._handle_confirmation(operation, fields, data)
        else:
            self._handle_command(operation, fields, data)

    def _handle_confirmation(self, operation, fields, data):
        """Принять подтверждение ожидаемого запроса на соответствующем этапе ухода."""
        pending = self.pending
        if pending is None or pending.key != request_key(fields):
            return
        if operation == CARE_RESULT and pending.archive_summary is None:
            self._care_result(fields, data)
        elif operation == ARCHIVE_STORED and pending.archive_summary is not None:
            self._complete(fields, passport=data["passport"], **pending.archive_summary)

    def _handle_command(self, operation, fields, data):
        """Вернуть сохранённый ответ на повтор или передать новую команду профилям и уходу."""
        key = request_key(fields)
        if key in self.replies:
            self.emit(UI, PRODUCT_REPLY, self.replies[key])
        elif self.pending is not None and self.pending.key == key:
            # Запрос уже выполняется. Ответ придёт после подтверждения.
            return
        elif operation == PROFILE_LIST:
            self._reply(fields, operation, profiles=self.profiles.list(), default_profile=self.profiles.base)
        elif operation in (PROFILE_ADD, PROFILE_REMOVE):
            self._modify_profile(fields, operation, data)
        elif operation in (CYCLE_START, IRRIGATION_REQUEST):
            self._start_care(fields, key, operation, data)

    def _reply(self, fields, operation, reason=None, **details):
        reply = {**fields, "command": operation, "accepted": reason is None, "reason": reason, **details}
        self.replies[request_key(fields)] = reply
        self.emit(UI, PRODUCT_REPLY, reply)

    def _modify_profile(self, fields, operation, data):
        name, reason = self.profiles.modify(operation, data)
        self._reply(fields, operation, reason, name=name, profiles=self.profiles.list())

    def _start_care(self, fields, key, operation, data):
        """Выбрать копию профиля для цикла или проверить ручную порцию и запросить работу симулятора."""
        if self.pending is not None:
            self._reply(fields, operation, "controller_busy")
            return
        if operation == CYCLE_START:
            name = data.get("name")
            profile = self.profiles.select(name)
            if profile is None:
                self._reply(fields, operation, "unknown_profile")
                return
            request = {**fields, "cycle_id": fields["request_id"]}
        else:
            litres = data.get("litres")
            if not valid_number(litres):
                self._reply(fields, operation, "invalid_dose")
                return
            profile = deepcopy(self.profiles.base)
            request = {**fields, "litres": litres}

        self.pending = PendingCareRequest(key, operation, profile)
        self.emit(SIMULATOR, CARE_BEGIN, {**request, "profile": profile})

    def _plan(self, fields, data):
        """Построить план по полученным пробам с проверкой влажности раннего прототипа."""
        samples = read_measurements(data["measurements"])
        plan = care_plan(
            data["profile"], samples, fields["tick"],
            fan_on=data["fan_on"],
            last_dose_tick=data["last_dose_tick"],
            manual_litres=data["manual_litres"],
            auto_water=data["auto_water"],
            check_soil=last_soil_reading,
        )
        if "cycle_id" in data:
            fields["cycle_id"] = data["cycle_id"]
        self.emit(SIMULATOR, CARE_PLAN, {**fields, "plan": plan})

    def _care_result(self, fields, data):
        """Собрать факты симулятора, ответить на ручной запрос или отправить паспорт полного цикла в архив."""
        if data["reason"] is not None:
            self._complete(fields, data["reason"])
            return

        steps = data["steps"]
        pending = self.pending
        profile = pending.profile
        summary = {
            "profile_name": profile["name"], "steps": steps, "water_l": data["water_l"],
            "consumed_l": sum((row["action"] or {}).get("actual_litres", 0) for row in steps),
        }
        if "cycle_id" in data:
            summary["cycle_id"] = data["cycle_id"]
        if pending.command == IRRIGATION_REQUEST:
            irrigation = next((row for row in steps if row["step"] == "irrigation"), None)
            reason = "missing_irrigation_result" if irrigation is None else irrigation["reason"]
            self._complete(fields, reason, **summary)
            return

        reason = next((row["reason"] for row in steps if row["status"] == "refused"), None)
        steps_in_order = [row["step"] for row in steps] == profile["ordered_steps"]
        steps_confirmed = all(
            row["step_index"] == index
            and (row["status"] == "skipped" or (row["status"] == "confirmed" and row["action"]["accepted"]))
            for index, row in enumerate(steps)
        )
        if not steps_in_order or not steps_confirmed:
            self._complete(fields, reason or "incomplete_cycle", **summary)
            return

        passport = {"session_id": fields["session_id"], "finished_tick": fields["tick"], **summary}
        # Пульт получит итог цикла после отдельного подтверждения записи в архиве.
        pending.archive_summary = summary
        self.emit(ARCHIVE, ARCHIVE_PUT, {**fields, "cycle_id": data["cycle_id"], "passport": passport})

    def _complete(self, fields, reason=None, **summary):
        """Освободить место ожидающего запроса и вернуть пульту итоговую запись."""
        command = self.pending.command
        self.pending = None
        self._reply(fields, command, reason, **summary)
