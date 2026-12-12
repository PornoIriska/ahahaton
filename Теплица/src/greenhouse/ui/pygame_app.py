from time import monotonic

import pygame

from ..common.protocol import CYCLE_START, IRRIGATION_REQUEST, SNAPSHOT_REQUEST, UNKNOWN_OPERATION
from . import panels
from .camera import CameraRenderer
from .widgets import AMBER, BACKGROUND, BORDER, GOLD, INK, PANEL, PAPER, SUBTLE, WINDOW_SIZE, Button, Painter, draw_button
from .window_state import SCENES, THRESHOLDS, WindowSession, mismatch_text, trial_fact

CAMERA_RECT = (27, 91, 768, 432)
SCENE_TOP = 176
SCENE_SPACING = 40
EVENTS_PER_FRAME = 32


def viewport(size):
    """Рассчитать область сцены с сохранением пропорций при изменении размера окна."""
    width, height = size
    scale = min(width / WINDOW_SIZE[0], height / WINDOW_SIZE[1])
    fitted = (round(WINDOW_SIZE[0] * scale), round(WINDOW_SIZE[1] * scale))
    return pygame.Rect((width - fitted[0]) // 2, (height - fitted[1]) // 2, *fitted)


def logical_position(position, area):
    """Перевести координаты мыши из окна в координаты макета."""
    if not area.collidepoint(position):
        return None
    return ((position[0] - area.left) * WINDOW_SIZE[0] // area.width,
            (position[1] - area.top) * WINDOW_SIZE[1] // area.height)


def buttons(session):
    """Сформировать кнопки пульта и их доступность для текущего состояния сеанса."""
    if session.scene is not None:
        yield Button((600, 20, 92, 35), "Теплица", "workspace", enabled=session.can_change_scene())
    yield Button((701, 20, 111, 35), "Профили", "profiles")
    yield Button((821, 20, 80, 35), "Архив", "archive")
    yield Button((910, 20, 135, 35), "Новая смена", "new_shift", enabled=session.can_change_scene())

    for index, (name, (label, _)) in enumerate(SCENES.items()):
        style = "selected" if name == session.scene else "scene"
        row, column = divmod(index, 2)
        yield Button((841 + column * 203, SCENE_TOP + row * SCENE_SPACING, 195, 37), label, name, style,
                     session.can_change_scene(), checked=name in session.passed_trials)

    if session.scene is not None:
        yield from _trial_buttons(session)
    else:
        snapshot = session.view.snapshot
        yield Button((841, 459, 398, 44), "Запустить цикл", CYCLE_START,
                     "primary", session.can_care() and session.selected_profile is not None)
        label = "Ручной полив" if snapshot is None else f"Ручной полив · {snapshot['dose_l']:g} л"
        yield Button((841, 513, 398, 39), label, IRRIGATION_REQUEST, enabled=session.can_care())
    if len(session.passed_trials) == len(SCENES):
        yield Button((841, 618, 398, 38), "Смена пройдена · Итоги", "summary")
    yield Button((34, 714, 233, 43), "Журнал событий  ›", "journal")


def _trial_buttons(session):
    """Расположить кнопки испытаний и выбрать доступное действие текущего такта."""
    can_repeat = session.can_change_scene()
    if session.verdict is not None:
        yield Button((841, 552, 195, 39), "Результат", "result", "primary")
        yield Button((1044, 552, 195, 39), "Повторить", "reset", enabled=can_repeat)
        return

    status = session.status
    if status is None or not status["accepted"] or status["finished"]:
        yield Button((841, 538, 398, 39), "Повторить", "reset", enabled=can_repeat)
        return

    step_ready = session.can_step()
    if session.manual_required():
        snapshot = session.view.snapshot
        label = "Запросить полив" if snapshot is None else f"Запросить полив · {snapshot['dose_l']:g} л"
        yield Button((841, 485, 398, 44), label, "manual", "primary", step_ready)
        yield Button((841, 538, 398, 39), "Повторить", "reset", enabled=can_repeat)
    else:
        if session.paused:
            yield Button((841, 485, 398, 44), "Следующий такт", "step", "primary", step_ready)
        label = "Автопрогон" if session.paused else "Пауза"
        yield Button((841, 538, 195, 39), label, "pause", enabled=step_ready or not session.paused)
        yield Button((1044, 538, 195, 39), "Повторить", "reset", enabled=can_repeat)


def _cards(painter, snapshot):
    """Нарисовать карточки измерений и оборудования по опубликованному снимку."""
    values = ["—", "—", "—"]
    details = ["Показание термометра", "Последняя проба", "Остаток в баке"]
    warning = False
    if snapshot is not None:
        readings = snapshot["measurements"]
        temperature, soil = readings.get("temperature"), readings.get("soil")
        if temperature is not None:
            values[0] = f"{temperature['value']:g} °C"
            details[0] = f"Возраст пробы · {temperature['age_ticks']} мин"
        if soil is not None:
            values[1] = f"{soil['value']:g} %"
            details[1] = f"Возраст пробы · {soil['age_ticks']} мин"
        warning = soil is None or not 0 <= soil["age_ticks"] <= snapshot["max_sample_age_ticks"]
        values[2] = f"{snapshot['water_l']:g} л"
        details[2] = f"Резерв {snapshot['reserve_l']:g} л из {snapshot['capacity_l']:g} л"

    for index, name in enumerate(("Температура", "Влажность почвы", "Вода в баке")):
        x = 27 + 259 * index
        alert = index == 1 and warning
        painter.box((x, 535, 250, 126), GOLD if alert else PANEL, 10)
        painter.text(name, x + 17, 547, 18, bold=True)
        painter.text(values[index], x + 17, 575, 36, bold=True)
        painter.text(details[index], x + 17, 630, 15, AMBER if alert else SUBTLE)
        if alert:
            painter.text("Нет свежих данных", x + 17, 609, 15, AMBER, bold=True)


def _trials(painter, session):
    """Нарисовать прогресс смены, цель и итог выбранного испытания."""
    painter.box((817, 80, 447, 594), PAPER, 15, border=BORDER)
    painter.text("Испытания смены", 841, 101, 27, bold=True)
    painter.text(f"{len(session.passed_trials)} из {len(SCENES)}", 841, 144, 21, bold=True)
    for index, name in enumerate(SCENES):
        painter.leaf(929 + index * 36, 146, name in session.passed_trials)

    if session.scene is not None:
        painter.text("Цель", 841, 322, 15, SUBTLE, bold=True)
        painter.text(SCENES[session.scene][1], 841, 342, 18, width=393)
        painter.text("Условие успеха", 841, 372, 15, SUBTLE, bold=True)
        painter.paragraph(session.trial_criteria[session.scene], 841, 393, 393, 16, color=INK)
        if session.verdict is not None:
            passed = session.verdict["passed"]
            painter.box((841, 458, 398, 83), PANEL if passed else GOLD, 8)
            painter.text("Испытание пройдено" if passed else "Испытание провалено", 853, 466, 19, bold=True)
            if passed:
                painter.paragraph(trial_fact(session.verdict), 853, 492, 373, 16, color=INK)
            elif session.verdict["mismatches"]:
                mismatch = mismatch_text(session.verdict["mismatches"][0], expected=True)
                painter.paragraph(mismatch, 853, 492, 373, 16, color=INK)
        else:
            if session.status is None:
                status = "Загрузка" if session.waiting else "Загрузка отклонена · см. журнал"
            elif session.waiting:
                status = "Ожидание подтверждения…"
            elif session.manual_required():
                status = "Ожидание ручного полива"
            else:
                status = "Пауза" if session.paused else "Автопрогон"
            painter.text(status, 841, 460, 16, SUBTLE)
    else:
        painter.text("Уход за теплицей", 841, 362, 20, bold=True)
        painter.text(session.selected_profile or "Выберите профиль", 841, 393, 18, SUBTLE, width=395)
        if session.waiting:
            painter.text("Ожидание подтверждения…", 841, 420, 16, SUBTLE)


def draw_window(screen, session, renderer, fonts, now):
    """Составить кадр из камеры, карточек, журнала и открытой панели."""
    area = viewport(screen.get_size())
    screen.fill(INK)
    screen.fill(BACKGROUND, area)
    painter = Painter(screen, area, fonts)
    snapshot = session.view.snapshot
    painter.text("Автономная смена", 25, 6, 34, bold=True)
    painter.text("Теплица № 1", 27, 47, 16, SUBTLE)
    tick = "Ожидание снимка" if snapshot is None else f"Такт {snapshot['tick']:02d}"
    painter.text(tick, 1250, 12, 24, bold=True, align_right=True)
    mode = "Ранний прототип" if session.mode == "starter" else "Контрольная сборка"
    painter.text(mode, 1250, 46, 16, SUBTLE, align_right=True)
    painter.box((16, 72, 1248, 1), BORDER, 0)

    painter.box((16, 80, 790, 594), PAPER, 15, border=BORDER)
    renderer.draw_camera(screen.subsurface(painter.rect(CAMERA_RECT)), session.view, now)
    _cards(painter, snapshot)
    _trials(painter, session)

    painter.box((16, 688, 1248, 96), PAPER, 13, border=BORDER)
    if not session.journal:
        painter.text("Подтверждения действий появятся здесь", 315, 720, 17, SUBTLE)
    for index, entry in enumerate(list(session.journal)[-2:]):
        y = 705 + index * 35
        painter.text("—" if entry.tick is None else f"{entry.tick:02d}", 316, y, 17, SUBTLE, bold=True)
        painter.text(entry.message, 363, y, 18, width=875)
    for button in buttons(session):
        draw_button(painter, button)
    if session.panel is not None:
        panels.draw(painter, session)


def _key(session, key, now):
    """Обработать горячие клавиши или редактирование формы и вернуть признак продолжения."""
    if key == pygame.K_ESCAPE:
        if session.panel is None:
            return False
        panels.dismiss(session)
    elif session.panel is not None:
        if session.form is not None and not session.waiting:
            if key == pygame.K_BACKSPACE and session.focus is not None:
                session.form[session.focus] = session.form[session.focus][:-1]
            elif key == pygame.K_TAB:
                fields = ("name", *THRESHOLDS)
                session.focus = fields[(fields.index(session.focus) + 1) % len(fields)]
            elif key == pygame.K_RETURN:
                session.submit_profile()
    elif key == pygame.K_SPACE:
        session.request(SNAPSHOT_REQUEST)
    elif key == pygame.K_F2:
        session.request(UNKNOWN_OPERATION)
    elif key in (pygame.K_F3, pygame.K_F4):
        session.care(CYCLE_START if key == pygame.K_F3 else IRRIGATION_REQUEST)
    elif key == pygame.K_F5:
        session.open_panel("archive")
    elif key == pygame.K_RIGHT:
        _activate(session, "step", now)
    elif key == pygame.K_r and session.scene is not None:
        session.select_scene(session.scene)
    return True


def _activate(session, action, now):
    """Преобразовать действие кнопки пульта в команду сеанса или открытие панели."""
    if action in SCENES:
        session.select_scene(action)
    elif action == "step":
        session.next_step_at = None
        session.step()
    elif action == "manual":
        session.step(manual=True)
    elif action == "pause":
        session.toggle_pause(now)
    elif action in ("reset", "workspace", "new_shift"):
        session.select_scene(session.scene if action == "reset" else None, new_shift=action == "new_shift")
    elif action in ("profiles", "archive", "journal", "result", "summary"):
        session.open_panel(action)
    else:
        session.care(action)


def _click(session, point, now):
    """Найти доступную кнопку под указателем и передать действие пульту или панели."""
    if point is None:
        return
    available = buttons(session) if session.panel is None else panels.buttons(session)
    for button in available:
        if button.enabled and pygame.Rect(button.rect).collidepoint(point):
            if session.panel is None:
                _activate(session, button.action, now)
            else:
                panels.click(session, button.action)
            return


def _handle_window_events(session, screen, now):
    """Обработать ввод и вернуть False, если окно пора закрыть."""
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            return False
        if event.type == pygame.KEYDOWN and not _key(session, event.key, now):
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            point = logical_position(event.pos, viewport(screen.get_size()))
            _click(session, point, now)
        elif event.type == pygame.TEXTINPUT and session.form is not None and session.focus and not session.waiting:
            field = session.focus
            limit = 80 if field == "name" else 16
            session.form[field] = (session.form[field] + event.text)[:limit]
        elif event.type == pygame.MOUSEWHEEL:
            panels.scroll_panel(session, -event.y)
    return True


def run_window(client, mode, scene=None, *, fps=30):
    """Запустить цикл Pygame в главном потоке процесса."""
    pygame.display.init()
    try:
        pygame.font.init()
        pygame.display.set_mode(WINDOW_SIZE, pygame.RESIZABLE)
        pygame.display.set_caption(f"Автономная смена [{mode}]")
        clock = pygame.time.Clock()
        session = WindowSession(client, mode, scene)
        renderer = CameraRenderer()
        fonts = {}
        while True:
            screen = pygame.display.get_surface()
            now = monotonic()
            if not _handle_window_events(session, screen, now):
                return 0

            # Ограничиваем чтение очереди, чтобы успевать рисовать и принимать ввод.
            for _ in range(EVENTS_PER_FRAME):
                event = client.receive()
                if event is None:
                    break
                session.receive(event, now)
            session.advance(now)
            draw_window(screen, session, renderer, fonts, now)
            pygame.display.flip()
            clock.tick(fps)
    finally:
        pygame.quit()
