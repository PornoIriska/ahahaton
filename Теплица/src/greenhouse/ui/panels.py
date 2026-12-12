import pygame

from ..common.protocol import ARCHIVE_LIST, PROFILE_LIST
from .widgets import AMBER, BORDER, GOLD, INK, PANEL, PAPER, SUBTLE, Button, draw_button
from .window_state import PROFILE_PAGE_SIZE, SCENES, STEP_NAMES, STEP_ORDERS, THRESHOLDS, mismatch_text, readable, trial_fact

ARCHIVE_ROWS = 7
JOURNAL_ROWS = 8
RESULT_ROWS = 6
FORM_LABELS = {
    "name": "Имя профиля", "dry_below_pct": "Полив при влажности ниже, %", "fan_on_c": "Включить при, °C",
    "fan_off_c": "Выключить при, °C",
}
TITLES = {"profiles": "Профили выращивания", "archive": "Архив паспортов", "journal": "Журнал событий",
          "summary": "Смена пройдена", "result": "Результат испытания"}
STEP_STATUS = {"confirmed": "подтверждён", "skipped": "пропущен", "refused": "отклонён"}


def step_order(steps):
    return " → ".join(STEP_NAMES[step] for step in steps)


def page_size(session):
    """Выбрать число видимых записей по типу панели."""
    if session.panel == "journal":
        return len(session.journal), JOURNAL_ROWS
    if session.panel == "archive":
        return len(session.passports), ARCHIVE_ROWS
    if session.panel == "result":
        return len(session.verdict["mismatches"]), RESULT_ROWS
    return len(session.profiles), PROFILE_PAGE_SIZE


def page_number(session):
    """Ограничить номер страницы фактическим количеством записей."""
    count, size = page_size(session)
    last = max(0, (count - 1) // size)
    return min(session.panel_page, last), last


def scroll_panel(session, change):
    if session.panel in ("journal", "archive", "result", "profiles") and session.form is None:
        page, last = page_number(session)
        session.panel_page = min(last, max(0, page + change))


def page_items(session, items):
    page, _ = page_number(session)
    _, size = page_size(session)
    start = page * size
    return list(enumerate(items[start:start + size], start))


def buttons(session):
    """Составить список действий открытой панели, учитывая форму и текущую страницу."""
    label = "К профилям" if session.form is not None and not session.waiting else "Закрыть"
    yield Button((972, 126, 142, 40), label, "close")
    if session.panel == "profiles":
        if session.form is not None:
            for index, field in enumerate(("name", *THRESHOLDS)):
                y = 224 + 64 * index
                value = session.form[field]
                yield Button((587, y, 430, 40), value or "Введите имя", ("focus", field),
                             "field_focus" if session.focus == field else "secondary", not session.waiting)
            order = step_order(STEP_ORDERS[session.order_index])
            yield Button((587, 480, 430, 40), order, "order", enabled=not session.waiting)
            yield Button((587, 559, 196, 41), "Сохранить", "save_profile", "primary", not session.waiting)
            return
        for row, (_, profile) in enumerate(page_items(session, session.profiles)):
            name = profile["name"]
            style = "selected" if name == session.selected_profile else "scene"
            yield Button((170, 192 + 51 * row, 395, 42), name, ("profile", name), style, not session.waiting)
        selected = session.selected_profile is not None
        yield Button((604, 410, 220, 43), "Новый профиль", "add_profile", "primary",
                     enabled=session.default_profile is not None and not session.waiting)
        if selected:
            yield Button((836, 410, 220, 43), "Удалить профиль", "delete_profile", enabled=not session.waiting)
    elif session.panel == "archive":
        for row, (index, passport) in enumerate(page_items(session, session.passports)):
            label = f"{passport['profile_name']} · такт {passport['finished_tick']}"
            style = "selected" if index == session.selected_passport else "scene"
            yield Button((170, 192 + 51 * row, 395, 42), label, ("passport", index), style)
    if session.panel in ("profiles", "archive", "journal", "result"):
        page, last = page_number(session)
        if last:
            yield Button((170, 625, 110, 37), "‹  Назад", "prev", enabled=page > 0)
            yield Button((406, 625, 124, 37), "Дальше  ›", "next", enabled=page < last)


def dismiss(session):
    """Вернуться от формы к списку профилей либо закрыть панель."""
    if session.form is not None and not session.waiting:
        session.form = session.focus = None
        session.panel_message = ""
    else:
        session.close_panel()


def click(session, action):
    """Обработать выбор или редактирование записи, смену страницы и закрытие панели."""
    if isinstance(action, tuple):
        kind, value = action
        if kind == "focus":
            session.focus = value
        elif kind == "profile":
            session.selected_profile = value
            session.panel_message = ""
        elif kind == "passport":
            session.selected_passport = value
    elif action == "close":
        dismiss(session)
    elif action == "prev":
        scroll_panel(session, -1)
    elif action == "next":
        scroll_panel(session, 1)
    elif action == "add_profile":
        session.start_profile_form()
    elif action == "delete_profile":
        session.delete_profile()
    elif action == "save_profile":
        session.submit_profile()
    elif action == "order":
        session.order_index = (session.order_index + 1) % len(STEP_ORDERS)


def _profiles(painter, session):
    """Показать список профилей или форму с порогами и порядком шагов."""
    if session.form is not None:
        for index, field in enumerate(("name", *THRESHOLDS)):
            painter.text(FORM_LABELS[field], 265, 231 + 64 * index, 19, bold=True)
        painter.text("Порядок шагов", 265, 489, 19, bold=True)
        painter.text("Нажмите, чтобы изменить порядок или оставить один шаг.", 587, 525, 15, SUBTLE)
        return
    profile = next((profile for profile in session.profiles if profile["name"] == session.selected_profile), None)
    if profile is not None:
        painter.text(profile["name"], 604, 200, 29, bold=True, width=500)
        painter.text(step_order(profile["ordered_steps"]), 604, 246, 21)
        painter.text(f"Полив ниже {profile['dry_below_pct']:g} %", 604, 289, 18)
        painter.text(f"Вентиляция · вкл. {profile['fan_on_c']:g} °C / выкл. {profile['fan_off_c']:g} °C", 604, 319, 18)
        if session.scene is not None:
            painter.text("Запуск цикла доступен в теплице между испытаниями.", 604, 354, 16, SUBTLE)
        else:
            painter.text("Закройте панель, чтобы запустить выбранный профиль.", 604, 354, 16, SUBTLE, width=500)
    else:
        label = "Загрузка профилей…" if PROFILE_LIST in session.pending else "Нет профилей"
        painter.text(label, 170, 200, 20)


def _archive(painter, session):
    """Показать список паспортов и фактические шаги выбранного цикла."""
    if session.selected_passport is None:
        if ARCHIVE_LIST in session.pending:
            message = "Загрузка архива…"
        else:
            message = "Выберите паспорт слева." if session.passports else "В архиве пока нет паспортов."
        painter.text(message, 604, 200, 20)
        return
    passport = session.passports[session.selected_passport]
    painter.text(passport["profile_name"], 604, 200, 29, bold=True, width=500)
    painter.text(f"Такт завершения {passport['finished_tick']}  ·  Расход {passport['consumed_l']:g} л"
                 f"  ·  Остаток {passport['water_l']:g} л", 604, 249, 18)
    for index, step in enumerate(passport["steps"], 1):
        y = 294 + (index - 1) * 54
        painter.text(f"{index}. {STEP_NAMES[step['step']]} · {STEP_STATUS[step['status']]}", 604, y, 20, bold=True)
        if step["reason"]:
            painter.text(readable(step["reason"]), 619, y + 25, 17, SUBTLE, width=475)
    painter.text(f"Цикл {passport['cycle_id']}", 604, 459, 16, SUBTLE, width=495)
    painter.text(f"Сеанс {passport['session_id']}", 604, 486, 16, SUBTLE, width=495)


def _journal(painter, session):
    """Нарисовать страницу журнала вместе с тактами и идентификаторами запросов."""
    if not session.journal:
        painter.text("В текущей смене ещё нет событий.", 170, 194, 20)
    for row, (_, entry) in enumerate(page_items(session, list(reversed(session.journal)))):
        y = 182 + 54 * row
        tick = "—" if entry.tick is None else f"{entry.tick:02d}"
        painter.text(tick, 170, y, 18, SUBTLE, bold=True)
        painter.text(entry.message, 219, y, 19, width=885)
        painter.text(f"{entry.request_id}   {entry.route}", 219, y + 24, 15, SUBTLE, width=885)


def _result(painter, session):
    """Показать условие успеха, итог испытания и расхождения по тактам."""
    verdict = session.verdict
    scene = verdict["scenario"]
    title, goal = SCENES[scene]
    painter.text(title, 170, 185, 24, bold=True)
    painter.text("Цель", 170, 228, 17, SUBTLE, bold=True)
    painter.text(goal, 332, 227, 19)
    painter.text("Условие успеха", 170, 266, 17, SUBTLE, bold=True)
    painter.paragraph(session.trial_criteria[scene], 332, 265, 760, 19, color=INK)
    if verdict["passed"]:
        painter.text("Испытание пройдено", 170, 323, 20, bold=True)
        painter.paragraph(trial_fact(verdict), 170, 357, 935, 20, color=INK)
    else:
        painter.text("Испытание провалено", 170, 323, 20, bold=True)
        for row, (_, mismatch) in enumerate(page_items(session, verdict["mismatches"])):
            painter.text(mismatch_text(mismatch, expected=True), 170, 362 + row * 40, 19, AMBER, width=935)


def _summary(painter, session):
    for index, (scene, (name, _)) in enumerate(SCENES.items()):
        y = 190 + index * 80
        painter.box((170, y, 940, 70), PANEL, 10)
        painter.leaf(190, y + 18, True)
        painter.text(name, 231, y + 9, 22, bold=True)
        painter.text(trial_fact(session.passed_trials[scene]), 231, y + 40, 18)


def draw(painter, session):
    """Нарисовать открытую панель поверх пульта и добавить её кнопки."""
    veil = pygame.Surface(painter.area.size, pygame.SRCALPHA)
    veil.fill((*INK, 124))
    painter.screen.blit(veil, painter.area)
    painter.box((144, 104, 992, 590), PAPER, 16, border=BORDER)
    painter.text(TITLES[session.panel], 169, 126, 29, bold=True)
    painter.box((169, 174, 942, 1), BORDER, 0)
    render = {"profiles": _profiles, "archive": _archive, "journal": _journal, "result": _result, "summary": _summary}
    render[session.panel](painter, session)
    if session.panel_message:
        painter.text(session.panel_message, 587, 626 if session.form is not None else 570, 17, AMBER, width=522)
    for button in buttons(session):
        draw_button(painter, button)
    if session.panel in ("profiles", "archive", "journal", "result") and session.form is None:
        page, last = page_number(session)
        if last:
            painter.text(f"{page + 1} из {last + 1}", 306, 636, 16, SUBTLE)
