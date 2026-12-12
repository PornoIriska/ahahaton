from random import Random

import pygame

SCENE_SIZE = (384, 216)
VANISHING_POINT = (192, 96)
TIMBER = (143, 97, 60)
WOOD_LIGHT = (238, 187, 108)
WOOD_DARK = (76, 66, 47)
SOIL_OUTLINE = (129, 71, 42)
BEDS = (
    ((126, 129), (175, 129), (185, 193), (84, 193)),
    ((204, 129), (257, 129), (327, 193), (207, 193)),
)


def mix(a, b, weight):
    return tuple(round(left + (right - left) * weight) for left, right in zip(a, b, strict=True))


def bed_point(bed, depth, across):
    """Координата на грядке по долям её длины и ширины."""
    left = mix(bed[0], bed[3], depth)
    right = mix(bed[1], bed[2], depth)
    return mix(left, right, across)


def _beam(surface, start, end, width=5):
    pygame.draw.line(surface, WOOD_DARK, start, end, width + 2)
    pygame.draw.line(surface, TIMBER, start, end, width)
    pygame.draw.line(surface, WOOD_LIGHT, (start[0] - 1, start[1] - 1), (end[0] - 1, end[1] - 1))


def _rafter(surface, start, end, width):
    """Нарисовать грани стропила с запасом для обрезки по краю кадра."""
    # Draw the full rafter faces so they clip cleanly at the viewport edge.
    x0, y0 = start
    x1, y1 = end
    for color, half_width in ((WOOD_DARK, width / 2 + 1), (TIMBER, width / 2)):
        pygame.draw.polygon(surface, color, ((x0, y0 - half_width), (x1, y1 - half_width),
                                             (x1, y1 + half_width), (x0, y0 + half_width)))
    pygame.draw.line(surface, WOOD_LIGHT, (x0 - 1, y0 - 1), (x1 - 1, y1 - 1))


def _outside(surface):
    """Нарисовать небо и дальние растения с фиксированным зерном случайности."""
    rng = Random(781)
    for y in range(148):
        color = mix((98, 161, 186), (234, 232, 168), y / 147)
        pygame.draw.line(surface, color, (0, y), (383, y))
    for x, y, width in ((28, 48, 32), (117, 32, 46), (272, 33, 64), (349, 53, 27)):
        for dx, dy, span in ((0, 0, width), (7, -3, width - 13), (15, -6, width // 2)):
            pygame.draw.rect(surface, (221, 235, 210), (x + dx, y + dy, span, 4))
    for radius, color in ((33, (188, 208, 175)), (24, (230, 226, 172)), (15, (255, 246, 191))):
        pygame.draw.circle(surface, color, (197, 44), radius)
    pygame.draw.polygon(surface, (143, 164, 125), ((0, 102), (58, 76), (108, 92), (156, 78), (231, 101),
                                                    (312, 73), (383, 103), (383, 147), (0, 147)))
    for x in range(-6, 391, 11):
        top = rng.randrange(79, 116)
        width = rng.randrange(11, 24)
        foliage = rng.choice(((71, 119, 95), (85, 135, 96), (107, 147, 95), (136, 157, 93)))
        pygame.draw.rect(surface, (95, 107, 75), (x + width // 2, top + 7, 2, 50))
        pygame.draw.ellipse(surface, foliage, (x, top, width, rng.randrange(19, 38)))
        pygame.draw.rect(surface, mix(foliage, (207, 210, 125), .33), (x + 4, top + 4, width // 3, 3))


def _floor(surface):
    """Построить доски пола с общей точкой схода в глубине кадра."""
    pygame.draw.polygon(surface, (180, 147, 107), ((0, 154), (85, 118), (300, 118), (383, 153),
                                                     (383, 216), (0, 216)))
    rng = Random(242)
    rows = (130, 137, 146, 157, 172, 191, 216)
    vanishing_x, horizon = VANISHING_POINT
    for y0, y1 in zip(rows, rows[1:]):
        pygame.draw.line(surface, (143, 110, 80), (0, y0), (383, y0))
        for x in range(-270, 651, 24):
            x0 = vanishing_x + (x - vanishing_x) * (y0 - horizon) / 90
            x1 = vanishing_x + (x - vanishing_x) * (y1 - horizon) / 90
            color = rng.choice(((206, 172, 127), (192, 156, 116), (217, 182, 136), (197, 163, 118)))
            pygame.draw.polygon(surface, color, ((x0, y0 + 1), (x0 + (y0 - horizon) / 4, y0 + 1),
                                                 (x1 + (y1 - horizon) / 4, y1 - 1), (x1, y1 - 1)))
    pygame.draw.polygon(surface, (142, 112, 80), ((0, 107), (89, 104), (89, 130), (0, 167)))
    pygame.draw.polygon(surface, (138, 103, 76), ((298, 101), (383, 107), (383, 169), (298, 130)))
    pygame.draw.rect(surface, (153, 113, 77), (89, 108, 210, 24))
    for y, shade in ((112, (194, 145, 95)), (119, (107, 88, 58)), (126, (202, 156, 101))):
        pygame.draw.line(surface, shade, (90, y), (299, y))


def _project_frame(points, scale):
    """Масштабировать раму относительно общей точки схода."""
    # All longitudinal lines recede to the same point as the floorboards.
    return tuple(mix(VANISHING_POINT, point, scale) for point in points)


def _frame(surface):
    """Построить поперечные рамы, остекление и балки двускатной теплицы."""
    rear = ((89, 60), (192, 33), (298, 60))
    middle = _project_frame(rear, 1.43)
    front_scale = 1.73
    front = _project_frame(rear, front_scale)

    glazing = pygame.Surface(SCENE_SIZE, pygame.SRCALPHA)
    for side, tint in enumerate(((139, 202, 204, 48), (226, 234, 193, 43))):
        pygame.draw.polygon(glazing, tint, (rear[side], front[side], front[side + 1], rear[side + 1]))
    surface.blit(glazing, (0, 0))

    rear_left, rear_ridge, rear_right = rear
    mullions = (rear_left, mix(rear_left, rear_ridge, .5), rear_ridge,
                mix(rear_ridge, rear_right, .5), rear_right)
    for top in mullions:
        _beam(surface, top, (top[0], 133), 4)
    for gable, base_y in ((middle, 150), (front, 169)):
        for top in (gable[0], gable[-1]):
            _beam(surface, top, (top[0], base_y), 4)

    rear_rail = ((rear_left[0], 78), (rear_right[0], 78))
    front_rail = _project_frame(rear_rail, front_scale)
    lower_rail = ((front[0][0], 110), (rear_left[0], 108), (rear_right[0], 108), (front[-1][0], 110))
    for rail in ((front_rail[0], *rear_rail, front_rail[1]), lower_rail):
        for a, b in zip(rail[:-1], rail[1:], strict=True):
            _beam(surface, a, b, 3)

    for far_point, near_point in zip(rear, front, strict=True):
        _beam(surface, far_point, near_point, 5)
    for gable, width in ((rear, 4), (middle, 5), (front, 6)):
        left, ridge, right = gable
        _rafter(surface, left, ridge, width)
        _rafter(surface, ridge, right, width)


def greenhouse_background():
    """Подготовить неизменяемые слои камеры для повторного использования между кадрами."""
    surface = pygame.Surface(SCENE_SIZE)
    _outside(surface)
    _floor(surface)
    _frame(surface)

    for a, b in (((18, 62), (30, 57)), ((48, 61), (69, 56)), ((107, 69), (123, 63)),
                 ((262, 68), (279, 62)), ((353, 67), (371, 60)), ((327, 91), (338, 87))):
        pygame.draw.line(surface, (216, 233, 192), a, b, 2)

    pygame.draw.rect(surface, (86, 81, 57), (160, 111, 66, 4))
    for x in (167, 178, 193, 207, 218):
        pygame.draw.polygon(surface, (132, 85, 49), ((x - 3, 104), (x + 4, 104), (x + 3, 111), (x - 2, 111)))
        _seedling(surface, (x, 105), 5, x % 3)

    for bed in BEDS:
        near_left, near_right = bed[3], bed[2]
        pygame.draw.polygon(surface, (124, 94, 64), (*bed, (near_left[0] - 5, near_left[1] + 13)))
        pygame.draw.polygon(surface, (140, 77, 42), (near_left, near_right,
                             (near_right[0], near_right[1] + 13), (near_left[0], near_left[1] + 13)))
        pygame.draw.line(surface, (190, 111, 58), (near_left[0], 197), (near_right[0], 197), 2)
        pygame.draw.line(surface, (95, 56, 38), (near_left[0], 205), (near_right[0], 205), 2)

    for x in (28, 72):
        pygame.draw.rect(surface, (71, 74, 62), (x, 138, 8, 34))
        pygame.draw.line(surface, (167, 145, 104), (x + 1, 145), (x + 1, 170), 2)
    pygame.draw.line(surface, (97, 91, 67), (30, 163), (77, 163), 3)
    pygame.draw.ellipse(surface, (124, 101, 76), (20, 169, 79, 9))
    return surface


def _seedling(surface, center, size, variation):
    """Нарисовать стебель и листья с небольшим изменением формы для каждой рассады."""
    x, y = center
    stem = (x, y - size)
    pygame.draw.line(surface, (44, 77, 40), (x + 1, y), stem, 2)
    pygame.draw.line(surface, (170, 199, 76), (x, y - 1), stem)
    for direction in (-1, 1):
        shift = (variation + direction) % 3
        tip = (x + direction * size, y - size - shift)
        outer = (stem, (x + direction * (size // 2), y - size - 4), tip,
                 (x + direction * (size // 2), y - size + 3))
        pygame.draw.polygon(surface, (46, 92, 39), outer)
        pygame.draw.polygon(surface, ((101, 158, 57), (127, 176, 57), (83, 148, 57))[shift],
                            (stem, (outer[1][0], outer[1][1] + 1), tip, (outer[3][0], outer[3][1] - 1)))
        pygame.draw.line(surface, (171, 189, 72), (tip[0] - direction * 2, tip[1]), stem)


def draw_beds(surface, moisture):
    """Нарисовать грядки и рассаду, подобрав оттенок грунта по физической влажности."""
    if moisture <= 25:
        soil = mix((189, 126, 75), (159, 97, 57), max(0, moisture) / 25)
    elif moisture <= 45:
        soil = mix((159, 97, 57), (98, 58, 39), (moisture - 25) / 20)
    else:
        soil = mix((98, 58, 39), (47, 34, 30), min(1, (moisture - 45) / 55))
    rng = Random(73)
    for bed in BEDS:
        pygame.draw.polygon(surface, soil, bed)
        for _ in range(150):
            depth, across = rng.uniform(.05, .96), rng.uniform(.05, .96)
            x, y = bed_point(bed, depth, across)
            color = mix(soil, rng.choice(((50, 40, 32), (231, 163, 102))), .33)
            pygame.draw.line(surface, color, (x, y), (x + rng.randrange(1, 4), y))
        for depth, size in ((.24, 5), (.45, 6), (.65, 8), (.86, 10)):
            for across in (.24, .52, .80):
                x, y = bed_point(bed, depth, across)
                pygame.draw.ellipse(surface, mix(soil, (43, 34, 30), .40), (x - size, y - 1, size * 2, 4))
                _seedling(surface, (x, y), size, rng.randrange(3))
        pygame.draw.lines(surface, SOIL_OUTLINE, True, bed, 3)
        pygame.draw.lines(surface, (245, 168, 93), False, (bed[3], bed[0], bed[1], bed[2]), 2)
        pygame.draw.line(surface, (220, 140, 76), bed[3], bed[2], 2)
