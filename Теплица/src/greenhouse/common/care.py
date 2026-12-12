"""Правила составления плана на один модельный такт."""

from math import isfinite


def valid_number(value):
    return type(value) is int or (type(value) is float and isfinite(value))


def fresh(measurement, tick, profile):
    """Проверить значение и возраст пробы с учётом допустимого интервала профиля."""
    if measurement is None or type(measurement.measured_tick) is not int:
        return False
    age = tick - measurement.measured_tick
    return valid_number(measurement.value) and 0 <= age <= profile["max_sample_age_ticks"]


def soil_readiness(measurement, tick, profile):
    """Вернуть причину отказа, если проба отсутствует, устарела или вне диапазона влажности."""
    if not fresh(measurement, tick, profile) or not 0 <= measurement.value <= 100:
        return "stale"
    return None


def plan_water(measurement, tick, profile, last_dose_tick, manual_litres, auto_water, check_soil):
    """Вернуть объём и причину отказа либо None, если запроса на порцию нет."""
    if manual_litres is None and not auto_water:
        return None

    reason = check_soil(measurement, tick, profile)
    if manual_litres is not None:
        return manual_litres, reason
    dose = profile["dose_l"]
    if reason is not None:
        return dose, reason
    if measurement.value >= profile["dry_below_pct"]:
        return None
    # Проба снята до исполнения плана, поэтому даже проба с такта полива уже использована.
    if last_dose_tick is not None and measurement.measured_tick <= last_dose_tick:
        return None
    return dose, None


def plan_fan(measurement, tick, profile, running):
    """Выбрать состояние вентилятора с учётом двух температурных порогов."""
    if not fresh(measurement, tick, profile):
        return running
    if measurement.value >= profile["fan_on_c"]:
        return True
    if measurement.value <= profile["fan_off_c"]:
        return False
    return running


def care_plan(
    profile, measurements, tick, fan_on, last_dose_tick, manual_litres, auto_water,
    check_soil=soil_readiness,
):
    """Составить команды по порядку профиля. Этот расчёт не меняет оборудование."""
    plan = []
    for step in profile["ordered_steps"]:
        if step == "climate":
            sample = measurements.get("temperature")
            if not fresh(sample, tick, profile):
                plan.append({"step": step, "refusal": "stale_temperature"})
                continue
            target = plan_fan(sample, tick, profile, fan_on)
            plan.append({"step": step, "fan_on": target})
        elif step == "irrigation":
            water = plan_water(
                measurements.get("soil"), tick, profile, last_dose_tick,
                manual_litres, auto_water, check_soil,
            )
            if water is None:
                plan.append({"step": step, "skip": "watering_not_needed"})
            else:
                litres, reason = water
                plan.append({"step": step, "litres": litres, "refusal": reason})
    return plan
