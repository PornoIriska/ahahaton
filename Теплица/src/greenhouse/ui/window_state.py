"""Состояние пульта, команды оператора и обработка ответов."""

from collections import deque
from dataclasses import dataclass

from ..common.protocol import (
    ACTION_OBSERVED, ARCHIVE, ARCHIVE_LIST, ARCHIVE_REPLY, CYCLE_START, DIAGNOSTIC,
    IRRIGATION_REQUEST, MONITOR, PRODUCT_REPLY, PROFILE_ADD, PROFILE_LIST, PROFILE_REMOVE,
    SCENARIO_MANUAL_WATER, SCENARIO_RUNNER, SCENARIO_START, SCENARIO_STATUS, SCENARIO_STEP,
    SIMULATOR, SNAPSHOT_REQUEST, STATE_SNAPSHOT, TRIAL_RESULT, UI, UNKNOWN_OPERATION, WORKSPACE_START,
)
from ..scenarios.fixtures import load_shift
from .camera_view import CameraView

_, TRIALS = load_shift()
SCENES = {name: (trial["label"], trial["goal"]) for name, trial in TRIALS.items()}
AUTO_INTERVAL = 1.25
SCENE_COMMANDS = (SCENARIO_START, WORKSPACE_START, SCENARIO_STEP, SCENARIO_MANUAL_WATER)
PRODUCT_COMMANDS = (CYCLE_START, IRRIGATION_REQUEST, PROFILE_ADD, PROFILE_REMOVE)
THRESHOLDS = ("dry_below_pct", "fan_on_c", "fan_off_c")
PROFILE_PAGE_SIZE = 7
STEP_NAMES = {"climate": "Климат", "irrigation": "Полив"}
STEP_ORDERS = (("climate", "irrigation"), ("irrigation", "climate"), ("climate",), ("irrigation",))
REASONS = {
    "reserve": "сработал резерв воды", "stale": "нет свежих данных", "invalid_dose": "неверный объём",
    "controller_busy": "идёт предыдущая операция", "equipment_busy": "оборудование занято",
    "inactive_workspace": "сначала вернитесь в теплицу", "invalid_name": "введите имя профиля",
    "unknown_profile": "профиль не найден", "duplicate_profile": "такой профиль уже есть",
    "invalid_steps": "проверьте порядок шагов", "invalid_thresholds": "проверьте пороги профиля",
    "fan_unchanged": "режим вентиляции уже выбран", "watering_not_needed": "полив не требуется",
    "stale_temperature": "нет свежих данных о температуре", "incomplete_cycle": "цикл не завершён",
    "sample_already_used": "проба уже использована для полива",
    "invalid_care_plan": "план расходится с проверкой оборудования",
    "manual_request_required": "нужен ручной запрос полива",
}
COMMAND_NAMES = {
    SCENARIO_START: "загрузка испытания", WORKSPACE_START: "загрузка теплицы", SCENARIO_STEP: "такт",
    SCENARIO_MANUAL_WATER: "порция по запросу оператора", CYCLE_START: "цикл ухода",
    IRRIGATION_REQUEST: "ручной полив", PROFILE_ADD: "добавление профиля", PROFILE_REMOVE: "удаление профиля",
    ARCHIVE_LIST: "просмотр архива", UNKNOWN_OPERATION: "проверка маршрута",
}
FIELDS = {
    "water_l": ("Вода", "л"), "soil_pct": ("Влажность грунта", "%"), "temp_c": ("Температура", "°C"),
    "dose_count": ("Число порций", ""), "issued_l": ("Выдано воды", "л"),
    "confirmed_dose_count": ("Подтверждённые порции", ""),
    "age_ticks": ("Возраст пробы", "мин"), "fan_on": ("Вентиляция", ""),
    "pump_on": ("Насос", ""), "reason": ("Причина отказа", ""), "snapshot_revision": ("Ревизия снимка", ""),
}


def readable(value):
    if type(value) is bool:
        return "вкл." if value else "выкл."
    if isinstance(value, (int, float)):
        return f"{value:g}"
    return "—" if value is None else REASONS.get(value, value)


def mismatch_text(mismatch, *, expected=False):
    """Преобразовать расхождение по полю в читаемую строку с ожидаемым и фактическим значением."""
    label, unit = FIELDS.get(mismatch["field"], (mismatch["field"], ""))
    suffix = f" {unit}" if unit else ""
    actual = readable(mismatch["actual"])
    prefix = f"Такт {mismatch['tick']} · {label}"
    if expected:
        wanted = readable(mismatch["expected"])
        return f"{prefix} · {actual}{suffix}, ожидалось {wanted}{suffix}"
    return f"{prefix} · {actual}{suffix}"


def expected_trial_facts():
    """Краткие условия успеха для пульта по тем же сценариям, что читает ведущий."""
    water_before = TRIALS["water"]["initial"]
    water_after = TRIALS["water"]["steps"][-1]["expect"]
    heat_steps = TRIALS["heat"]["steps"]
    fan_on = heat_steps[0]["expect"]["temp_c"]
    fan_off = heat_steps[-1]["expect"]["temp_c"]
    manual = TRIALS["reserve"]["steps"][0]
    stale = TRIALS["sensor"]["steps"][0]["expect"]
    restored = TRIALS["sensor"]["steps"][-1]
    manual_stale = TRIALS["manual_stale"]["steps"][0]["expect"]
    first_dose, second_dose = [step["expect"] for step in TRIALS["repeat_sample"]["steps"]]
    return {
        "water": (
            f"Вода {water_before['water_l']:g} → {water_after['water_l']:g} л, "
            f"влажность {water_before['soil_pct']:g} → {water_after['soil_pct']:g} %. "
            f"Всего порций — {water_after['dose_count']}."
        ),
        "heat": f"Включить вентилятор при {fan_on:g} °C, охлаждать до {fan_off:g} °C и выключить.",
        "reserve": f"Отклонить запрос на {manual['litres']:g} л и сохранить {manual['expect']['water_l']:g} л в баке.",
        "sensor": (
            f"До восстановления — {stale['water_l']:g} л. На такте {restored['tick']} — порция "
            f"и остаток {restored['expect']['water_l']:g} л. Вентилятор работает."
        ),
        "manual_stale": (f"При возрасте пробы {manual_stale['age_ticks']} мин отклонить запрос. "
                         f"В баке остаётся {manual_stale['water_l']:g} л."),
        "repeat_sample": (f"Выдать {first_dose['issued_l']:g} л на первом такте. Второй запрос по той же пробе "
                          f"отклонить. Остаток — {second_dose['water_l']:g} л."),
    }


def trial_fact(verdict):
    """Выбрать наблюдаемый итог для краткой карточки результата."""
    facts = verdict["facts"]
    first, last = facts[0], facts[-1]
    scenario = verdict["scenario"]
    if scenario == "water":
        return (f"Вода {first['water_l']:g} → {last['water_l']:g} л, грунт "
                f"{first['soil_pct']:g} → {last['soil_pct']:g} %, порций {last['dose_count']}")
    if scenario == "heat":
        started = next(fact for fact in facts if fact["fan_on"])
        return f"Вентилятор включился при {started['temp_c']:g} °C и выключился при {last['temp_c']:g} °C"
    if scenario == "reserve":
        return f"Сработал резерв. Выдано {last['issued_l']:g} л, в баке {last['water_l']:g} л."
    if scenario == "manual_stale":
        return (f"Пробе {last['age_ticks']} мин. Выдано {last['issued_l']:g} л, "
                f"в баке {last['water_l']:g} л.")
    if scenario == "repeat_sample":
        return (f"Первая порция {facts[1]['issued_l']:g} л. Вторая отклонена, "
                f"в баке {last['water_l']:g} л.")
    stale = facts[1]
    return (f"При возрасте пробы {stale['age_ticks']} мин осталось {stale['water_l']:g} л. "
            f"После восстановления выдано {last['issued_l']:g} л")


@dataclass(frozen=True)
class JournalEntry:
    tick: int | None
    message: str
    request_id: str
    route: str


class WindowSession:
    def __init__(self, client, mode, scene=None):
        """Создать состояние пульта, журнал и панели, затем запросить исходную сцену."""
        self.client = client
        self.mode = mode
        self.trial_criteria = expected_trial_facts()
        self.view = CameraView(client.session_id)
        self.scene = self.status = self.verdict = None
        self.pending_verdict = None
        self.pending = {}
        self.passed_trials = {}
        self.next_step_at = None
        self.summary_due = False
        self.journal = deque(maxlen=150)
        self.panel = None
        self.panel_page = 0
        self.profiles = []
        self.default_profile = None
        self.selected_profile = None
        self.passports = []
        self.selected_passport = None
        self.form = None
        self.focus = None
        self.order_index = 0
        self.panel_message = ""
        self.seen_actions = set()
        if scene is None:
            self.request(SNAPSHOT_REQUEST)
            self.request(PROFILE_LIST)
        else:
            self.select_scene(scene)

    @property
    def waiting(self):
        return any(command in self.pending for command in (*SCENE_COMMANDS, *PRODUCT_COMMANDS))

    @property
    def paused(self):
        return self.next_step_at is None

    def request(self, operation, *, tick=None, **parameters):
        """Отправить запрос один раз до ответа и связать запись журнала с его идентификатором."""
        if operation in self.pending:
            return
        if tick is None:
            tick = 0 if self.view.snapshot is None else self.view.snapshot["tick"]
        audit = operation in COMMAND_NAMES
        request_id = self.client.send(operation, tick=tick, audit_route=audit, **parameters)
        self.pending[operation] = request_id
        if audit:
            self._log(tick, f"Запрошено · {COMMAND_NAMES[operation]}", request_id)

    def can_change_scene(self):
        return not self.waiting

    def select_scene(self, scene, *, new_shift=False):
        """Открыть новый сеанс, сбросить состояние сцены и по запросу очистить прогресс смены."""
        if not self.can_change_scene():
            return
        self.client.new_session()
        self.view = CameraView(self.client.session_id)
        self.scene = scene
        self.status = self.verdict = self.pending_verdict = None
        self.pending.clear()
        self.seen_actions.clear()
        self.next_step_at = None
        self.summary_due = False
        self.close_panel()
        if new_shift:
            self.passed_trials.clear()
            self.journal.clear()
        if scene is None:
            self.request(WORKSPACE_START, tick=0)
        else:
            self.request(SCENARIO_START, tick=0, scenario=scene)
        if self.default_profile is None:
            self.request(PROFILE_LIST)

    def can_step(self):
        return (self.scene is not None and self.status is not None and self.status["accepted"]
                and not self.status["finished"] and not self.waiting)

    def manual_required(self):
        return self.status is not None and self.status["manual_required"]

    def step(self, *, manual=False):
        """Отправить очередной такт, если запрошенный вид действия соответствует условию сцены."""
        if self.can_step() and manual == self.manual_required():
            command = SCENARIO_MANUAL_WATER if manual else SCENARIO_STEP
            self.request(command, tick=self.status["tick"] + 1)

    def advance(self, now):
        """Продвинуть автопрогон по таймеру и открыть итог после окончания эффекта."""
        if not self.paused and now >= self.next_step_at and not self.manual_required():
            self.step()
        if (self.summary_due and self.panel is None and self.view.dose_phase(now) is None
                and self.view.visible_refusal(now) is None):
            self.open_panel("summary")

    def toggle_pause(self, now):
        if not self.paused:
            self.next_step_at = None
        elif self.can_step() and not self.manual_required():
            self.next_step_at = now + AUTO_INTERVAL

    def open_panel(self, panel):
        """Приостановить автопрогон и запросить данные, нужные открываемой панели."""
        self.next_step_at = None
        if panel == "summary":
            self.summary_due = False
        self.panel = panel
        self.panel_page = 0
        self.panel_message = ""
        self.focus = None
        if panel == "profiles":
            self.request(PROFILE_LIST)
        if panel == "archive":
            self.passports = []
            self.selected_passport = None
            self.request(ARCHIVE_LIST)

    def close_panel(self):
        self.panel = self.form = self.focus = None
        self.panel_message = ""

    def can_care(self):
        return self.scene is None and self.view.snapshot is not None and not self.waiting

    def care(self, command):
        """Запросить цикл выбранного профиля или ручную порцию в рабочем режиме теплицы."""
        if not self.can_care():
            return
        if command == CYCLE_START and self.selected_profile is not None:
            self.request(command, name=self.selected_profile)
        elif command == IRRIGATION_REQUEST:
            self.request(command, litres=self.view.snapshot["dose_l"])

    def start_profile_form(self):
        """Заполнить форму исходными порогами и порядком шагов базового профиля."""
        if self.default_profile is not None and not self.waiting:
            self.form = {"name": "", **{field: str(self.default_profile[field]) for field in THRESHOLDS}}
            self.order_index = STEP_ORDERS.index(tuple(self.default_profile["ordered_steps"]))
            self.focus = "name"
            self.panel_message = ""

    def submit_profile(self):
        """Преобразовать ввод порогов и отправить новый профиль на проверку."""
        if self.form is None or self.waiting:
            return
        try:
            thresholds = {field: float(self.form[field].replace(",", ".")) for field in THRESHOLDS}
        except ValueError:
            self.panel_message = "Введите числовые пороги."
            return
        self.request(PROFILE_ADD, name=self.form["name"], ordered_steps=list(STEP_ORDERS[self.order_index]),
                     **thresholds)

    def delete_profile(self):
        if self.selected_profile is not None and not self.waiting:
            self.request(PROFILE_REMOVE, name=self.selected_profile)

    def receive(self, event, now):
        """Применить снимки и факты текущего сеанса, затем связать ответы с ожидающими командами."""
        data = event.parameters
        if event.destination != UI or data["session_id"] != self.client.session_id:
            return
        route = (event.source, event.operation)
        request_id = data["request_id"]
        # Симулятор присылает эффекты и снимки независимо от того, ждёт ли их кнопка.
        if route == (SIMULATOR, STATE_SNAPSHOT):
            self.view.receive(event, now)
            if self.pending.get(SNAPSHOT_REQUEST) == request_id:
                del self.pending[SNAPSHOT_REQUEST]
            return
        if route == (SIMULATOR, ACTION_OBSERVED):
            if data["effect_id"] not in self.seen_actions:
                self.seen_actions.add(data["effect_id"])
                self.view.receive(event, now)
                self._record_action(data)
            return
        command = next((name for name, key in self.pending.items() if key == request_id), None)
        if route == (MONITOR, DIAGNOSTIC):
            self._record_diagnostic(data, command)
            return
        if command is None:
            return
        if route == (SCENARIO_RUNNER, TRIAL_RESULT):
            if command in (SCENARIO_STEP, SCENARIO_MANUAL_WATER) and data["scenario"] == self.scene:
                # Лист можно начислить после подтверждения завершения такта.
                self.pending_verdict = data
            return
        if route == (SCENARIO_RUNNER, SCENARIO_STATUS) and command in SCENE_COMMANDS:
            self._record_status(command, data, now)
        elif event.source in self.client.product_reply_sources and event.operation == PRODUCT_REPLY and command == data["command"]:
            self._record_product(event.source, command, data)
        elif route == (ARCHIVE, ARCHIVE_REPLY) and command == ARCHIVE_LIST:
            self.passports = list(reversed(data["passports"]))
            self._log(data["tick"], f"Паспортов в архиве: {len(self.passports)}", request_id, "archive → ui")
        else:
            return
        del self.pending[command]

    def _record_status(self, command, data, now):
        """Применить статус такта, подтвердить ожидающий вердикт и обновить таймер автопрогона."""
        tick, request_id = data["tick"], data["request_id"]
        if not data["accepted"]:
            self.next_step_at = None
            self._log(tick, f"Запрос отклонён · {readable(data['reason'])}", request_id, "scenario_runner → ui")
            return
        self.status = data
        message = "Теплица загружена" if command == WORKSPACE_START else (
            "Испытание загружено" if command == SCENARIO_START else "Такт подтверждён")
        self._log(tick, message, request_id, "scenario_runner → ui")
        if data["finished"]:
            self.next_step_at = None
            if self.pending_verdict is not None and self.pending_verdict["request_id"] == request_id:
                self.verdict = self.pending_verdict
                self.pending_verdict = None
                self._record_verdict(self.verdict)
        elif data["manual_required"]:
            self.next_step_at = None
        elif not self.paused:
            self.next_step_at = now + AUTO_INTERVAL

    def _record_verdict(self, data):
        """Начислить лист за пройденное испытание и записать наблюдаемый итог."""
        request_id = data["request_id"]
        if data["passed"]:
            already_complete = len(self.passed_trials) == len(SCENES)
            self.passed_trials[self.scene] = data
            self._log(data["tick"], f"Испытание пройдено · {trial_fact(data)}", request_id, "scenario_runner → ui")
            if not already_complete and len(self.passed_trials) == len(SCENES):
                self.summary_due = True
        else:
            for mismatch in data["mismatches"]:
                self._log(mismatch["tick"], mismatch_text(mismatch, expected=True), mismatch["request_id"],
                          "scenario_runner → ui")
            self._log(data["tick"], "Испытание провалено", request_id, "scenario_runner → ui")

    def _log(self, tick, message, request_id, route=""):
        self.journal.append(JournalEntry(tick, message, request_id, route))

    def _record_diagnostic(self, data, command):
        """Записать решение монитора и снять ожидание команды при запрете маршрута."""
        route = data["route"]
        allowed = data["reason"] == "route_allowed"
        message = "Монитор разрешил маршрут" if allowed else "Монитор отклонил маршрут"
        self._log(data["tick"], f"{message} · {COMMAND_NAMES.get(route['operation'], route['operation'])}",
                  data["request_id"], f"{route['source']} → {route['destination']} · {route['operation']}")
        if not allowed and command is not None:
            del self.pending[command]
            if command in SCENE_COMMANDS:
                self.next_step_at = None
            if self.panel is not None:
                self.panel_message = message

    def _record_action(self, data):
        """Записать фактическую выдачу воды, отказ или изменение вентиляции."""
        if data["action"] == "fan_set":
            message = "Вентиляция включена" if data["after"]["fan_on"] else "Вентиляция выключена"
        elif data["accepted"]:
            message = f"Выдано {data['actual_litres']:g} л · {data['before']['water_l']:g} → {data['after']['water_l']:g} л"
        else:
            message = f"Полив отклонён · {readable(data['reason'])} · осталось {data['after']['water_l']:g} л"
        self._log(data["tick"], message, data["request_id"], f"simulator → ui · {data['action']}")

    def _record_product(self, source, command, data):
        """Обновить список профилей и показать подтверждённый результат ухода или редактирования."""
        if "profiles" in data:
            self.profiles = data["profiles"]
            names = [profile["name"] for profile in self.profiles]
            if command == PROFILE_ADD and data["accepted"]:
                self.selected_profile = data["name"]
            if self.selected_profile not in names:
                self.selected_profile = names[0] if names else None
        if command == PROFILE_LIST and data["accepted"]:
            self.default_profile = data["default_profile"]
            return
        if not data["accepted"]:
            message = f"Операция отклонена · {readable(data['reason'])}"
        elif command == CYCLE_START:
            message = f"Паспорт в архиве · {data['profile_name']}"
        elif command == IRRIGATION_REQUEST:
            message = f"Ручной полив подтверждён · осталось {data['water_l']:g} л"
        else:
            verb = "добавлен" if command == PROFILE_ADD else "удалён"
            message = f"Профиль {verb} · {data['name']}"
        self._log(data["tick"], message, data["request_id"], f"{source} → ui · {command}")
        if self.panel == "profiles":
            self.panel_message = message
            if command == PROFILE_ADD and data["accepted"]:
                self.form = self.focus = None
                self.panel_page = (len(self.profiles) - 1) // PROFILE_PAGE_SIZE
