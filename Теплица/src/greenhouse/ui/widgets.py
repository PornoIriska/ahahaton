from dataclasses import dataclass

import pygame

WINDOW_SIZE = (1280, 800)
BACKGROUND = (247, 240, 221)
PAPER = (255, 249, 233)
INK = (23, 59, 43)
SUBTLE = (69, 86, 66)
BORDER = (135, 154, 111)
PANEL = (221, 232, 203)
GREEN = (27, 78, 52)
GOLD = (253, 232, 176)
AMBER = (157, 85, 24)


class Painter:
    def __init__(self, screen, area, fonts):
        self.screen = screen
        self.area = area
        self.scale = area.width / WINDOW_SIZE[0]
        self.fonts = fonts

    def point(self, x, y):
        return self.area.left + round(x * self.scale), self.area.top + round(y * self.scale)

    def rect(self, logical):
        x, y, width, height = logical
        left, top = self.point(x, y)
        right, bottom = self.point(x + width, y + height)
        return pygame.Rect(left, top, right - left, bottom - top)

    def box(self, logical, color, radius=12, *, border=None):
        target = self.rect(logical)
        corners = round(radius * self.scale)
        pygame.draw.rect(self.screen, color, target, border_radius=corners)
        if border is not None:
            pygame.draw.rect(self.screen, border, target, width=max(1, round(self.scale)), border_radius=corners)

    def line(self, color, points, width=2):
        pygame.draw.lines(self.screen, color, False, [self.point(*point) for point in points],
                          max(1, round(width * self.scale)))

    def font(self, size, bold):
        key = max(8, round(size * self.scale)), bold
        if key not in self.fonts:
            self.fonts[key] = pygame.font.SysFont("tahoma,dejavusans,liberationsans", key[0], bold=bold)
        return self.fonts[key]

    def text(self, text, x, y, size, color=INK, *, bold=False, align_right=False, width=None):
        """Нарисовать строку с масштабированием, обрезкой по ширине и выбранным выравниванием."""
        font = self.font(size, bold)
        if width is not None and font.size(text)[0] > width * self.scale:
            # Trim long user-provided names without letting them overlap adjacent controls.
            text = text[:width]
            while text and font.size(text + "…")[0] > width * self.scale:
                text = text[:-1]
            text += "…"
        glyphs = font.render(text, True, color)
        left, top = self.point(x, y)
        self.screen.blit(glyphs, (left - glyphs.get_width() if align_right else left, top))

    def paragraph(self, text, x, y, width, size=17, *, color=SUBTLE):
        """Разбить текст по словам на строки, помещающиеся в заданную ширину."""
        font = self.font(size, False)
        line = ""
        for word in text.split():
            candidate = f"{line} {word}".strip()
            if line and font.size(candidate)[0] > width * self.scale:
                self.text(line, x, y, size, color, width=width)
                y += size + 5
                line = word
            else:
                line = candidate
        self.text(line, x, y, size, color, width=width)

    def leaf(self, x, y, filled):
        points = [(x, y + 18), (x + 2, y + 9), (x + 8, y + 4), (x + 21, y),
                  (x + 18, y + 11), (x + 12, y + 17), (x + 5, y + 19)]
        path = [self.point(*point) for point in points]
        pygame.draw.polygon(self.screen, (112, 168, 75) if filled else PAPER, path)
        pygame.draw.polygon(self.screen, GREEN, path, max(1, round(2 * self.scale)))
        self.line(GREEN, [(x - 2, y + 21), (x + 12, y + 8)])


@dataclass(frozen=True)
class Button:
    rect: tuple
    label: str
    action: str | tuple
    style: str = "secondary"
    enabled: bool = True
    checked: bool = False


def draw_button(painter, button):
    """Нарисовать кнопку с оформлением активного, выбранного или недоступного действия."""
    x, y, width, height = button.rect
    enabled = button.enabled
    if button.style in ("scene", "selected"):
        selected = button.style == "selected"
        painter.box(button.rect, GOLD if selected else PANEL, 8, border=AMBER if selected else None)
        marker = (x + 12, y + (height - 16) // 2, 16, 16)
        painter.box(marker, GREEN if button.checked else PAPER, 4, border=GREEN)
        if button.checked:
            left, top, _, _ = marker
            painter.line(PAPER, [(left + 4, top + 8), (left + 7, top + 11), (left + 12, top + 5)])
        painter.text(button.label, x + 37, y + (height - 21) // 2, 18,
                     INK if enabled else SUBTLE, bold=selected, width=width - 50)
    else:
        primary = enabled and button.style == "primary"
        fill = GREEN if primary else GOLD if button.style == "field_focus" else PANEL
        painter.box(button.rect, fill, 8, border=AMBER if button.style == "field_focus" else BORDER if not primary else None)
        color = PAPER if primary else INK if enabled else SUBTLE
        painter.text(button.label, x + 12, y + (height - 21) // 2, 17, color, bold=primary, width=width - 24)
