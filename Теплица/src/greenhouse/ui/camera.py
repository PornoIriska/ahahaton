from math import cos, hypot, sin

import pygame

from .camera_view import DOSE_SECONDS
from .scene_art import BEDS, SCENE_SIZE, bed_point, draw_beds, greenhouse_background, mix

TANK_LIQUID = pygame.Rect(29, 82, 46, 58)
MANIFOLD_Y = 122
SPRINKLER_DEPTHS = (.09, .40, .71)
SPRINKLER_ACROSS = .39
DROP_FLIGHT = .22
PIPE_DARK = (30, 68, 74)
PIPE_BLUE = (69, 127, 143)
PIPE_LIGHT = (122, 182, 181)
WATER = (139, 227, 234)
WATER_LIGHT = (187, 243, 241)
PIPE = (
    (62, 144), (62, 163), (103, 163), (108, 145), (120, MANIFOLD_Y),
    (bed_point(BEDS[-1], 0, SPRINKLER_ACROSS)[0], MANIFOLD_Y),
)
PUMP = (84, 163)
FAN = (326, 84)
THERMOMETER = pygame.Rect(364, 81, 5, 37)
INK = (27, 55, 43)
AMBER = (255, 216, 127)


class CameraRenderer:
    def __init__(self):
        self.background = greenhouse_background()
        self.frame = pygame.Surface(SCENE_SIZE)
        self.fonts = {}

    def draw_camera(self, surface, view, animation_time):
        """Наложить на статический фон оборудование, эффекты и показания из состояния камеры."""
        self.frame.blit(self.background, (0, 0))
        data = view.snapshot
        if data is not None:
            draw_beds(self.frame, data["soil_pct"])
            dose = view.dose_phase(animation_time)
            alert = view.reserve_visible(animation_time)
            _draw_tank(self.frame, view.water_level(animation_time), data["capacity_l"], data["reserve_l"], alert)
            _draw_pump(self.frame, dose, data["pump_on"])
            _draw_sprinklers(self.frame, dose)
            _draw_fan(self.frame, view.fan_angle(animation_time), data["fan_on"], animation_time)
            _draw_thermometer(self.frame, data["temp_c"], data["fan_on_c"])
            _draw_sensor(self.frame, view.soil_stale())

        pygame.transform.scale(self.frame, surface.get_size(), surface)
        self._tag(surface, "Секция рассады", (7, 7))
        if data is None:
            self._tag(surface, "Ожидание снимка", (132, 107))
        else:
            refusal = view.visible_refusal(animation_time)
            if refusal == "reserve":
                self._tag(surface, "Полив отклонён · резерв", (12, 187), alert="reserve")
            elif refusal == "sample_already_used":
                self._tag(surface, "Полив отклонён · проба уже использована", (12, 187), alert="stop")
            if view.soil_stale():
                self._tag(surface, "Нет свежих данных", (217, 176), alert="clock")

    def _tag(self, surface, text, position, *, alert=None):
        """Подобрать шрифт по масштабу и показать подпись с предупреждением при необходимости."""
        scale = surface.get_width() / SCENE_SIZE[0]
        size = max(8, round(11 * scale))
        if size not in self.fonts:
            self.fonts[size] = pygame.font.SysFont("tahoma,dejavusans,liberationsans", size, bold=True)
        font = self.fonts[size]
        text_image = font.render(text, True, INK if alert else (250, 244, 221))
        x, y = (round(value * scale) for value in position)
        padding = round(4 * scale)
        icon_width = round(13 * scale) if alert else 0
        badge = pygame.Rect(x, y, text_image.get_width() + padding * 2 + icon_width, text_image.get_height() + padding * 2)
        pygame.draw.rect(surface, AMBER if alert else INK, badge, border_radius=round(4 * scale))
        if alert:
            radius = max(3, round(4 * scale))
            center = (x + padding + radius + 1, badge.centery)
            pygame.draw.circle(surface, INK, center, radius, max(1, round(scale)))
            if alert == "clock":
                pygame.draw.lines(surface, INK, False, ((center[0], center[1] - radius + 2), center,
                                                       (center[0] + radius - 2, center[1])), max(1, round(scale)))
            else:
                pygame.draw.line(surface, INK, (center[0] - radius + 1, center[1] + radius - 1),
                                 (center[0] + radius - 1, center[1] - radius + 1), max(1, round(scale)))
        surface.blit(text_image, (x + padding + icon_width, y + padding))


def _draw_tank(surface, litres, capacity, reserve, alert):
    """Нарисовать уровень воды, шкалу и отметку резерва с подсветкой отказа."""
    body = pygame.Rect(23, 72, 58, 74)
    pygame.draw.rect(surface, (36, 63, 65), body, border_radius=9)
    pygame.draw.rect(surface, (107, 150, 151), body.inflate(-4, -4), border_radius=8)
    pygame.draw.rect(surface, (163, 198, 184), TANK_LIQUID, border_radius=2)
    pygame.draw.rect(surface, (95, 145, 147), (62, 84, 11, 53))
    pygame.draw.rect(surface, (62, 92, 87), (41, 68, 24, 7), border_radius=2)
    pygame.draw.line(surface, (155, 181, 157), (44, 69), (62, 69))
    pygame.draw.rect(surface, (43, 79, 79), (25, 137, 54, 7), border_radius=3)
    pygame.draw.line(surface, (167, 192, 165), (30, 142), (74, 142))

    height = round(TANK_LIQUID.height * max(0, min(1, litres / capacity)))
    if height:
        liquid = pygame.Rect(TANK_LIQUID.x, TANK_LIQUID.bottom - height, TANK_LIQUID.width, height)
        pygame.draw.rect(surface, (26, 132, 169), liquid)
        pygame.draw.rect(surface, (32, 156, 183), (32, liquid.top, 26, height))
        pygame.draw.line(surface, (121, 221, 220), liquid.topleft, (liquid.right - 1, liquid.top))
        if height > 7:
            for x, y in ((42, 5), (55, 7), (47, 10), (65, 5), (54, 15)):
                if y < height:
                    pygame.draw.line(surface, (74, 178, 195), (x, liquid.top + y), (x + 2, liquid.top + y))
    pygame.draw.line(surface, (208, 227, 199), (32, 86), (32, 134), 2)
    for index in range(1, 5):
        y = TANK_LIQUID.bottom - round(index * TANK_LIQUID.height / 5)
        pygame.draw.line(surface, (49, 94, 100), (70, y), (75, y))
    mark_y = TANK_LIQUID.bottom - round(TANK_LIQUID.height * reserve / capacity)
    pygame.draw.line(surface, (244, 165, 68) if alert else (102, 69, 39), (75, mark_y), (83, mark_y), 3)
    pygame.draw.line(surface, (255, 235, 157) if alert else (220, 167, 90), (76, mark_y), (82, mark_y))


def _draw_pump(surface, dose, running):
    """Нарисовать насос и подводящую трубу, подсветив активный импульс."""
    pygame.draw.lines(surface, PIPE_DARK, False, PIPE, 7)
    pygame.draw.lines(surface, PIPE_BLUE, False, PIPE, 4)
    pygame.draw.lines(surface, PIPE_LIGHT, False, PIPE, 1)
    pygame.draw.rect(surface, (39, 63, 60), (68, 169, 31, 4), border_radius=1)
    pygame.draw.rect(surface, (31, 59, 65), (72, 154, 22, 17), border_radius=4)
    pygame.draw.rect(surface, (69, 129, 142), (73, 156, 19, 11), border_radius=3)
    for x in (80, 83, 86):
        pygame.draw.line(surface, (44, 93, 109), (x, 156), (x, 166))
    active = dose is not None or running
    pygame.draw.circle(surface, (222, 247, 159) if active else (92, 113, 95), (76, 160), 2)
    if dose is None:
        return

    angle = dose * 31
    pygame.draw.line(surface, (159, 239, 219), PUMP, (PUMP[0] + round(4 * cos(angle)), PUMP[1] + round(4 * sin(angle))), 2)
    segments = [(a, b, hypot(b[0] - a[0], b[1] - a[1])) for a, b in zip(PIPE, PIPE[1:])]
    length = sum(segment[2] for segment in segments)
    for index in range(4):
        distance = ((dose * 1.8 + index / 4) % 1) * length
        for a, b, span in segments:
            if distance < span:
                pygame.draw.circle(surface, (150, 240, 239), mix(a, b, distance / span), 2)
                break
            distance -= span


def _draw_sprinklers(surface, dose):
    """Разместить разводку и разбрызгиватели по перспективе грядок."""
    for bed in BEDS:
        heads = [bed_point(bed, depth, SPRINKLER_ACROSS) for depth in SPRINKLER_DEPTHS]
        manifold = (bed_point(bed, 0, SPRINKLER_ACROSS)[0], MANIFOLD_Y)
        branch = (manifold, *heads)
        pygame.draw.lines(surface, PIPE_DARK, False, branch, 3)
        pygame.draw.lines(surface, PIPE_LIGHT, False, branch)

        for depth, (x, y) in zip(SPRINKLER_DEPTHS, heads, strict=True):
            nozzle = (x, y - 6)
            pygame.draw.line(surface, PIPE_DARK, (x, y), nozzle, 3)
            pygame.draw.rect(surface, PIPE_BLUE, (x - 3, y - 7, 7, 3))
            pygame.draw.line(surface, PIPE_LIGHT, (x - 2, y - 7), (x + 2, y - 7))
            if dose is not None:
                _draw_spray(surface, bed, depth, nozzle, dose)


def _spray_point(nozzle, landing, height, progress):
    x, y = mix(nozzle, landing, progress)
    return x, y - round(4 * height * progress * (1 - progress))


def _draw_spray(surface, bed, depth, nozzle, dose):
    """Рассчитать положения капель по дугам от разбрызгивателя к грунту."""
    # Каждый разбрызгиватель покрывает свою полосу, от левого края до правого.
    height = 7 + round(9 * depth)
    elapsed = dose / DROP_FLIGHT
    for jet, across in enumerate((.09, .27, .49, .70, .91)):
        landing = bed_point(bed, depth + (.25 if jet % 2 == 0 else .19), across)
        for drop in range(3):
            progress = (elapsed + jet * .16 + drop / 3 + depth) % 1
            launch = dose - progress * DROP_FLIGHT
            # Последняя капля успевает долететь до земли к концу анимации.
            if not 0 <= launch <= DOSE_SECONDS - DROP_FLIGHT:
                continue

            tail = _spray_point(nozzle, landing, height, max(0, progress - .09))
            tip = _spray_point(nozzle, landing, height, progress)
            pygame.draw.line(surface, WATER, tail, tip, 2 if depth > .5 else 1)
            surface.set_at(tip, WATER_LIGHT)
            if progress > .9:
                x, y = landing
                pygame.draw.line(surface, WATER_LIGHT, (x - 3, y - 2), (x - 1, y))
                pygame.draw.line(surface, WATER, (x + 1, y), (x + 3, y - 2))


def _draw_fan(surface, phase, running, now):
    """Повернуть лопасти на текущую фазу и показать поток воздуха при работе."""
    x, y = FAN
    pygame.draw.rect(surface, (44, 60, 50), (302, 59, 48, 50), border_radius=3)
    pygame.draw.rect(surface, (174, 159, 120), (303, 60, 44, 46), border_radius=3)
    pygame.draw.rect(surface, (117, 124, 100), (306, 63, 39, 41), border_radius=3)
    pygame.draw.circle(surface, (30, 48, 52), FAN, 17)
    pygame.draw.circle(surface, (74, 91, 83), FAN, 17, 1)
    for corner in ((306, 64), (343, 64), (306, 103), (343, 103)):
        pygame.draw.circle(surface, (64, 71, 56), corner, 2)
    for blade in range(4):
        angle = phase + blade * 1.570796
        tangent, normal = (cos(angle), sin(angle)), (-sin(angle), cos(angle))
        points = [(x + round(r * tangent[0] + w * normal[0]), y + round(r * tangent[1] + w * normal[1]))
                  for r, w in ((3, -2), (10, -6), (16, -3), (14, 4), (6, 4))]
        pygame.draw.polygon(surface, (146, 164, 155), points)
        pygame.draw.line(surface, (203, 210, 179), points[1], points[2])
    pygame.draw.circle(surface, (207, 200, 158), FAN, 4)
    pygame.draw.circle(surface, (73, 84, 69), FAN, 2)
    if running:
        shift = round(sin(now * 7) * 3)
        for offset in (0, 10):
            pygame.draw.lines(surface, (212, 234, 209), False, ((308, 77 + offset), (298, 79 + offset),
                             (289 + shift, 81 + offset), (279 + shift, 79 + offset)), 2)


def _draw_thermometer(surface, temperature, hot_threshold):
    """Отобразить температуру высотой столбика и подсветить перегрев."""
    pygame.draw.rect(surface, (69, 73, 52), (356, 72, 20, 56), border_radius=3)
    pygame.draw.rect(surface, (241, 219, 160), (357, 73, 18, 53), border_radius=3)
    pygame.draw.rect(surface, (252, 242, 198), THERMOMETER, border_radius=2)
    for y in range(82, 118, 6):
        pygame.draw.line(surface, (97, 95, 66), (370, y), (373, y))
    heat = max(0, min(1, (temperature - 10) / 30))
    fill = round(heat * THERMOMETER.height)
    if fill:
        pygame.draw.rect(surface, (194, 75, 51), (365, THERMOMETER.bottom - fill, 3, fill))
    pygame.draw.circle(surface, (194, 75, 51), (366, 120), 4)
    if temperature >= hot_threshold:
        pygame.draw.circle(surface, (240, 162, 53), (365, 66), 3)
        for a, b in (((365, 60), (365, 62)), ((359, 66), (361, 66)), ((369, 66), (371, 66))):
            pygame.draw.line(surface, (255, 214, 105), a, b)


def _draw_sensor(surface, stale):
    pygame.draw.line(surface, (52, 53, 38), (273, 165), (273, 178), 3)
    pygame.draw.rect(surface, (47, 66, 53), (267, 157, 13, 10), border_radius=2)
    pygame.draw.rect(surface, (188, 168, 115), (268, 158, 11, 7), border_radius=1)
    pygame.draw.circle(surface, AMBER if stale else (46, 124, 75), (273, 161), 2)
