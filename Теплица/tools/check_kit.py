"""Проверка исходных системных файлов и материалов комплекта."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_json(relative_path):
    return json.loads((ROOT / relative_path).read_text(encoding="utf-8"))


def require(condition, problem):
    if not condition:
        raise SystemExit(f"Ошибка комплекта: {problem}")


def check_system():
    """Сверить состав и SHA-256 файлов исходного системного слоя."""
    folder = ROOT / "src/system"
    expected = read_json("reference/system_sha256.json")
    # Python может создать служебный кэш при локальном запуске.
    actual = {
        path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in folder.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }
    for name in sorted(expected.keys() | actual.keys()):
        require(actual.get(name) == expected.get(name), f"src/system/{name}: состав или SHA-256 отличается")
    print(f"src/system: состав и SHA-256 совпадают ({len(expected)} файлов)")


def check_inputs():
    """Проверить набор испытаний, начальные условия и последовательность тактов."""
    spec = read_json("fixtures/shift.json")
    trials = spec["trials"]
    ids = [trial["id"] for trial in trials]
    require(ids == ["water", "heat", "reserve", "sensor", "manual_stale", "repeat_sample"], "набор испытаний")
    capacity = spec["profile"]["capacity_l"]
    for trial in trials:
        name = trial["id"]
        initial = trial["initial"]
        require(trial["label"] and trial["goal"], f"{name}: название или цель")
        require(0 <= initial["water_l"] <= capacity, f"{name}: начальный запас")
        require(0 <= initial["soil_pct"] <= 100, f"{name}: начальная влажность")
        steps = trial["steps"]
        require(bool(steps), f"{name}: пустой сценарий")
        for tick, step in enumerate(steps, start=1):
            require(step["tick"] == tick and step["expect"], f"{name}: такт {tick}")
            require(step["do"] in ("advance", "manual_water"), f"{name}: действие такта {tick}")
            require(step["do"] != "manual_water" or type(step.get("litres")) in (int, float),
                    f"{name}: размер порции на такте {tick}")
            require(all(channel in ("soil", "temperature") and type(enabled) is bool
                        for channel, enabled in step.get("sensor_updates", {}).items()),
                    f"{name}: датчики на такте {tick}")
    print(f"Испытания: {len(trials)}, такты и начальные условия корректны")


def release_edition():
    """Отличить исходный проект от двух типов распакованных поставок."""
    if not (ROOT / "RELEASE.json").is_file():
        return "development"
    release = read_json("RELEASE.json")
    require(release.get("format_version") == 1, "неизвестный формат RELEASE.json")
    edition = release.get("edition")
    require(edition in ("student", "organizer"), "неизвестная редакция в RELEASE.json")
    return edition


def check_documents():
    """Проверить наличие материалов, необходимых каждой редакции комплекта."""
    edition = release_edition()
    required = [
        "README.md", "README_PROJECT.md", "main.py", "requirements.txt", "docs/DOMAIN.md",
        "student/templates/DESIGN.md", "student/templates/ANALYSIS.md", "student/templates/DEMO.md",
        "src/misc/config.py", "examples/starter_shift.json",
    ]
    if edition != "student":
        required += [
            "README_TASK.md", "PROGRESS.md", "docs/ROADMAP.md", "docs/ARCHITECTURE.md", "docs/PYGAME_CAMERA.md",
            "docs/TRACEABILITY.md", "docs/ACCEPTANCE.md", "reference/original_lab.pdf",
            "reference/interface_mockup.png",
            "reference/factory_source/main.py", "reference/factory_source/src/factory/factory.py",
        ]
    if edition == "organizer":
        required += [
            "reference/CONTROL_SOLUTION.md", "reference/ACCEPTANCE_REPORT.md",
            "src/greenhouse/reference/assembly.py", "tests/test_reference.py",
        ]
    for name in required:
        path = ROOT / name
        require(path.is_file() and path.stat().st_size > 0, f"отсутствует или пуст {name}")
    print("Задание, материалы и шаблоны на месте")


if __name__ == "__main__":
    check_system()
    check_inputs()
    check_documents()
