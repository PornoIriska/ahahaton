"""Обмен событиями вокруг физической модели World."""

from dataclasses import dataclass

from ..scenarios.fixtures import load_shift
from .event_process import EventProcess
from .protocol import (
    ACTION_OBSERVED, CARE_BEGIN, CARE_PLAN, CARE_RESULT, CARE_SAMPLE, CONTROLLER,
    SCENARIO_RUNNER, SIMULATOR, SNAPSHOT_REQUEST, STATE_SNAPSHOT, UI, WORLD_DONE, WORLD_LOAD, WORLD_STEP,
    request_fields,
)
from .world import World


@dataclass(frozen=True)
class PendingCare:
    """Контекст такта, для которого симулятор ждёт план."""

    fields: dict
    profile: dict
    fixture: bool
    manual_litres: int | float | None
    auto_water: bool


class Simulator(EventProcess):
    sample_recipient = CONTROLLER

    def __init__(self, queues_dir, log_level):
        super().__init__("[ТЕПЛИЦА]", queues_dir, SIMULATOR, SIMULATOR, log_level)

    def run(self):
        """Создать локальную модель в дочернем процессе и запустить обработку запросов."""
        profile, trials = load_shift()
        initial = trials["water"]
        self.world = World(profile, initial["initial"], auto_water=initial["auto_water"])
        # Между фазами такта UI получает последний опубликованный снимок.
        self.committed = self.world.snapshot()
        self.scenario = "water"
        self.session_id = None
        self.fixture_active = False
        self.pending = None
        super().run()

    def _snapshot(self, fields, destination):
        self.emit(destination, STATE_SNAPSHOT, {**fields, **self.committed, "scenario": self.scenario})

    def _publish(self, fields, actions, *, fixture, profile=None):
        """Разослать факты и снимок, затем подтвердить окончание такта."""
        self.committed = self.world.snapshot()
        if profile is not None:
            self.committed.update({key: profile[key] for key in ("fan_on_c", "max_sample_age_ticks")})
        for action in actions:
            notice = {**fields, **action, "scenario": self.scenario}
            self.emit(UI, ACTION_OBSERVED, notice)
            if fixture:
                self.emit(SCENARIO_RUNNER, ACTION_OBSERVED, notice)
        self._snapshot(fields, UI)
        if fixture:
            self._snapshot(fields, SCENARIO_RUNNER)
            self._world_done(fields)

    def _world_done(self, fields, reason=None):
        self.emit(SCENARIO_RUNNER, WORLD_DONE, {
            **fields, "accepted": reason is None, "reason": reason,
            "revision": self.committed["revision"] if reason is None else None,
        })

    def handle(self, event):
        """Направить события в обработчики снимка, загрузки мира или одной из фаз такта."""
        data = event.parameters
        fields = request_fields(data)
        if event.operation == SNAPSHOT_REQUEST:
            if self.session_id is None or fields["session_id"] == self.session_id:
                self._snapshot(fields, UI)
        elif event.operation == CARE_BEGIN:
            self._begin_product(fields, data)
        elif event.operation == CARE_PLAN:
            self._finish_care(fields, data["plan"])
        elif self.pending is not None:
            self._world_done(fields, "equipment_busy")
        elif event.operation == WORLD_LOAD:
            self._load_world(fields, data)
        elif event.operation == WORLD_STEP:
            self._step_scenario(fields, data)

    def _load_world(self, fields, data):
        """Создать модель для нового сеанса и опубликовать начальный снимок."""
        self.world = World(
            data["profile"], data["initial"],
            auto_water=data["auto_water"],
            initial_measurement=data.get("initial_measurement"),
        )
        self.session_id = fields["session_id"]
        self.scenario = data["scenario"]
        self.fixture_active = self.scenario is not None
        self._publish(fields, [], fixture=True)

    def _step_scenario(self, fields, data):
        """Проверить сеанс, начать такт по сценарию и сообщить ведущему об ошибке входа."""
        if fields["session_id"] != self.session_id:
            self._world_done(fields, "inactive_session")
            return
        try:
            self._begin_care(fields, data["conditions"], self.world.profile, self.world.auto_water, fixture=True)
        except ValueError as error:
            self._world_done(fields, str(error))

    def _begin_product(self, fields, data):
        """Допустить запрос ухода вне испытания и назначить ему следующий такт модели."""
        reason = None
        if self.pending is not None:
            reason = "equipment_busy"
        elif self.fixture_active or self.session_id not in (None, fields["session_id"]):
            reason = "inactive_workspace"
        if reason is not None:
            self.emit(CONTROLLER, CARE_RESULT, {**fields, "reason": reason})
            return
        self.session_id = fields["session_id"]
        fields["tick"] = self.world.tick + 1
        if "cycle_id" in data:
            fields["cycle_id"] = data["cycle_id"]
        self._begin_care(fields, {"sensor_updates": {}, "manual_litres": data.get("litres")},
                         data["profile"], True, fixture=False)

    def _begin_care(self, fields, conditions, profile, auto_water, *, fixture):
        """Применить условия такта, запомнить контекст и отправить пробы для построения плана."""
        self.world.begin_step(fields["tick"], conditions["sensor_updates"], conditions.get("temp_delta_c", 0))
        self.pending = PendingCare(fields, profile, fixture, conditions.get("manual_litres"), auto_water)
        self.emit(self.sample_recipient, CARE_SAMPLE, {
            **fields, "profile": profile, "measurements": self.world.snapshot()["measurements"],
            "fan_on": self.world.state["fan_on"], "last_dose_tick": self.world.last_dose_tick,
            "manual_litres": self.pending.manual_litres, "auto_water": auto_water,
            "water_l": self.world.state["water_l"],
        })

    def _finish_care(self, fields, plan):
        """Сопоставить план с ожидающим тактом, исполнить шаги и опубликовать факты."""
        pending = self.pending
        if pending is None or fields != request_fields(pending.fields):
            return
        plan = self._checked_plan(pending, plan)
        water_before = self.world.state["water_l"]
        results = self.world.finish_step(fields["request_id"], plan)
        self.pending = None
        actions = [{**result["action"], "step_index": result["step_index"]}
                   for result in results if result["action"] is not None]
        self._publish(pending.fields, actions, fixture=pending.fixture, profile=pending.profile)
        if not pending.fixture:
            self._emit_care_result(pending, results, water_before)

    def _checked_plan(self, pending, plan):
        """Принять план с порядком шагов профиля или оформить отказ по каждому шагу."""
        steps = pending.profile["ordered_steps"]
        if (not isinstance(plan, list) or not all(isinstance(instruction, dict) for instruction in plan)
                or [instruction.get("step") for instruction in plan] != steps):
            return [{"step": step, "refusal": "invalid_care_plan"} for step in steps]
        return plan

    def _emit_care_result(self, pending, results, water_before):
        self.emit(CONTROLLER, CARE_RESULT, {
            **pending.fields, "reason": None, "steps": results, "water_l": self.committed["water_l"],
        })
