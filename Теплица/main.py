"""Выбор режима запуска. Окно Pygame открывается только в оконном режиме."""

import argparse
import multiprocessing
from pathlib import Path

from src.greenhouse.common.assembly import open_assembly


def main(argv=None):
    """Разобрать аргументы и запустить выбранную сборку с оконным или безоконным клиентом."""
    parser = argparse.ArgumentParser(description="Стенд «Автономная смена»")
    reference = Path(__file__).resolve().parent / "src/greenhouse/reference/assembly.py"
    modes = ("starter", "reference") if reference.is_file() else ("starter",)
    parser.add_argument("--mode", choices=modes, default="starter")
    parser.add_argument("--headless", action="store_true", help="проверить обмен без окна")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--scenario", help="открыть сцену или прогнать all в безоконном режиме")
    actions.add_argument("--commands", type=Path, help="выполнить операции профилей и ухода из файла JSON")
    args = parser.parse_args(argv)
    if (args.scenario == "all" or args.commands) and not args.headless:
        parser.error("--scenario all и --commands требуют --headless")
    if args.headless:
        from src.greenhouse.ui.headless import run_commands, run_headless, run_scenarios

        with open_assembly(args.mode) as client:
            if args.scenario:
                return run_scenarios(client, args.mode, args.scenario)
            if args.commands:
                return run_commands(client, args.commands)
            return run_headless(client, args.mode)

    from src.greenhouse.ui.pygame_app import run_window
    from src.greenhouse.ui.window_state import SCENES
    if args.scenario is not None and args.scenario not in SCENES:
        parser.error("неизвестная сцена")
    with open_assembly(args.mode) as client:
        return run_window(client, args.mode, args.scenario)


if __name__ == "__main__":
    # При spawn дочерний процесс импортирует модули. Этот блок запускает только родитель.
    multiprocessing.freeze_support()
    multiprocessing.set_start_method("spawn")
    raise SystemExit(main())
