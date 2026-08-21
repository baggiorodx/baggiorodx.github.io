#!/usr/bin/env python3
"""Gera CAD 2D/3D da marcenaria embutida (lareira, TV, prateleiras e sob-escada).

Dimensões em milímetros, estimadas a partir da fotografia (não levantadas em obra).
Ajuste os valores em Spec e rode de novo: python3 generate.py
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from pathlib import Path

import ezdxf
from ezdxf import units
from ezdxf.enums import TextEntityAlignment

OUT = Path(__file__).resolve().parent / "output"
OUT.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Especificação paramétrica (mm)
# ---------------------------------------------------------------------------

@dataclass
class Spec:
    # Pé-direito e molduras
    ceiling: float = 2740  # 9'-0" típico
    crown_h: float = 85
    baseboard_h: float = 110
    toe_kick_h: float = 80
    toe_kick_inset: float = 50

    # Larguras (esquerda → direita)
    left_w: float = 720
    center_w: float = 1580
    right_w: float = 720
    stair_w: float = 2160  # três portas sob a escada

    # Espessuras de marcenaria
    panel: float = 19
    stile: float = 70
    door_gap: float = 3
    shelf_t: float = 19

    # Bases (gaveta + duas portas)
    base_h: float = 860
    drawer_h: float = 150
    counter_t: float = 30

    # Profundidades (eixo Y, para fora da parede)
    depth_upper: float = 330
    depth_base: float = 450
    depth_fireplace: float = 500
    depth_tv_recess: float = 110
    depth_mantel: float = 80  # balanço da prateleira da lareira

    # Lareira
    firebox_w: float = 920
    firebox_h: float = 700
    firebox_sill: float = 180
    pilaster_w: float = 130
    mantel_h: float = 90
    mantel_step: float = 35

    # Nicho da TV (classe 65")
    tv_w: float = 1440
    tv_h: float = 820
    tv_margin: float = 45

    # Prateleiras abertas
    n_shelves_left: int = 4
    n_shelves_right: int = 3

    # Escada (sobe da direita para a esquerda — como na foto)
    rise: float = 175
    run: float = 240  # n_risers * run == stair_w
    tread_t: float = 32
    nosing: float = 25
    n_risers: int = 9

    # Portas sob a escada
    n_stair_doors: int = 3
    stair_door_top_clear: float = 40  # folga até o longarina

    # Puxadores
    knob_r: float = 12


@dataclass
class Rect:
    x: float
    y: float
    w: float
    h: float
    layer: str
    fill: str | None = None  # svg/png only
    closed: bool = True


@dataclass
class Circ:
    x: float
    y: float
    r: float
    layer: str
    fill: str | None = None


@dataclass
class Poly:
    pts: list[tuple[float, float]]
    layer: str
    fill: str | None = None
    closed: bool = True


@dataclass
class Dim:
    x1: float
    y1: float
    x2: float
    y2: float
    offset: float
    text: str | None = None
    angle: float = 0  # 0 = horizontal


@dataclass
class Label:
    x: float
    y: float
    text: str
    h: float = 40
    layer: str = "A-ANNO"


@dataclass
class Model:
    spec: Spec
    rects: list[Rect] = field(default_factory=list)
    polys: list[Poly] = field(default_factory=list)
    circs: list[Circ] = field(default_factory=list)
    lines: list[tuple[float, float, float, float, str]] = field(default_factory=list)
    dims: list[Dim] = field(default_factory=list)
    labels: list[Label] = field(default_factory=list)
    # 3D boxes: (x, y, z, dx, dy, dz, group)
    boxes: list[tuple[float, float, float, float, float, float, str]] = field(default_factory=list)

    @property
    def total_w(self) -> float:
        s = self.spec
        return s.left_w + s.center_w + s.right_w + s.stair_w

    @property
    def x_left(self) -> float:
        return 0.0

    @property
    def x_center(self) -> float:
        return self.spec.left_w

    @property
    def x_right(self) -> float:
        return self.spec.left_w + self.spec.center_w

    @property
    def x_stair(self) -> float:
        return self.spec.left_w + self.spec.center_w + self.spec.right_w


def _shaker_door(m: Model, x: float, y: float, w: float, h: float, knob: str = "center") -> None:
    """Porta shaker com moldura interna e puxador."""
    s = m.spec
    m.rects.append(Rect(x, y, w, h, "A-DOOR", fill="#f4f1ea"))
    inset = s.stile
    if w > inset * 2 + 20 and h > inset * 2 + 20:
        m.rects.append(
            Rect(x + inset, y + inset, w - 2 * inset, h - 2 * inset, "A-DOOR", fill="#ebe6dc")
        )
        inner = 16
        m.rects.append(
            Rect(
                x + inset + inner,
                y + inset + inner,
                w - 2 * inset - 2 * inner,
                h - 2 * inset - 2 * inner,
                "A-DOOR",
                fill="#f7f4ee",
            )
        )
    if knob == "center":
        kx, ky = x + w / 2, y + h / 2
    elif knob == "drawer":
        kx, ky = x + w / 2, y + h / 2
    elif knob == "left":
        kx, ky = x + 55, y + h / 2
    else:  # right
        kx, ky = x + w - 55, y + h / 2
    m.circs.append(Circ(kx, ky, s.knob_r, "A-DOOR", fill="#c4a35a"))


def _base_cabinet(m: Model, x: float, w: float, z_front: float, depth: float) -> None:
    s = m.spec
    y0 = 0.0
    # rodapé / soco
    m.rects.append(Rect(x, y0, w, s.toe_kick_h, "A-MILL", fill="#e8e4db"))
    body_y = s.toe_kick_h
    body_h = s.base_h - s.toe_kick_h
    m.rects.append(Rect(x, body_y, w, body_h, "A-MILL", fill="#f7f4ee"))

    # gaveta
    gx = x + s.door_gap
    gy = s.base_h - s.drawer_h - s.door_gap
    gw = w - 2 * s.door_gap
    gh = s.drawer_h
    _shaker_door(m, gx, gy, gw, gh, knob="drawer")

    # duas portas
    door_top = gy - s.door_gap
    door_h = door_top - body_y - s.door_gap
    dw = (w - 3 * s.door_gap) / 2
    _shaker_door(m, x + s.door_gap, body_y + s.door_gap, dw, door_h, knob="right")
    _shaker_door(m, x + 2 * s.door_gap + dw, body_y + s.door_gap, dw, door_h, knob="left")

    # tampo
    m.rects.append(Rect(x, s.base_h, w, s.counter_t, "A-MILL", fill="#efebe3"))

    m.boxes.append((x, 0, z_front - depth, w, depth, s.base_h + s.counter_t, "base"))


def _open_shelves(m: Model, x: float, w: float, y0: float, y1: float, n: int, depth: float) -> None:
    """n vãos abertos entre y0 e y1, com laterais e prateleiras."""
    s = m.spec
    m.rects.append(Rect(x, y0, w, y1 - y0, "A-MILL", fill="#faf8f4"))
    # laterais
    m.rects.append(Rect(x, y0, s.panel, y1 - y0, "A-MILL", fill="#f0ece4"))
    m.rects.append(Rect(x + w - s.panel, y0, s.panel, y1 - y0, "A-MILL", fill="#f0ece4"))
    inner_h = y1 - y0
    # n vãos → n+1 prateleiras (incluindo fundo e topo do vão)
    gap = (inner_h - (n + 1) * s.shelf_t) / n
    for i in range(n + 1):
        sy = y0 + i * (gap + s.shelf_t)
        m.rects.append(Rect(x, sy, w, s.shelf_t, "A-MILL", fill="#e7e2d8"))
        m.boxes.append((x + s.panel, sy, 0, w - 2 * s.panel, depth, s.shelf_t, "shelf"))
    m.boxes.append((x, y0, 0, s.panel, depth, y1 - y0, "side"))
    m.boxes.append((x + w - s.panel, y0, 0, s.panel, depth, y1 - y0, "side"))
    m.boxes.append((x + s.panel, y0, 0, w - 2 * s.panel, s.panel, y1 - y0, "back"))


def _stair_stringer_y(m: Model, x: float) -> float:
    """Face inferior da longarina (altura do gabinete) em x."""
    s = m.spec
    x0 = m.x_stair
    # No lado esquerdo da zona da escada (junto à coluna) a longarina está alta;
    # desce para a direita, rumo ao piso.
    y_high = s.ceiling - s.crown_h - 30
    slope = -s.rise / s.run
    y = y_high + slope * (x - x0)
    return max(s.base_h, min(y, s.ceiling))


def build(spec: Spec | None = None) -> Model:
    s = spec or Spec()
    m = Model(spec=s)

    x_l, x_c, x_r, x_s = m.x_left, m.x_center, m.x_right, m.x_stair
    top = s.ceiling - s.crown_h
    y_shelves0 = s.base_h + s.counter_t

    # ----- colunas de base -----
    _base_cabinet(m, x_l, s.left_w, s.depth_base, s.depth_base)
    _base_cabinet(m, x_r, s.right_w, s.depth_base, s.depth_base)

    # ----- prateleiras -----
    _open_shelves(m, x_l, s.left_w, y_shelves0, top, s.n_shelves_left, s.depth_upper)
    _open_shelves(m, x_r, s.right_w, y_shelves0, top, s.n_shelves_right, s.depth_upper)

    # ----- centro: lareira + nicho TV + prateleira superior -----
    cx0, cw = x_c, s.center_w
    # fundo do centro
    m.rects.append(Rect(cx0, 0, cw, top, "A-MILL", fill="#f7f4ee"))
    m.boxes.append((cx0, 0, 0, cw, s.panel, top, "back"))

    # lareira — envoltório de pedra, mais estreito que o vão central
    surround_w = s.firebox_w + 2 * s.pilaster_w + 100
    surround_x = cx0 + (cw - surround_w) / 2
    mantel_y = s.firebox_sill + s.firebox_h + 80
    surround_h = mantel_y + s.mantel_h
    # corpo da lareira
    m.rects.append(
        Rect(surround_x, 0, surround_w, surround_h, "A-FIRE", fill="#d8d2c6")
    )
    m.boxes.append((surround_x, 0, 0, surround_w, s.depth_fireplace, surround_h, "fire-surround"))

    # pilastras com caneluras
    for px in (surround_x, surround_x + surround_w - s.pilaster_w):
        m.rects.append(Rect(px, 0, s.pilaster_w, mantel_y, "A-FIRE", fill="#cfc8ba"))
        for i in range(1, 5):
            fx = px + i * s.pilaster_w / 5
            m.lines.append((fx, 40, fx, mantel_y - 20, "A-FIRE"))

    # vão da lareira
    fb_x = surround_x + (surround_w - s.firebox_w) / 2
    fb_y = s.firebox_sill
    m.rects.append(Rect(fb_x, fb_y, s.firebox_w, s.firebox_h, "A-FIRE", fill="#1a1a1a"))
    # tela / mesh
    step = 45
    for i in range(1, int(s.firebox_w / step)):
        m.lines.append((fb_x + i * step, fb_y, fb_x + i * step, fb_y + s.firebox_h, "A-FIRE"))
    for j in range(1, int(s.firebox_h / step)):
        m.lines.append((fb_x, fb_y + j * step, fb_x + s.firebox_w, fb_y + j * step, "A-FIRE"))
    m.boxes.append(
        (fb_x, fb_y, s.depth_fireplace - 80, s.firebox_w, 80, s.firebox_h, "firebox")
    )

    # mantel escalonado
    for i, extra in enumerate((s.mantel_step * 2, s.mantel_step, 0)):
        mx = surround_x - extra
        mw = surround_w + 2 * extra
        my = mantel_y + i * (s.mantel_h / 3)
        mh = s.mantel_h / 3
        m.rects.append(Rect(mx, my, mw, mh, "A-FIRE", fill="#e4dfd4"))
        depth = s.depth_fireplace + s.depth_mantel + extra * 0.4
        m.boxes.append((mx, my, 0, mw, depth, mh, "mantel"))

    # nicho da TV
    niche_y0 = surround_h + 20
    niche_h = s.tv_h + 2 * s.tv_margin
    niche_w = s.tv_w + 2 * s.tv_margin
    niche_x = cx0 + (cw - niche_w) / 2
    # prateleira contínua alinhada ao topo das colunas (abaixo da cornija)
    top_shelf_y = top - s.shelf_t
    niche_h = top_shelf_y - niche_y0 - 8
    m.rects.append(Rect(niche_x, niche_y0, niche_w, niche_h, "A-EQPM", fill="#2b2b2b"))
    # TV
    tv_x = niche_x + (niche_w - s.tv_w) / 2
    tv_y = niche_y0 + (niche_h - s.tv_h) / 2
    m.rects.append(Rect(tv_x, tv_y, s.tv_w, s.tv_h, "A-EQPM", fill="#111111"))
    m.boxes.append((niche_x, niche_y0, 0, niche_w, s.depth_upper, niche_h, "tv-niche"))
    m.boxes.append(
        (
            tv_x,
            tv_y,
            s.depth_upper - s.depth_tv_recess,
            s.tv_w,
            s.depth_tv_recess - 20,
            s.tv_h,
            "tv",
        )
    )

    # prateleira contínua no topo do centro
    m.rects.append(Rect(cx0, top_shelf_y, cw, s.shelf_t, "A-MILL", fill="#e7e2d8"))
    m.boxes.append((cx0, top_shelf_y, 0, cw, s.depth_upper, s.shelf_t, "shelf"))

    # cornija
    m.rects.append(Rect(0, top, x_s, s.crown_h, "A-MILL", fill="#efebe3"))
    m.boxes.append((0, top, 0, x_s, s.depth_upper + 40, s.crown_h, "crown"))

    # ----- sob a escada -----
    door_w = s.stair_w / s.n_stair_doors
    for i in range(s.n_stair_doors):
        dx = x_s + i * door_w
        y_left = _stair_stringer_y(m, dx) - s.stair_door_top_clear
        y_right = _stair_stringer_y(m, dx + door_w) - s.stair_door_top_clear
        door_top = min(y_left, y_right) - 15
        # caixa
        m.rects.append(Rect(dx, 0, door_w, door_top, "A-MILL", fill="#f7f4ee"))
        _shaker_door(
            m,
            dx + s.door_gap,
            s.toe_kick_h,
            door_w - 2 * s.door_gap,
            door_top - s.toe_kick_h - s.door_gap,
            knob="center",
        )
        m.rects.append(Rect(dx, 0, door_w, s.toe_kick_h, "A-MILL", fill="#e8e4db"))
        m.boxes.append((dx, 0, 0, door_w, s.depth_base, door_top, "stair-cab"))

    # polígono da longarina / face da escada
    stair_pts: list[tuple[float, float]] = []
    # perfil: começa no topo esquerdo da zona, desce degrau a degrau para a direita
    x = x_s
    y = _stair_stringer_y(m, x_s) + s.stair_door_top_clear
    # usar a geometria real dos degraus
    landing_z = y
    # degraus descendo para a direita (escada sobe para a esquerda)
    pts_profile: list[tuple[float, float]] = [(x_s, landing_z)]
    cx = x_s
    cy = landing_z
    for _ in range(s.n_risers):
        # piso (run) para a direita, depois espelho (rise) para baixo
        cx += s.run
        pts_profile.append((cx, cy))
        cy -= s.rise
        pts_profile.append((cx, cy))
    # fechar pelo piso e voltar
    floor_end_x = pts_profile[-1][0]
    poly = [(x_s, 0)] + [(x_s, landing_z)] + pts_profile[1:] + [(floor_end_x, 0)]
    # desenhar só as linhas dos degraus (não preencher por cima dos armários)
    for i in range(len(pts_profile) - 1):
        a, b = pts_profile[i], pts_profile[i + 1]
        m.lines.append((a[0], a[1], b[0], b[1], "A-STAIR"))

    # pisos (treads) como retângulos finos
    cx, cy = x_s, landing_z
    for i in range(s.n_risers):
        # piso
        m.rects.append(Rect(cx, cy - s.tread_t, s.run + s.nosing, s.tread_t, "A-STAIR", fill="#b08962"))
        m.boxes.append((cx, cy - s.tread_t, 0, s.run + s.nosing, 280, s.tread_t, "tread"))
        # espelho
        m.rects.append(Rect(cx + s.run, cy - s.rise, s.panel, s.rise - s.tread_t, "A-STAIR", fill="#f4f1ea"))
        m.boxes.append((cx + s.run, cy - s.rise, 0, s.panel, 280, s.rise, "riser"))
        cx += s.run
        cy -= s.rise

    # longarina frontal (faixa branca)
    stringer_pts = [(x_s, 0), (x_s, landing_z + 40)]
    cx, cy = x_s, landing_z + 40
    for _ in range(s.n_risers):
        cx += s.run
        cy -= s.rise
        stringer_pts.append((cx, cy + 40))
    stringer_pts.append((cx, 0))
    m.polys.append(Poly(stringer_pts, "A-STAIR", fill=None, closed=True))

    # ----- cotas -----
    def hd(x1, x2, y, off, label=None):
        m.dims.append(Dim(x1, y, x2, y, off, label))

    def vd(x, y1, y2, off, label=None):
        m.dims.append(Dim(x, y1, x, y2, off, label))

    hd(0, s.left_w, 0, -180, f"{s.left_w:.0f}")
    hd(x_c, x_r, 0, -180, f"{s.center_w:.0f}")
    hd(x_r, x_s, 0, -180, f"{s.right_w:.0f}")
    hd(x_s, x_s + s.stair_w, 0, -180, f"{s.stair_w:.0f}")
    hd(0, m.total_w, 0, -320, f"{m.total_w:.0f}")

    vd(0, 0, s.base_h, -220, f"{s.base_h:.0f}")
    vd(0, 0, s.ceiling, -380, f"{s.ceiling:.0f}")
    vd(x_c, fb_y, fb_y + s.firebox_h, 80, f"{s.firebox_h:.0f}")
    hd(fb_x, fb_x + s.firebox_w, fb_y, -80, f"{s.firebox_w:.0f}")
    hd(tv_x, tv_x + s.tv_w, tv_y + s.tv_h, 70, f"TV {s.tv_w:.0f} x {s.tv_h:.0f}")

    m.labels.append(Label(x_l + s.left_w / 2, s.ceiling + 80, "COLUNA ESQ.", 45))
    m.labels.append(Label(x_c + s.center_w / 2, s.ceiling + 80, "LAREIRA + NICHO TV", 45))
    m.labels.append(Label(x_r + s.right_w / 2, s.ceiling + 80, "COLUNA DIR.", 45))
    m.labels.append(Label(x_s + s.stair_w / 2, s.ceiling + 80, "ARMÁRIOS SOB A ESCADA", 45))
    m.labels.append(Label(fb_x + s.firebox_w / 2, fb_y + s.firebox_h / 2, "LAREIRA", 35, "A-ANNO"))

    return m


# ---------------------------------------------------------------------------
# DXF
# ---------------------------------------------------------------------------

LAYERS = {
    "A-MILL": 7,
    "A-DOOR": 4,
    "A-FIRE": 30,
    "A-EQPM": 8,
    "A-STAIR": 24,
    "A-ANNO": 3,
    "A-DIMS": 1,
}


def export_dxf(m: Model, path: Path) -> None:
    doc = ezdxf.new("R2010", setup=True)
    doc.units = units.MM
    doc.header["$INSUNITS"] = units.MM
    doc.header["$MEASUREMENT"] = 1
    for name, color in LAYERS.items():
        if name not in doc.layers:
            doc.layers.add(name, color=color)
    msp = doc.modelspace()

    def attrs(layer: str) -> dict:
        return {"layer": layer}

    for r in m.rects:
        pts = [
            (r.x, r.y),
            (r.x + r.w, r.y),
            (r.x + r.w, r.y + r.h),
            (r.x, r.y + r.h),
        ]
        msp.add_lwpolyline(pts, close=True, dxfattribs=attrs(r.layer))

    for p in m.polys:
        msp.add_lwpolyline(p.pts, close=p.closed, dxfattribs=attrs(p.layer))

    for c in m.circs:
        msp.add_circle((c.x, c.y), c.r, dxfattribs=attrs(c.layer))

    for x1, y1, x2, y2, layer in m.lines:
        msp.add_line((x1, y1), (x2, y2), dxfattribs=attrs(layer))

    for lb in m.labels:
        t = msp.add_text(
            lb.text,
            dxfattribs={"layer": lb.layer, "height": lb.h},
        )
        t.set_placement((lb.x, lb.y), align=TextEntityAlignment.MIDDLE_CENTER)

    # estilo de cota
    if "MM" not in doc.dimstyles:
        doc.dimstyles.new("MM")
    ds = doc.dimstyles.get("MM")
    ds.dxf.dimtxt = 45
    ds.dxf.dimasz = 40
    ds.dxf.dimexe = 25
    ds.dxf.dimexo = 20
    ds.dxf.dimlfac = 1
    ds.dxf.dimdec = 0
    ds.dxf.dimpost = "<>"

    for d in m.dims:
        if abs(d.y2 - d.y1) < 1e-6:  # horizontal
            base_y = d.y1 + d.offset
            dim = msp.add_linear_dim(
                base=(d.x1, base_y),
                p1=(d.x1, d.y1),
                p2=(d.x2, d.y2),
                dimstyle="MM",
                dxfattribs=attrs("A-DIMS"),
                text=d.text or "",
            )
            dim.render()
        else:
            base_x = d.x1 + d.offset
            dim = msp.add_linear_dim(
                base=(base_x, d.y1),
                p1=(d.x1, d.y1),
                p2=(d.x2, d.y2),
                angle=90,
                dimstyle="MM",
                dxfattribs=attrs("A-DIMS"),
                text=d.text or "",
            )
            dim.render()

    # carimbo
    tw = m.total_w
    bx, by = -200, -700
    msp.add_lwpolyline(
        [(bx, by), (bx + tw + 400, by), (bx + tw + 400, by + 280), (bx, by + 280)],
        close=True,
        dxfattribs=attrs("A-ANNO"),
    )
    title = msp.add_text(
        "MARCENARIA EMBUTIDA — LAREIRA, TV E SOB-ESCADA",
        dxfattribs={"layer": "A-ANNO", "height": 55},
    )
    title.set_placement((bx + 30, by + 180), align=TextEntityAlignment.LEFT)
    sub = msp.add_text(
        "Elevação frontal  |  Unidades: mm  |  Escala 1:20  |  Dimensões ESTIMADAS a partir de fotografia",
        dxfattribs={"layer": "A-ANNO", "height": 32},
    )
    sub.set_placement((bx + 30, by + 110), align=TextEntityAlignment.LEFT)
    n1 = msp.add_text(
        "Não usar para fabricação sem conferência in loco. Origem (0,0) = piso, canto esquerdo da marcenaria.",
        dxfattribs={"layer": "A-ANNO", "height": 28},
    )
    n1.set_placement((bx + 30, by + 50), align=TextEntityAlignment.LEFT)

    doc.saveas(path)


def export_planta_dxf(m: Model, path: Path) -> None:
    """Planta (vista superior) com profundidades."""
    s = m.spec
    doc = ezdxf.new("R2010", setup=True)
    doc.units = units.MM
    doc.header["$INSUNITS"] = units.MM
    for name, color in LAYERS.items():
        if name not in doc.layers:
            doc.layers.add(name, color=color)
    msp = doc.modelspace()

    def rect(x, y, w, h, layer):
        msp.add_lwpolyline(
            [(x, y), (x + w, y), (x + w, y + h), (x, y + h)],
            close=True,
            dxfattribs={"layer": layer},
        )

    # parede
    wall_y = -120
    msp.add_lwpolyline(
        [(-80, wall_y), (m.total_w + 80, wall_y), (m.total_w + 80, 0), (-80, 0)],
        close=True,
        dxfattribs={"layer": "A-MILL"},
    )

    # bases
    rect(0, 0, s.left_w, s.depth_base, "A-MILL")
    rect(m.x_right, 0, s.right_w, s.depth_base, "A-MILL")
    rect(m.x_stair, 0, s.stair_w, s.depth_base, "A-MILL")
    # superiores (mais rasos)
    rect(0, 0, s.left_w, s.depth_upper, "A-MILL")
    rect(m.x_right, 0, s.right_w, s.depth_upper, "A-MILL")
    # lareira
    fx = m.x_center + 40
    rect(fx, 0, s.center_w - 80, s.depth_fireplace, "A-FIRE")
    # mantel
    rect(fx - 40, 0, s.center_w, s.depth_fireplace + s.depth_mantel, "A-FIRE")
    # TV niche
    rect(m.x_center + 70, 0, s.center_w - 140, s.depth_upper, "A-EQPM")

    # escada em planta (degraus)
    x = m.x_stair
    for i in range(m.spec.n_risers):
        rect(x, 0, s.run, 280, "A-STAIR")
        x += s.run

    t = msp.add_text("PLANTA — vista superior (mm)", dxfattribs={"layer": "A-ANNO", "height": 50})
    t.set_placement((0, s.depth_fireplace + 200), align=TextEntityAlignment.LEFT)
    doc.saveas(path)


def export_corte_dxf(m: Model, path: Path) -> None:
    """Corte A-A pelo centro da lareira (profundidade x altura)."""
    s = m.spec
    doc = ezdxf.new("R2010", setup=True)
    doc.units = units.MM
    doc.header["$INSUNITS"] = units.MM
    for name, color in LAYERS.items():
        if name not in doc.layers:
            doc.layers.add(name, color=color)
    msp = doc.modelspace()

    def rect(x, y, w, h, layer):
        msp.add_lwpolyline(
            [(x, y), (x + w, y), (x + w, y + h), (x, y + h)],
            close=True,
            dxfattribs={"layer": layer},
        )

    # parede
    rect(-150, 0, 150, s.ceiling, "A-MILL")
    # lareira
    rect(0, 0, s.depth_fireplace, s.firebox_sill + s.firebox_h + 70 + s.mantel_h, "A-FIRE")
    rect(s.depth_fireplace - 90, s.firebox_sill, 90, s.firebox_h, "A-FIRE")
    # mantel
    mantel_y = s.firebox_sill + s.firebox_h + 70
    rect(0, mantel_y, s.depth_fireplace + s.depth_mantel, s.mantel_h, "A-FIRE")
    # nicho TV
    niche_y = mantel_y + s.mantel_h + 20
    rect(0, niche_y, s.depth_upper, s.tv_h + 80, "A-EQPM")
    rect(s.depth_upper - s.depth_tv_recess, niche_y + 40, s.depth_tv_recess, s.tv_h, "A-EQPM")
    # prateleira topo + cornija
    rect(0, s.ceiling - s.crown_h - 70, s.depth_upper, s.shelf_t, "A-MILL")
    rect(0, s.ceiling - s.crown_h, s.depth_upper + 40, s.crown_h, "A-MILL")
    # piso
    msp.add_line((-200, 0), (s.depth_fireplace + 200, 0), dxfattribs={"layer": "A-ANNO"})

    t = msp.add_text(
        "CORTE A-A — centro da lareira (profundidade × altura, mm)",
        dxfattribs={"layer": "A-ANNO", "height": 45},
    )
    t.set_placement((-150, s.ceiling + 80), align=TextEntityAlignment.LEFT)
    dim = msp.add_linear_dim(
        base=(s.depth_fireplace / 2, -120),
        p1=(0, 0),
        p2=(s.depth_fireplace, 0),
        dimstyle="EZDXF",
        dxfattribs={"layer": "A-DIMS"},
    )
    dim.render()
    dim2 = msp.add_linear_dim(
        base=(-250, s.ceiling / 2),
        p1=(0, 0),
        p2=(0, s.ceiling),
        angle=90,
        dimstyle="EZDXF",
        dxfattribs={"layer": "A-DIMS"},
    )
    dim2.render()
    doc.saveas(path)


# ---------------------------------------------------------------------------
# SVG + PNG
# ---------------------------------------------------------------------------

SVG_FILL = {
    "A-MILL": "#f7f4ee",
    "A-DOOR": "#f4f1ea",
    "A-FIRE": "#d8d2c6",
    "A-EQPM": "#222",
    "A-STAIR": "#b08962",
}


def export_svg(m: Model, path: Path) -> None:
    s = m.spec
    margin_l, margin_r, margin_b, margin_t = 520, 200, 820, 220
    W = m.total_w + margin_l + margin_r
    H = s.ceiling + margin_b + margin_t

    def tx(x: float) -> float:
        return margin_l + x

    def ty(y: float) -> float:
        # SVG Y cresce para baixo; origem CAD no piso
        return margin_t + (s.ceiling + 160) - y

    parts = [
        f'<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:.0f} {H:.0f}" '
        f'width="{W/20:.0f}mm" height="{H/20:.0f}mm">',
        f'<rect width="100%" height="100%" fill="#f3f1ec"/>',
        '<style>',
        "  .mill { fill:#f7f4ee; stroke:#2a2a2a; stroke-width:2.2; }",
        "  .door { fill:#f3efe6; stroke:#2a2a2a; stroke-width:1.6; }",
        "  .fire { fill:#d4cdc0; stroke:#2a2a2a; stroke-width:2; }",
        "  .eqpm { fill:#1c1c1c; stroke:#111; stroke-width:1.5; }",
        "  .stair { fill:#b08962; stroke:#5c4030; stroke-width:1.8; }",
        "  .anno { fill:#1a1a1a; font-family: 'IBM Plex Sans', 'Segoe UI', sans-serif; }",
        "  .dim { stroke:#9a3b2f; stroke-width:1.4; fill:none; }",
        "  .dimt { fill:#9a3b2f; font-family: 'IBM Plex Sans', sans-serif; font-size:36px; }",
        "</style>",
        f'<rect x="{margin_l-40}" y="{ty(s.ceiling)+s.crown_h-40}" '
        f'width="{m.total_w+80}" height="{s.ceiling+80}" fill="#e8e4da" stroke="none"/>',
    ]

    cls = {
        "A-MILL": "mill",
        "A-DOOR": "door",
        "A-FIRE": "fire",
        "A-EQPM": "eqpm",
        "A-STAIR": "stair",
        "A-ANNO": "anno",
    }

    # fundo parede
    parts.append(
        f'<rect x="{tx(0)}" y="{ty(s.ceiling)}" width="{m.total_w}" height="{s.ceiling}" '
        f'fill="#ddd6c8" stroke="none"/>'
    )

    for r in m.rects:
        fill = r.fill or SVG_FILL.get(r.layer, "#fff")
        c = cls.get(r.layer, "mill")
        parts.append(
            f'<rect class="{c}" x="{tx(r.x):.1f}" y="{ty(r.y+r.h):.1f}" '
            f'width="{r.w:.1f}" height="{r.h:.1f}" fill="{fill}"/>'
        )

    for p in m.polys:
        if len(p.pts) < 2:
            continue
        d = "M " + " L ".join(f"{tx(x):.1f},{ty(y):.1f}" for x, y in p.pts)
        if p.closed:
            d += " Z"
        fill = p.fill or "none"
        parts.append(
            f'<path d="{d}" fill="{fill}" stroke="#2a2a2a" stroke-width="2"/>'
        )

    for c in m.circs:
        fill = c.fill or "#c4a35a"
        parts.append(
            f'<circle cx="{tx(c.x):.1f}" cy="{ty(c.y):.1f}" r="{c.r:.1f}" '
            f'fill="{fill}" stroke="#6b5428" stroke-width="1.2"/>'
        )

    for x1, y1, x2, y2, layer in m.lines:
        stroke = "#444" if layer == "A-FIRE" else "#2a2a2a"
        sw = 1.0 if layer == "A-FIRE" else 1.6
        parts.append(
            f'<line x1="{tx(x1):.1f}" y1="{ty(y1):.1f}" x2="{tx(x2):.1f}" y2="{ty(y2):.1f}" '
            f'stroke="{stroke}" stroke-width="{sw}"/>'
        )

    # cotas simplificadas
    def dim_h(x1, x2, y, label):
        yy = ty(y)
        xa, xb = tx(x1), tx(x2)
        parts.append(f'<line class="dim" x1="{xa}" y1="{yy}" x2="{xb}" y2="{yy}"/>')
        parts.append(f'<line class="dim" x1="{xa}" y1="{yy-18}" x2="{xa}" y2="{yy+18}"/>')
        parts.append(f'<line class="dim" x1="{xb}" y1="{yy-18}" x2="{xb}" y2="{yy+18}"/>')
        parts.append(
            f'<text class="dimt" x="{(xa+xb)/2:.1f}" y="{yy-12:.1f}" text-anchor="middle">{label}</text>'
        )

    def dim_v(x, y1, y2, label, left=True):
        xx = tx(x)
        ya, yb = ty(y1), ty(y2)
        parts.append(f'<line class="dim" x1="{xx}" y1="{ya}" x2="{xx}" y2="{yb}"/>')
        parts.append(f'<line class="dim" x1="{xx-18}" y1="{ya}" x2="{xx+18}" y2="{ya}"/>')
        parts.append(f'<line class="dim" x1="{xx-18}" y1="{yb}" x2="{xx+18}" y2="{yb}"/>')
        rot_x = xx - 14 if left else xx + 22
        parts.append(
            f'<text class="dimt" x="{rot_x:.1f}" y="{(ya+yb)/2:.1f}" '
            f'text-anchor="middle" transform="rotate(-90 {rot_x:.1f} {(ya+yb)/2:.1f})">{label}</text>'
        )

    dim_h(0, s.left_w, -160, f"{s.left_w:.0f}")
    dim_h(m.x_center, m.x_right, -160, f"{s.center_w:.0f}")
    dim_h(m.x_right, m.x_stair, -160, f"{s.right_w:.0f}")
    dim_h(m.x_stair, m.total_w, -160, f"{s.stair_w:.0f}")
    dim_h(0, m.total_w, -300, f"{m.total_w:.0f} mm")
    dim_v(-200, 0, s.base_h, f"{s.base_h:.0f}")
    dim_v(-360, 0, s.ceiling, f"{s.ceiling:.0f}")

    for lb in m.labels:
        if "COLUNA" in lb.text or "LAREIRA +" in lb.text or "ARMÁRIOS" in lb.text:
            parts.append(
                f'<text class="anno" x="{tx(lb.x):.1f}" y="{ty(s.ceiling)+-50:.1f}" '
                f'font-size="{lb.h}" text-anchor="middle" font-weight="600">{lb.text}</text>'
            )

    # carimbo
    parts.append(
        f'<rect x="{tx(0)}" y="{ty(-480)}" width="{m.total_w}" height="220" '
        f'fill="#fff" stroke="#2a2a2a" stroke-width="2"/>'
    )
    parts.append(
        f'<text class="anno" x="{tx(40)}" y="{ty(-540)}" font-size="48" font-weight="700">'
        f"MARCENARIA EMBUTIDA — LAREIRA, TV E SOB-ESCADA</text>"
    )
    parts.append(
        f'<text class="anno" x="{tx(40)}" y="{ty(-600)}" font-size="32">'
        f"Elevação frontal  ·  mm  ·  escala 1:20  ·  dimensões ESTIMADAS a partir da fotografia"
        f"</text>"
    )
    parts.append(
        f'<text class="anno" x="{tx(40)}" y="{ty(-650)}" font-size="28">'
        f"Não usar para fabricação sem conferência in loco. Origem (0,0) = piso, canto esquerdo."
        f"</text>"
    )

    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")


def export_png(m: Model, path: Path) -> None:
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, Rectangle
    from matplotlib.collections import LineCollection

    s = m.spec
    fig, ax = plt.subplots(figsize=(22, 11), dpi=140)
    fig.patch.set_facecolor("#f3f1ec")
    ax.set_facecolor("#e8e4da")

    # parede
    ax.add_patch(Rectangle((0, 0), m.total_w, s.ceiling, facecolor="#ddd6c8", edgecolor="none", zorder=0))

    layer_z = {"A-MILL": 2, "A-FIRE": 3, "A-EQPM": 4, "A-STAIR": 5, "A-DOOR": 6}

    for r in m.rects:
        ax.add_patch(
            Rectangle(
                (r.x, r.y),
                r.w,
                r.h,
                facecolor=r.fill or "#f7f4ee",
                edgecolor="#2a2a2a",
                linewidth=0.6,
                zorder=layer_z.get(r.layer, 2),
            )
        )

    for c in m.circs:
        ax.add_patch(
            Circle(
                (c.x, c.y),
                c.r,
                facecolor=c.fill or "#c4a35a",
                edgecolor="#6b5428",
                linewidth=0.5,
                zorder=8,
            )
        )

    segs = [((x1, y1), (x2, y2)) for x1, y1, x2, y2, _ in m.lines]
    if segs:
        ax.add_collection(
            LineCollection(segs, colors="#444444", linewidths=0.45, zorder=7)
        )

    # cotas principais
    def hdim(x1, x2, y, label):
        ax.annotate(
            "",
            xy=(x2, y),
            xytext=(x1, y),
            arrowprops=dict(arrowstyle="<->", color="#9a3b2f", lw=0.8),
        )
        ax.text((x1 + x2) / 2, y + 25, label, ha="center", va="bottom", color="#9a3b2f", fontsize=8)

    def vdim(x, y1, y2, label):
        ax.annotate(
            "",
            xy=(x, y2),
            xytext=(x, y1),
            arrowprops=dict(arrowstyle="<->", color="#9a3b2f", lw=0.8),
        )
        ax.text(x - 20, (y1 + y2) / 2, label, ha="right", va="center", color="#9a3b2f", fontsize=8, rotation=90)

    hdim(0, s.left_w, -140, f"{s.left_w:.0f}")
    hdim(m.x_center, m.x_right, -140, f"{s.center_w:.0f}")
    hdim(m.x_right, m.x_stair, -140, f"{s.right_w:.0f}")
    hdim(m.x_stair, m.total_w, -140, f"{s.stair_w:.0f}")
    hdim(0, m.total_w, -280, f"{m.total_w:.0f} mm")
    vdim(-180, 0, s.base_h, f"{s.base_h:.0f}")
    vdim(-320, 0, s.ceiling, f"{s.ceiling:.0f}")

    ax.text(s.left_w / 2, s.ceiling + 90, "COLUNA ESQ.", ha="center", fontsize=9, fontweight="bold")
    ax.text(m.x_center + s.center_w / 2, s.ceiling + 90, "LAREIRA + NICHO TV", ha="center", fontsize=9, fontweight="bold")
    ax.text(m.x_right + s.right_w / 2, s.ceiling + 90, "COLUNA DIR.", ha="center", fontsize=9, fontweight="bold")
    ax.text(m.x_stair + s.stair_w / 2, s.ceiling + 90, "SOB A ESCADA", ha="center", fontsize=9, fontweight="bold")

    ax.set_aspect("equal")
    ax.set_xlim(-520, m.total_w + 180)
    ax.set_ylim(-720, s.ceiling + 220)
    ax.axis("off")
    ax.set_title(
        "Marcenaria embutida — elevação frontal (mm)  ·  dimensões estimadas da foto",
        fontsize=13,
        pad=12,
    )
    fig.tight_layout()
    fig.savefig(path, dpi=140, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)


# ---------------------------------------------------------------------------
# OBJ + OpenSCAD
# ---------------------------------------------------------------------------

def export_obj(m: Model, path: Path) -> None:
    """Malha de caixas. Eixos: X largura, Y profundidade, Z altura (mm)."""
    verts: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int, int]] = []
    groups: list[tuple[str, int, int]] = []  # name, face_start, face_end

    def add_box(x, y, z, dx, dy, dz, group: str) -> None:
        # y no modelo 2D é Z 3D; profundidade é Y 3D
        # boxes stored as (x, z_height, y_depth, dx, dy_depth, dz_height)
        x0, z0, y0 = x, y, z
        x1, z1, y1 = x + dx, y + dz, z + dy
        i = len(verts)
        verts.extend(
            [
                (x0, y0, z0),
                (x1, y0, z0),
                (x1, y1, z0),
                (x0, y1, z0),
                (x0, y0, z1),
                (x1, y0, z1),
                (x1, y1, z1),
                (x0, y1, z1),
            ]
        )
        fs = len(faces)
        faces.extend(
            [
                (i + 1, i + 2, i + 3, i + 4),  # bottom
                (i + 5, i + 8, i + 7, i + 6),  # top
                (i + 1, i + 5, i + 6, i + 2),  # front
                (i + 4, i + 3, i + 7, i + 8),  # back
                (i + 1, i + 4, i + 8, i + 5),  # left
                (i + 2, i + 6, i + 7, i + 3),  # right
            ]
        )
        groups.append((group, fs, len(faces)))

    for box in m.boxes:
        x, z, y, dx, dy, dz, g = box
        if dx <= 0 or dy <= 0 or dz <= 0:
            continue
        add_box(x, y, z, dx, dy, dz, g)

    lines = [
        "# Marcenaria embutida — lareira, TV e sob-escada",
        "# Unidades: mm | X=largura  Y=profundidade  Z=altura",
        f"# Caixas: {len(m.boxes)}",
        "mtllib modelo.mtl",
    ]
    for v in verts:
        lines.append(f"v {v[0]:.3f} {v[1]:.3f} {v[2]:.3f}")

    current = None
    materials = {
        "base": "millwork",
        "side": "millwork",
        "back": "millwork",
        "shelf": "millwork",
        "crown": "millwork",
        "stair-cab": "millwork",
        "fire-surround": "stone",
        "mantel": "stone",
        "firebox": "black",
        "tv-niche": "black",
        "tv": "black",
        "tread": "wood",
        "riser": "millwork",
    }
    face_idx = 0
    # regroup by material
    by_mat: dict[str, list[tuple[int, int, int, int]]] = {}
    for gname, a, b in groups:
        mat = materials.get(gname, "millwork")
        by_mat.setdefault(mat, []).extend(faces[a:b])

    for mat, flist in by_mat.items():
        lines.append(f"usemtl {mat}")
        lines.append(f"g {mat}")
        for f in flist:
            lines.append(f"f {f[0]} {f[1]} {f[2]} {f[3]}")

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    mtl = Path(str(path)[:-4] + ".mtl")
    mtl.write_text(
        "\n".join(
            [
                "newmtl millwork",
                "Kd 0.95 0.93 0.88",
                "Ka 0.2 0.2 0.2",
                "",
                "newmtl stone",
                "Kd 0.82 0.78 0.72",
                "",
                "newmtl black",
                "Kd 0.08 0.08 0.08",
                "",
                "newmtl wood",
                "Kd 0.69 0.54 0.38",
                "",
            ]
        ),
        encoding="utf-8",
    )


def export_scad(m: Model, path: Path) -> None:
    s = m.spec
    lines = [
        "// Marcenaria embutida — modelo paramétrico (mm)",
        "// Abrir no OpenSCAD: https://openscad.org/",
        "// Dimensões estimadas a partir de fotografia.",
        "",
        f"ceiling = {s.ceiling};",
        f"left_w = {s.left_w};",
        f"center_w = {s.center_w};",
        f"right_w = {s.right_w};",
        f"stair_w = {s.stair_w};",
        f"base_h = {s.base_h};",
        f"depth_base = {s.depth_base};",
        f"depth_upper = {s.depth_upper};",
        f"depth_fireplace = {s.depth_fireplace};",
        f"panel = {s.panel};",
        "",
        "module box(x, y, z, dx, dy, dz) {",
        "    translate([x, y, z]) cube([dx, dy, dz]);",
        "}",
        "",
        "union() {",
    ]
    colors = {
        "fire-surround": [0.82, 0.78, 0.72],
        "mantel": [0.88, 0.85, 0.78],
        "firebox": [0.08, 0.08, 0.08],
        "tv": [0.05, 0.05, 0.05],
        "tv-niche": [0.15, 0.15, 0.15],
        "tread": [0.69, 0.54, 0.38],
        "riser": [0.95, 0.93, 0.88],
    }
    # group boxes by color
    from collections import defaultdict

    grouped: dict[str, list] = defaultdict(list)
    for b in m.boxes:
        grouped[b[6]].append(b)

    default_c = [0.95, 0.93, 0.88]
    for g, blist in grouped.items():
        c = colors.get(g, default_c)
        lines.append(f"    color({c}) union() {{")
        for x, z, y, dx, dy, dz, _ in blist:
            if dx <= 0 or dy <= 0 or dz <= 0:
                continue
            lines.append(f"        box({x:.2f}, {y:.2f}, {z:.2f}, {dx:.2f}, {dy:.2f}, {dz:.2f});")
        lines.append("    }")
    lines.append("}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def export_csv(m: Model, path: Path) -> None:
    s = m.spec
    rows = [
        ["item", "valor_mm", "valor_cm", "notas"],
        ["pe_direito", s.ceiling, s.ceiling / 10, "estimado 9'-0\""],
        ["largura_coluna_esquerda", s.left_w, s.left_w / 10, "4 vãos abertos + base"],
        ["largura_centro", s.center_w, s.center_w / 10, "lareira + nicho TV"],
        ["largura_coluna_direita", s.right_w, s.right_w / 10, "3 vãos abertos + base"],
        ["largura_sob_escada", s.stair_w, s.stair_w / 10, "3 portas"],
        ["largura_total", m.total_w, m.total_w / 10, ""],
        ["altura_base", s.base_h, s.base_h / 10, "soco + gaveta + 2 portas"],
        ["altura_gaveta", s.drawer_h, s.drawer_h / 10, ""],
        ["vao_lareira_l", s.firebox_w, s.firebox_w / 10, ""],
        ["vao_lareira_h", s.firebox_h, s.firebox_h / 10, ""],
        ["tv_l", s.tv_w, s.tv_w / 10, "classe 65\""],
        ["tv_h", s.tv_h, s.tv_h / 10, ""],
        ["profundidade_base", s.depth_base, s.depth_base / 10, ""],
        ["profundidade_prateleiras", s.depth_upper, s.depth_upper / 10, ""],
        ["profundidade_lareira", s.depth_fireplace, s.depth_fireplace / 10, ""],
        ["espessura_painel", s.panel, s.panel / 10, "MDF 18/19 mm"],
        ["espelho_escada", s.rise, s.rise / 10, ""],
        ["piso_escada", s.run, s.run / 10, ""],
        ["n_prateleiras_esq", s.n_shelves_left, "", "vãos abertos"],
        ["n_prateleiras_dir", s.n_shelves_right, "", "vãos abertos"],
        ["n_portas_escada", s.n_stair_doors, "", ""],
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)


def export_isometric(m: Model, path: Path) -> None:
    """Vista oblíqua 2.5D com faces ordenadas (painter's algorithm)."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon

    pal = {
        "base": "#f4f0e8",
        "side": "#efebe3",
        "back": "#e6e1d7",
        "shelf": "#e7e2d8",
        "crown": "#efebe3",
        "stair-cab": "#f4f0e8",
        "fire-surround": "#d4cdc0",
        "mantel": "#e4dfd4",
        "firebox": "#1a1a1a",
        "tv-niche": "#2a2a2a",
        "tv": "#111111",
        "tread": "#b08962",
        "riser": "#f4f1ea",
    }
    shade_right = {
        "base": "#e4dfd4",
        "side": "#d9d3c8",
        "back": "#d0cbbf",
        "shelf": "#d8d2c6",
        "crown": "#d9d3c8",
        "stair-cab": "#e4dfd4",
        "fire-surround": "#c4bdb0",
        "mantel": "#d4cec2",
        "firebox": "#111",
        "tv-niche": "#1a1a1a",
        "tv": "#000",
        "tread": "#9a734d",
        "riser": "#e4dfd4",
    }
    shade_top = {
        "base": "#fffcf6",
        "side": "#f7f3eb",
        "back": "#f0ebe3",
        "shelf": "#f3eee6",
        "crown": "#fffcf6",
        "stair-cab": "#fffcf6",
        "fire-surround": "#e8e2d6",
        "mantel": "#f2ece2",
        "firebox": "#222",
        "tv-niche": "#333",
        "tv": "#1a1a1a",
        "tread": "#c4a07a",
        "riser": "#fffcf6",
    }

    k = 0.38  # fator de profundidade

    def proj(x, y, z):
        return x + k * y, z + 0.42 * k * y

    faces = []  # (depth, verts, color)

    for x, z, y, dx, dy, dz, g in m.boxes:
        if dx <= 0 or dy <= 0 or dz <= 0:
            continue
        x0, x1 = x, x + dx
        y0, y1 = y, y + dy
        z0, z1 = z, z + dz
        cf = pal.get(g, "#f4f0e8")
        cr = shade_right.get(g, cf)
        ct = shade_top.get(g, cf)
        # frente (y = y1)
        faces.append((y1 + 0.01, [proj(x0, y1, z0), proj(x1, y1, z0), proj(x1, y1, z1), proj(x0, y1, z1)], cf))
        # direita (x = x1)
        faces.append((y1 * 0.5 + y0 * 0.5, [proj(x1, y0, z0), proj(x1, y1, z0), proj(x1, y1, z1), proj(x1, y0, z1)], cr))
        # topo (z = z1)
        faces.append((y1 * 0.5 + y0 * 0.5 + 0.002, [proj(x0, y0, z1), proj(x1, y0, z1), proj(x1, y1, z1), proj(x0, y1, z1)], ct))

    faces.sort(key=lambda t: t[0])

    fig, ax = plt.subplots(figsize=(18, 8), dpi=140)
    fig.patch.set_facecolor("#f3f1ec")
    ax.set_facecolor("#f3f1ec")
    for _, verts, color in faces:
        ax.add_patch(
            Polygon(
                verts,
                closed=True,
                facecolor=color,
                edgecolor="#6a655c",
                linewidth=0.25,
            )
        )
    ax.set_aspect("equal")
    ax.autoscale()
    ax.axis("off")
    ax.set_title("Modelo 3D — vista oblíqua (mm)", fontsize=12, pad=10)
    fig.tight_layout()
    fig.savefig(path, dpi=140, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)


def main() -> None:
    m = build()
    export_dxf(m, OUT / "01-elevacao-frontal.dxf")
    export_planta_dxf(m, OUT / "02-planta.dxf")
    export_corte_dxf(m, OUT / "03-corte-AA.dxf")
    export_svg(m, OUT / "elevacao.svg")
    export_png(m, OUT / "elevacao.png")
    export_isometric(m, OUT / "isometrica.png")
    export_obj(m, OUT / "modelo-3d.obj")
    export_scad(m, OUT / "modelo-3d.scad")
    export_csv(m, OUT / "cotas.csv")
    print(f"Gerado em {OUT}")
    print(f"  largura total: {m.total_w:.0f} mm")
    print(f"  altura:        {m.spec.ceiling:.0f} mm")
    print(f"  caixas 3D:     {len(m.boxes)}")


if __name__ == "__main__":
    main()
