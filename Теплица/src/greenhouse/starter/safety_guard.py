from ..common.event_process import EventProcess
from ..common.protocol import SAFETY_GUARD, VALIDATE_REQUEST, VALIDATE_REPLY, CONTROLLER, request_fields

class SafetyGuard(EventProcess):
    def __init__(self, queues_dir, log_level):
        super().__init__("[БЕЗОПАСНОСТЬ]", queues_dir, SAFETY_GUARD, SAFETY_GUARD, log_level)

    def handle(self, event):
        if event.operation != VALIDATE_REQUEST:
            return

        data = event.parameters
        reply = request_fields(data)

        tick = data.get("tick", 0)
        measurements = data.get("measurements", {})
        last_dose_tick = data.get("last_dose_tick")
        water_l = data.get("water_l", 0)
        profile = data.get("profile", {})
        manual_litres = data.get("manual_litres")
        auto_water = data.get("auto_water", False)

        soil = measurements.get("soil")
        max_age = profile.get("max_sample_age_ticks", 2)

        reason = None

        # ЦБ1: Проверка свежести пробы
        if soil is None:
            reason = "stale"
        else:
            measured_tick = soil.get("measured_tick")
            age = tick - measured_tick
            if age < 0 or age > max_age:
                reason = "stale"

        # ЦБ2 и ЦБ3: Проверка резерва и повторного использования
        if reason is None:
            should_water = False
            requested_litres = 0
            
            if manual_litres is not None:
                should_water = True
                requested_litres = manual_litres
            elif auto_water:
                if soil.get("value", 100) < profile.get("dry_below_pct", 30):
                    should_water = True
                    requested_litres = profile.get("dose_l", 2)

            if should_water:
                measured_tick = soil.get("measured_tick")
                if last_dose_tick is not None and measured_tick <= last_dose_tick:
                    reason = "sample_already_used"
                elif water_l - requested_litres < profile.get("reserve_l", 1):
                    reason = "reserve"

        if reason:
            reply.update(allowed=False, reason=reason)
        else:
            reply.update(allowed=True)

        self.emit(CONTROLLER, VALIDATE_REPLY, reply)