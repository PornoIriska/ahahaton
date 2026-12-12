"""Ведущий задаёт условия испытания и оценивает факты, полученные от симулятора."""

from ..common.event_process import EventProcess
from ..common.protocol import (
    ACTION_OBSERVED, SCENARIO_MANUAL_WATER, SCENARIO_RUNNER, SCENARIO_START, SCENARIO_STATUS, SCENARIO_STEP,
    SIMULATOR, STATE_SNAPSHOT, TRIAL_RESULT, UI, WORKSPACE_START, WORLD_DONE, WORLD_LOAD, WORLD_STEP,
    request_fields,
)
from .fixtures import load_shift

class ScenarioRunner(EventProcess):
    def __init__(self, queues_dir, log_level):
        super().__init__("[ИСПЫТАНИЯ]", queues_dir, SCENARIO_RUNNER, SCENARIO_RUNNER, log_level)

    def run(self):
        """Загрузить сценарии и подготовить состояние ведущего в дочернем процессе."""
        self.profile, self.trials = load_shift()
        self.session_id = None
        self.scenario = None
        self.tick = 0
        self.pending = None
        self.pending_operation = None
        self.sessions = set()
        self.replies = {}
        self.observed_snapshot = None
        self.observed_dose = None
        self.facts = []
        self.mismatches = []
        super().run()

    def handle(self, event):
        """Передать сообщения симулятора в наблюдение, а команды пульта в управление сценой."""
        data = event.parameters
        fields = request_fields(data)
        operation = event.operation
        if operation in (STATE_SNAPSHOT, ACTION_OBSERVED, WORLD_DONE):
            self._receive_world(operation, fields, data)
            return
        self._handle_command(operation, fields, data)

    def _receive_world(self, operation, fields, data):
        """Сохранить снимок и дозу текущего запроса до подтверждения окончания такта."""
        if self.pending != fields:
            return
        # Симулятор присылает факты и снимок перед сигналом WORLD_DONE.
        if operation == STATE_SNAPSHOT:
            self.observed_snapshot = data
        elif operation == ACTION_OBSERVED:
            if data["action"] == "water_dose":
                self.observed_dose = data
        else:
            self._finish_request(fields, data)

    def _finish_request(self, fields, data):
        """Сверить подтверждённый такт с ожиданиями, сохранить ответ и выдать итоговый вердикт."""
        self.pending = None
        if data["accepted"]:
            self.tick = fields["tick"]
            if self.scenario is not None:
                trial = self.trials[self.scenario]
                if self.tick == 0:
                    expected = {**trial["initial"], "dose_count": 0}
                else:
                    expected = trial["steps"][self.tick - 1]["expect"]
                self._compare_with_expected(expected, fields, data["revision"])

        status = self._status(fields, data["reason"], data["revision"])
        self.replies[fields["request_id"]] = (fields["tick"], self.pending_operation, status)
        if data["accepted"] and status["finished"]:
            self.emit(UI, TRIAL_RESULT, {
                **fields, "scenario": self.scenario, "passed": not self.mismatches,
                "facts": self.facts.copy(), "mismatches": self.mismatches.copy(),
            })
        self.emit(UI, SCENARIO_STATUS, status)

    def _handle_command(self, operation, fields, data):
        """Обработать повтор по идентификатору и принять новую команду при свободной сцене."""
        if self.pending == fields:
            return
        if fields["session_id"] == self.session_id and fields["request_id"] in self.replies:
            previous_tick, previous_operation, status = self.replies[fields["request_id"]]
            if (previous_tick, previous_operation) == (fields["tick"], operation):
                self.emit(UI, SCENARIO_STATUS, status)
            else:
                self.emit(UI, SCENARIO_STATUS, self._status(fields, "request_id_reused"))
            return

        if self.pending is not None:
            self.emit(UI, SCENARIO_STATUS, self._status(fields, "scenario_busy"))
        elif operation in (SCENARIO_START, WORKSPACE_START):
            self._start(fields, operation, data.get("scenario"))
        elif operation in (SCENARIO_STEP, SCENARIO_MANUAL_WATER):
            self._step(fields, operation)

    def _status(self, fields, reason, revision=None):
        """Собрать статус текущего запроса и признаки конца сцены и ручного такта."""
        steps = [] if self.scenario is None else self.trials[self.scenario]["steps"]
        manual_required = self.tick < len(steps) and steps[self.tick]["do"] == "manual_water"
        return {
            **fields, "scenario": self.scenario, "accepted": reason is None, "reason": reason,
            "revision": revision,
            "finished": self.scenario is not None and self.tick == len(steps),
            "manual_required": manual_required,
        }

    def _start(self, fields, operation, scenario):
        """Проверить новый сеанс, сбросить наблюдения и загрузить исходное состояние в симулятор."""
        workspace = operation == WORKSPACE_START
        if not workspace and (not isinstance(scenario, str) or scenario not in self.trials):
            self.emit(UI, SCENARIO_STATUS, self._status(fields, "unknown_scenario"))
        elif fields["tick"] != 0 or fields["session_id"] in self.sessions:
            self.emit(UI, SCENARIO_STATUS, self._status(fields, "expected_new_session"))
        else:
            self.session_id = fields["session_id"]
            self.sessions.add(self.session_id)
            self.scenario = None if workspace else scenario
            self.tick = 0
            self.replies.clear()
            self.facts.clear()
            self.mismatches.clear()
            trial = self.trials["water" if workspace else scenario]
            self.pending = fields
            self.pending_operation = operation
            self.observed_snapshot = self.observed_dose = None
            self.emit(SIMULATOR, WORLD_LOAD, {
                **fields, "scenario": self.scenario, "profile": self.profile, "initial": trial["initial"],
                "auto_water": trial["auto_water"], "initial_measurement": trial.get("initial_measurement"),
            })

    def _step(self, fields, operation):
        """Допустить только следующий такт активной сцены с действием, заданным сценарием."""
        if fields["session_id"] != self.session_id or self.scenario is None:
            reason = "inactive_session"
        elif fields["tick"] != self.tick + 1:
            reason = "expected_next_tick"
        elif self.tick >= len(self.trials[self.scenario]["steps"]):
            reason = "scenario_finished"
        else:
            step = self.trials[self.scenario]["steps"][self.tick]
            if (step["do"] == "manual_water") == (operation == SCENARIO_MANUAL_WATER):
                self._send_step(fields, operation, step)
                return
            reason = "manual_request_required" if step["do"] == "manual_water" else "manual_request_unavailable"
        self.emit(UI, SCENARIO_STATUS, self._status(fields, reason))

    def _send_step(self, fields, command, step):
        """Передать симулятору условия такта и сбросить наблюдения предыдущего запроса."""
        operation = step["do"]
        if operation not in ("advance", "manual_water"):
            self.emit(UI, SCENARIO_STATUS, self._status(fields, "unknown_fixture_step"))
            return
        self.pending = fields
        self.pending_operation = command
        self.observed_snapshot = self.observed_dose = None
        self.emit(SIMULATOR, WORLD_STEP, {**fields, "conditions": {
            "sensor_updates": step.get("sensor_updates", {}),
            "manual_litres": step["litres"] if operation == "manual_water" else None,
            "temp_delta_c": step.get("temp_delta_c", 0),
        }})

    def _compare_with_expected(self, expected, fields, revision):
        """Сверить ревизию, подтверждённый расход и поля снимка, сохранив факты и расхождения."""
        context = {key: fields[key] for key in ("tick", "request_id")}
        snapshot = self.observed_snapshot
        if snapshot is None or snapshot["revision"] != revision:
            self.mismatches.append({**context, "field": "snapshot_revision", "expected": revision,
                                    "actual": None if snapshot is None else snapshot["revision"]})
            return
        issued = 0 if self.observed_dose is None else self.observed_dose["actual_litres"]
        actual = {
            **snapshot, "age_ticks": snapshot["measurements"].get("soil", {}).get("age_ticks"),
            "reason": None if self.observed_dose is None else self.observed_dose["reason"],
            "issued_l": issued,
        }
        if self.facts:
            previous_count = self.facts[-1]["dose_count"]
            count = actual["dose_count"]
            if count != previous_count + int(issued > 0):
                self.mismatches.append({**context, "field": "confirmed_dose_count",
                                        "expected": count - previous_count, "actual": int(issued > 0)})
        self.facts.append({**context, **{key: actual.get(key) for key in expected},
                           "dose_count": actual["dose_count"], "issued_l": issued})
        for key, value in expected.items():
            if actual.get(key) != value:
                self.mismatches.append({**context, "field": key, "expected": value, "actual": actual.get(key)})
