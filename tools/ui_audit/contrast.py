"""WCAG 2.x contrast ratio, plus alpha compositing over a game backdrop."""


def _rgb(h: str):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _lin(c: float) -> float:
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(h: str) -> float:
    r, g, b = _rgb(h)
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def ratio(fg: str, bg: str) -> float:
    a, b = sorted((luminance(fg), luminance(bg)), reverse=True)
    return round((a + 0.05) / (b + 0.05), 2)


def over(top: str, alpha: float, under: str) -> str:
    """``top`` at ``alpha`` (0..1) composited over ``under``."""
    t, u = _rgb(top), _rgb(under)
    return "#" + "".join(f"{round(alpha * a + (1 - alpha) * b):02x}" for a, b in zip(t, u))


# Backdrops a see-through overlay must stay readable over: night space, a
# mid-grey hangar, and sunlit snow (Microtech), the worst case.
GAME_BACKDROPS = {"space": "#05070a", "hangar": "#6b7078", "snow": "#f4f7fa"}
