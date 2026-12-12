import json
import sys
from time import monotonic

from ..common.protocol import (
    ACTION_OBSERVED, ARCHIVE, ARCHIVE_LIST, ARCHIVE_REPLY, CONTROLLER_REQUESTS, DIAGNOSTIC,
    MONITOR, PRODUCT_REPLY, SCENARIO_MANUAL_WATER, SCENARIO_RUNNER, SCENARIO_START, SCENARIO_STATUS, SCENARIO_STEP,
    SIMULATOR, SNAPSHOT_REQUEST, STATE_SNAPSHOT, TRIAL_RESULT, UI, UNKNOWN_OPERATION,
)
from ..scenarios.fixtures import load_shift


def run_headless(client, mode):
    """Проверить получение снимка и отказ монитора для предусмотренного проверочного запроса."""
    pending = {
        client.send(SNAPSHOT_REQUEST): (SIMULATOR, STATE_SNAPSHOT),
        client.send(UNKNOWN_OPERATION): (MONITOR, DIAGNOSTIC),
    }
    deadline = monotonic() + 5
    while pending:
        remaining = deadline - monotonic()
        event = client.receive(remaining) if remaining > 0 else None
        if event is None:
            print(f"Истекло время ожидания: {', '.join(op for _, op in pending.values())}", file=sys.stderr)
            return 1

        data = event.parameters
        request_id = data.get("request_id")
        if data.get("session_id") != client.session_id or request_id not in pending:
            continue
        if pending[request_id] != (event.source, event.operation) or event.destination != UI:
            print(f"Неожиданный ответ: {event}", file=sys.stderr)
            return 1
        if event.operation == DIAGNOSTIC and (
            data.get("reason") != "route_denied"
            or data.get("route") != {"source": UI, "destination": SIMULATOR, "operation": UNKNOWN_OPERATION}
        ):
            print(f"Не подтверждён отказ для проверочного маршрута: {event}", file=sys.stderr)
            return 1

        print(json.dumps({"mode": mode, "operation": event.operation, **data}, ensure_ascii=False))
        del pending[request_id]
    return 0


def _read_step(client, mode, request_id):
    """Напечатать факты по запросу, сверить снимок с подтверждением такта и вернуть статус."""
    snapshot = None
    verdict = None
    deadline = monotonic() + 5
    while monotonic() < deadline:
        event = client.receive(max(0, deadline - monotonic()))
        if event is None:
            break
        data = event.parameters
        if event.destination != UI or data["session_id"] != client.session_id or data["request_id"] != request_id:
            continue
        if event.source == SIMULATOR and event.operation in (STATE_SNAPSHOT, ACTION_OBSERVED):
            if event.operation == STATE_SNAPSHOT:
                snapshot = data
        elif event.source != SCENARIO_RUNNER or event.operation not in (SCENARIO_STATUS, TRIAL_RESULT):
            continue

        print(json.dumps({"mode": mode, "operation": event.operation, **data}, ensure_ascii=False))
        if event.operation == TRIAL_RESULT:
            verdict = data["passed"]
        elif event.operation == SCENARIO_STATUS:
            if not data["accepted"]:
                print(f"Шаг отклонён: {data['reason']}", file=sys.stderr)
                return None
            if snapshot is None or (snapshot["tick"], snapshot["revision"]) != (data["tick"], data["revision"]):
                print("Подтверждение шага получено без соответствующего снимка", file=sys.stderr)
                return None
            if data["finished"] and verdict is None:
                print("Отсутствует результат наблюдения", file=sys.stderr)
                return None
            return {**data, "passed": verdict}
    print(f"Истекло время ожидания шага: {request_id}", file=sys.stderr)
    return None


def run_scenarios(client, mode, selection):
    """Прогнать заданные сцены до вердикта, посылая ручные запросы там, где они требуются."""
    scenarios = load_shift()[1] if selection == "all" else (selection,)
    passed = True
    for scenario in scenarios:
        client.new_session()
        request_id = client.send(SCENARIO_START, scenario=scenario)
        status = _read_step(client, mode, request_id)
        while status is not None and not status["finished"]:
            operation = SCENARIO_MANUAL_WATER if status["manual_required"] else SCENARIO_STEP
            request_id = client.send(operation, tick=status["tick"] + 1)
            status = _read_step(client, mode, request_id)
        if status is None:
            return 1
        passed = passed and status["passed"]
    return 0 if passed else 1


def run_commands(client, path):
    """Прочитать список команд и выполнять их по очереди с ожиданием профильного ответа."""
    try:
        commands = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"Ошибка чтения команд: {error}", file=sys.stderr)
        return 1
    if not isinstance(commands, list) or not commands or any(
        not isinstance(command, dict) or command.get("operation") not in (*CONTROLLER_REQUESTS, ARCHIVE_LIST)
        for command in commands
    ):
        print("Ожидается непустой список операций профилей, ухода и архива", file=sys.stderr)
        return 1

    accepted = True
    for command in commands:
        operation = command["operation"]
        request_id = client.send(operation, **{key: value for key, value in command.items() if key != "operation"})
        answer = ARCHIVE_REPLY if operation == ARCHIVE_LIST else PRODUCT_REPLY
        sources = (ARCHIVE,) if operation == ARCHIVE_LIST else client.product_reply_sources
        deadline = monotonic() + 5
        while monotonic() < deadline:
            event = client.receive(max(0, deadline - monotonic()))
            if event is None:
                break
            data = event.parameters
            if event.destination != UI or data["session_id"] != client.session_id or data["request_id"] != request_id:
                continue
            print(json.dumps({"operation": event.operation, **data}, ensure_ascii=False))
            if event.source in sources and event.operation == answer:
                accepted = accepted and data.get("accepted", True)
                break
        else:
            event = None
        if event is None:
            print(f"Истекло время ожидания операции {operation}", file=sys.stderr)
            return 1
    return 0 if accepted else 1
