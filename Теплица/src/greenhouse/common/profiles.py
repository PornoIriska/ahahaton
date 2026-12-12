from copy import deepcopy

from .care import valid_number
from .protocol import PROFILE_REMOVE


class ProfileBook:
    def __init__(self, base):
        self.base = base
        economical = {**base, "name": "Экономный", "dry_below_pct": 25}
        self._profiles = {profile["name"]: profile for profile in (base, economical)}

    def list(self):
        return list(self._profiles.values())

    def select(self, name):
        """Вернуть независимую копию профиля, чтобы изменение реестра не затронуло начатый цикл."""
        profile = self._profiles.get(name) if isinstance(name, str) else None
        return deepcopy(profile)

    def modify(self, operation, data):
        """Нормализовать имя, выполнить добавление или удаление и вернуть причину отказа."""
        supplied_name = data.get("name")
        name = supplied_name.strip() if isinstance(supplied_name, str) else ""
        if not name:
            return name, "invalid_name"
        if operation == PROFILE_REMOVE:
            return name, "unknown_profile" if self._profiles.pop(name, None) is None else None
        if name in self._profiles:
            return name, "duplicate_profile"
        return name, self._add(name, data)

    def _add(self, name, data):
        """Проверить порядок шагов и пороги, затем сохранить профиль на основе общих параметров."""
        steps = data.get("ordered_steps")
        if (not isinstance(steps, list) or not steps or any(step not in ("climate", "irrigation") for step in steps)
                or len(set(steps)) != len(steps)):
            return "invalid_steps"
        dry, off, on = (data.get(field) for field in ("dry_below_pct", "fan_off_c", "fan_on_c"))
        if not all(map(valid_number, (dry, off, on))) or not 0 <= dry <= 100 or off >= on:
            return "invalid_thresholds"
        self._profiles[name] = {
            **self.base, "name": name, "ordered_steps": steps.copy(), "dry_below_pct": dry,
            "fan_off_c": off, "fan_on_c": on,
        }
        return None
