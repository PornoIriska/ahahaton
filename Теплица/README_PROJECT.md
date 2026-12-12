# Автономная смена — работа с проектом

[Как добавить свой компонент](#как-добавить-компонент)

## Запуск

Откройте терминал в папке с `main.py`. Нужен Python 3.11 или 3.12. Датчики и оборудование моделируются локально.

```bash
python --version
python tools/check_kit.py
python -m pip install -r requirements.txt
python main.py
```

`check_kit.py` проверяет состав и SHA-256 семи файлов `src/system`, сценарии и комплект материалов. Запускайте его после изменений. Команда `python main.py` открывает ранний прототип и в студенческой, и в организаторской поставке.

## Работа с пультом

Выберите справа **«Штатный полив»**. Прочитайте **«Цель»** и **«Условие успеха»**, затем нажмите **«Следующий такт»**. С первой порцией бак опустится с 5 до 3 л, а влажность грунта вырастет с 24 до 36 %. Струя появляется после подтверждения выдачи. После второго такта откройте **«Результат»** и **«Журнал событий»**.

| Управление | Действие |
| --- | --- |
| «Следующий такт» или стрелка вправо | Запрашивает одну модельную минуту. |
| «Автопрогон» / «Пауза» | Ускоряет прохождение последовательных тактов. На ручном такте требуется кнопка «Запросить полив». |
| «Повторить» или R | Перезапускает испытание с исходного состояния. Уже заработанные листки сохраняются. |
| «Новая смена» | Возвращает к исходной теплице, сбрасывает листки и журнал. |
| Пробел / F2 | Пробел запрашивает снимок. F2 посылает предусмотренный проверочный запрос и даёт в журнале `route_denied`. |
| Esc | Возвращает из формы к профилям, закрывает панель или, на основном экране, завершает приложение. |

### Профили и архив

Нажмите **«Теплица»**, чтобы вернуться к уходу. В панели **«Профили»** выберите профиль или нажмите **«Новый профиль»**. Укажите непустое уникальное имя, пороги и порядок шагов. Для климата используются два порога, причём порог выключения ниже порога включения. Кнопка **«К профилям»** закрывает форму, **«Удалить профиль»** удаляет выбранную запись.

Закройте панель и нажмите **«Запустить цикл»** или F3. Цикл использует копию выбранного профиля, сделанную при запуске. **«Ручной полив»** или F4 запрашивает одну штатную порцию. Откройте **«Архив»** или нажмите F5, затем выберите паспорт. В нём видны профиль, порядок и результаты шагов, расход и остаток воды. Штатный пропуск шага допускается, например если почва достаточно влажная. Профили и паспорта хранятся в памяти до закрытия приложения.

## Испытания

| Сценарий | Действие в окне | Что наблюдать |
| --- | --- | --- |
| `water` · Штатный полив | Два такта | Одна порция, остаток 3 л, влажность грунта 36 %. |
| `heat` · Перегрев | Пять тактов | Вентилятор включён при 29 и 27 °C, выключен при 25 °C. |
| `reserve` · Резерв воды | Один запрос полива | Выдано 0 л, осталось 2 л. Отказ с причиной `reserve`, вентиляция работает. |
| `sensor` · Отказ датчика | Три такта | Ранний прототип ошибочно поливает на первом такте при возрасте пробы 3 минуты. По условию успеха должно остаться 9 л до свежей пробы, после которой на третьем такте выдаются 2 л. |
| `manual_stale` · Старая проба | Один запрос полива | Ранний прототип расходует 2 л и оставляет 6 л. Условие успеха — выдать 0 л и сохранить 8 л. |
| `repeat_sample` · Вторая порция | Два запроса полива. Второй отправьте после окончания первой струи. | Первая порция оставляет 6 л. Ранний прототип повторно использует ту же пробу и оставляет 4 л. Условие успеха — одна порция за сцену и остаток 6 л. |

### Проверки без окна

```bash
python main.py --headless
python main.py --headless --scenario water
python main.py --headless --scenario sensor
python main.py --headless --scenario manual_stale
python main.py --headless --scenario repeat_sample
python main.py --headless --scenario all
python main.py --headless --commands examples/starter_shift.json
```

Первая команда проверяет снимок и отклонение неразрешённого маршрута. В выводе сценария события идут отдельными строками JSON. Смотрите `passed`, `facts` и `mismatches` в `trial_result`. В раннем прототипе `sensor`, `manual_stale` и `repeat_sample` дают `passed: false` и код выхода 1. Общий прогон выполняет все шесть испытаний и тоже возвращает 1.

Пример с командами добавляет профиль «Вечерний уход», сначала проверяет полив, затем климат, получает из архива один паспорт с расходом 2 л и остатком 3 л и удаляет профиль. В файле используется массив объектов JSON. Для `profile_add` нужны `name`, `ordered_steps`, `dry_below_pct`, `fan_on_c` и `fan_off_c`. Шаги — `climate` и `irrigation`. Для `profile_remove` и `cycle_start` передаётся `name`, для `irrigation_request` — `litres`. `profile_list` и `archive_list` запрашивают соответствующие списки. [Пример файла команд](examples/starter_shift.json)

## Структура проекта

| Путь | Ответственность |
| --- | --- |
| [main.py](main.py), [common/assembly.py](src/greenhouse/common/assembly.py) | Выбор режима, запуск процессов и очередей. Окно Pygame работает в главном потоке. |
| [src/system](src/system), [src/misc](src/misc) | Системные события, очереди, контейнер процессов и исходная конфигурация. |
| [src/greenhouse/common](src/greenhouse/common) | Прикладной монитор и контракты событий, симулятор, физическая модель, профили, план ухода и архив. |
| [src/greenhouse/starter](src/greenhouse/starter) | Ранний контроллер, подключение архива и маршруты раннего прототипа. |
| [src/greenhouse/scenarios](src/greenhouse/scenarios), [fixtures/shift.json](fixtures/shift.json) | Ведущий испытаний и входные данные. В такте `do` задаёт действие, `sensor_updates` — доступность измерений, `expect` — проверяемые факты. |
| [src/greenhouse/ui](src/greenhouse/ui) | Окно, камера, журнал, панели и безоконный драйвер. Оба интерфейса используют роль `ui`. |
| [student/templates](student/templates), [docs/DOMAIN.md](docs/DOMAIN.md) | Шаблоны для сдачи и правила модели. |

### Как проследить первый полив

Каждое сообщение — `Event(source, destination, operation, parameters)`. Монитор сверяет тройку «отправитель, получатель, операция». Прикладной получатель проверяет параметры запроса и текущее состояние.

1. `UiClient.send` кладёт запрос такта в очередь монитора. `ScenarioRunner._send_step` читает условия соответствующего такта и отправляет их симулятору. [Клиент](src/greenhouse/ui/client.py), [ведущий](src/greenhouse/scenarios/runner.py)
2. `Simulator._begin_care` применяет условия такта, а `StarterController._plan` строит план по пробам. `World.water_dose` проверяет резерв и меняет остаток воды и влажность. [Симулятор](src/greenhouse/common/simulator.py), [контроллер](src/greenhouse/starter/controller.py), [модель](src/greenhouse/common/world.py)
3. `ScenarioRunner._finish_request` сверяет факты и снимок с ожиданиями. `CameraView` запускает струю после `action_observed` с подтверждённой дозой. [Ведущий](src/greenhouse/scenarios/runner.py), [состояние камеры](src/greenhouse/ui/camera_view.py)

В журнале и безоконном выводе связывайте события по `request_id` в пределах одного `session_id`. В `action_observed` сравните `actual_litres`, `before.water_l`, `after.water_l` и `reason`. В `state_snapshot` найдите текущий `tick`, `revision` и `measurements`. Возраст пробы вычисляется как `tick - measured_tick`. Поле влажности в снимке относится к грунту, а карточка влажности показывает последнее измерение. Поэтому грунт в кадре может потемнеть раньше, чем обновится карточка.

## Как добавить компонент

Добавим процесс, который по номеру смены возвращает подпись «Смена 7». Он пригодится как пример отдельного процесса с одним входом и одним ответом. Выполните шаги в копии распакованного комплекта. Для этой проверки достаточно Python, окно и Pygame не нужны.

### 1. Опишите сообщения и данные

Выберите уникальное имя очереди `shift_label`. Компонент принимает номер от 1 до 999 и возвращает готовую строку. Во всех событиях сохраняются `session_id`, `request_id` и `tick`. Эти поля позволяют связать ответ с исходной командой.

| Отправитель → получатель | Операция | Прикладные поля |
| --- | --- | --- |
| `ui` → `shift_label` | `shift_label_request` | `shift_number` — целое число |
| `shift_label` → `ui` | `shift_label_reply` | При успехе `accepted: true` и `label`. При ошибке `accepted: false` и `reason: "invalid_shift_number"`. |

Добавьте имена в [`src/greenhouse/common/protocol.py`](src/greenhouse/common/protocol.py).

```python
SHIFT_LABEL = "shift_label"
SHIFT_LABEL_REQUEST = "shift_label_request"
SHIFT_LABEL_REPLY = "shift_label_reply"
```

### 2. Напишите обработчик

Создайте файл `src/greenhouse/starter/shift_label.py`. Базовый класс `EventProcess` уже читает входящие события, проверяет общие поля и обрабатывает штатную остановку. Обработчик проверяет параметры своей операции и отправляет ответ через `emit`. Метод `request_fields` копирует поля запроса в ответ.

```python
from ..common.event_process import EventProcess
from ..common.protocol import SHIFT_LABEL, SHIFT_LABEL_REPLY, SHIFT_LABEL_REQUEST, UI, request_fields


class ShiftLabel(EventProcess):
    def __init__(self, queues_dir, log_level):
        super().__init__("[СМЕНА]", queues_dir, SHIFT_LABEL, SHIFT_LABEL, log_level)

    def handle(self, event):
        """Проверить номер смены и вернуть подпись или причину отказа."""
        if event.operation != SHIFT_LABEL_REQUEST:
            return

        data = event.parameters
        number = data.get("shift_number")
        reply = request_fields(data)
        if type(number) is int and 1 <= number <= 999:
            reply.update(accepted=True, label=f"Смена {number}")
        else:
            reply.update(accepted=False, reason="invalid_shift_number")
        self.emit(UI, SHIFT_LABEL_REPLY, reply)
```

Вызов `super().__init__` регистрирует входную очередь и задаёт имя отправителя. Здесь оба имени совпадают. Оставляйте класс на уровне модуля, чтобы дочерний процесс мог импортировать его при запуске с `spawn`. Если компоненту нужна изменяемая коллекция, создайте её в его `run()` перед вызовом `super().run()`. Всё прикладное общение ведите через `Event` и монитор. Для изменений воды, грунта и оборудования используйте запрос к симулятору.

### 3. Подключите процесс и разрешите оба направления

В [`src/greenhouse/starter/assembly.py`](src/greenhouse/starter/assembly.py) добавьте импорты.

```python
from ..common.protocol import SHIFT_LABEL, SHIFT_LABEL_REPLY, SHIFT_LABEL_REQUEST
from .shift_label import ShiftLabel
```

Внутри `build_starter`, перед `return components, policies`, добавьте процесс и два правила. Контейнер запустит процесс вместе с остальными после регистрации очередей и штатно остановит его при закрытии.

```python
    components.append(ShiftLabel(queues, log_level))
    policies.extend([
        SecurityPolicy(UI, SHIFT_LABEL, SHIFT_LABEL_REQUEST),
        SecurityPolicy(SHIFT_LABEL, UI, SHIFT_LABEL_REPLY),
    ])
```

В [`src/greenhouse/ui/client.py`](src/greenhouse/ui/client.py) добавьте `from ..common.protocol import SHIFT_LABEL, SHIFT_LABEL_REQUEST` и следующую строку в словарь `DESTINATIONS`.

```python
    SHIFT_LABEL_REQUEST: SHIFT_LABEL,
```

`DESTINATIONS` определяет адрес запроса. Монитор отдельно решает, разрешена ли доставка. Например, запрос может дойти до компонента, а ответ будет отклонён, если забыть второе правило.

### 4. Проверьте процесс без окна

Создайте временный файл `check_shift_label.py` рядом с `main.py`. Скрипт запускает обычную студенческую сборку, а запросы отправляет через тот же клиент, который использует пульт.

```python
import multiprocessing
import sys

from src.greenhouse.common.assembly import open_assembly
from src.greenhouse.common.protocol import DIAGNOSTIC, MONITOR, SHIFT_LABEL, SHIFT_LABEL_REPLY, SHIFT_LABEL_REQUEST


def ask(client, number):
    """Отправить запрос и дождаться связанного ответа."""
    request_id = client.send(SHIFT_LABEL_REQUEST, tick=3, shift_number=number)
    event = client.receive(timeout=5)
    if event is None:
        raise TimeoutError("Нет ответа. Проверьте адрес, регистрацию и политику.")
    assert event.parameters["session_id"] == client.session_id
    assert event.parameters["request_id"] == request_id
    assert event.parameters["tick"] == 3
    return event


if __name__ == "__main__":
    multiprocessing.freeze_support()
    multiprocessing.set_start_method("spawn")
    with open_assembly("starter") as client:
        result = ask(client, 7)
        if sys.argv[1:] == ["--expect-denied"]:
            assert (result.source, result.operation) == (MONITOR, DIAGNOSTIC)
            assert result.parameters["route"] == {
                "source": "ui", "destination": SHIFT_LABEL, "operation": SHIFT_LABEL_REQUEST,
            }
            assert result.parameters["reason"] == "route_denied"
            print("Монитор отклонил запрос")
        else:
            assert (result.source, result.operation) == (SHIFT_LABEL, SHIFT_LABEL_REPLY)
            assert result.parameters["accepted"] and result.parameters["label"] == "Смена 7"
            invalid = ask(client, "7")
            assert (invalid.source, invalid.operation) == (SHIFT_LABEL, SHIFT_LABEL_REPLY)
            assert not invalid.parameters["accepted"]
            assert invalid.parameters["reason"] == "invalid_shift_number"
            print("Подпись получена, неверный номер отклонён")
```

1. Запустите `python -X utf8 check_shift_label.py`. Должна появиться строка «Подпись получена, неверный номер отклонён». Оба запроса разрешены политикой, но второй отклоняет прикладной обработчик.
2. Временно уберите только правило `SecurityPolicy(UI, SHIFT_LABEL, SHIFT_LABEL_REQUEST)`. Запустите `python -X utf8 check_shift_label.py --expect-denied`. Строка «Монитор отклонил запрос» подтверждает отказ до доставки компоненту. Верните правило и ещё раз запустите первую команду.
3. Выполните `python tools/check_kit.py` и `python main.py --headless --scenario water`. Проверка комплекта подтвердит исходные системные файлы. Штатный полив должен по-прежнему завершиться успешно.

Для подключения к окну отправляйте операцию из действия пульта через `WindowSession.request`. В `WindowSession.receive` обработайте ответ после сверки сеанса, идентификатора запроса, отправителя и операции. Отображайте полученный результат в состоянии пульта. Если реальная операция меняет прикладное состояние, продумайте повторную доставку: храните результат по паре `session_id` и `request_id`, чтобы повтор не выполнил действие снова. [Код пульта](src/greenhouse/ui/window_state.py)
