"""Generate docs/status/vnext-design.html (MOTAR vNext design: perception, world model, safety filter).

    python tools/build_vnext_design_page.py           # write the page
    python tools/build_vnext_design_page.py --check   # exit 1 if the committed page differs from the record
    python tools/build_vnext_design_page.py --svg DIR # also write the four figures as standalone SVG files to DIR

Every number on the page comes from docs/status/data/vnext_design_2026-11-30.json, where each value names its source
(code default, committed JSON/CSV record or a quoted line of a committed prose record).
tests/test_vnext_design_page.py re-derives each value from its source and checks that the page shows no other number.
The only numbers typed here are layout (coordinates, sizes, colours) and schematic drawing positions.
"""
import html
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'docs/status/data/vnext_design_2026-11-30.json'
PAGE = ROOT / 'docs/status/vnext-design.html'

# Site colour tokens (docs/status/publication.css) and two quiet washes for schematic fills.
INK, MUTED, BLUE, TEAL, RULE, WASH, PAPER = '#172b3a', '#526573', '#28648d', '#217f75', '#ced8de', '#eef3f5', '#fff'
ACCENT = '#8d432d'                       # publication.css .status-hold; at most one element per figure
EDGE = '#9fb2bf'                         # box border (between --rule and --muted)
TEAL_WASH, BLUE_WASH, ACCENT_WASH = '#e3f1ee', '#e4eef5', '#f6e9e4'
FONT = "'Liberation Sans', Arial, Helvetica, sans-serif"
W = 960                                  # figure canvas width (viewBox units)
TITLE, SUB, HEAD, BODY, SMALL, TAG = 32, 21, 24, 22, 20, 15

NAV = ('<a href="index.html"><span lang="en">Overview</span><span lang="ko">개요</span></a>'
       '<a href="vnext-design.html"><span lang="en">vNext design</span><span lang="ko">vNext 설계</span></a>'
       '<a href="field-2026-11-26.html"><span lang="en">Field data</span><span lang="ko">현장 데이터</span></a>'
       '<a href="archive-2026-12-09.html"><span lang="en">Policy F</span><span lang="ko">Policy F</span></a>'
       '<a href="figures.html"><span lang="en">Figures</span><span lang="ko">그림</span></a>'
       '<a href="evidence.html"><span lang="en">Evidence</span><span lang="ko">근거</span></a>')
LANG_SWITCH = ('<div class="lang-switch" role="group" aria-label="Language · 언어">'
               '<button type="button" data-lang-set="en" aria-pressed="false">EN</button>'
               '<span class="sep" aria-hidden="true">|</span>'
               '<button type="button" data-lang-set="ko" aria-pressed="false">한국어</button></div>')


class LayoutError(ValueError):
    pass


# Advance widths (1/1000 em) of Liberation Sans / Arial, used only to refuse text that would overflow its box.
_WIDTHS = {' ': 278, '!': 278, '"': 355, '#': 556, '%': 889, '&': 667, "'": 191, '(': 333, ')': 333, '*': 389,
           '+': 584, ',': 278, '-': 333, '.': 278, '/': 278, ':': 278, ';': 278, '<': 584, '=': 584, '>': 584,
           '?': 556, '[': 278, ']': 278, '_': 556, '|': 260, '~': 584, '–': 556, '—': 1000,
           '−': 584, '×': 584, '·': 333, '≤': 549, '≥': 549, '→': 1000, '°': 400,
           '̂': 0, '…': 1000, '✓': 800, '✗': 800, '’': 222}
for _c, _w in zip('ABCDEFGHIJKLMNOPQRSTUVWXYZ',
                  (667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667,
                   611, 722, 667, 944, 667, 667, 611)):
    _WIDTHS[_c] = _w
for _c, _w in zip('abcdefghijklmnopqrstuvwxyz',
                  (556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500,
                   278, 556, 500, 722, 500, 500, 500)):
    _WIDTHS[_c] = _w
for _c in '0123456789':
    _WIDTHS[_c] = 556

_TAGS = re.compile(r'(</?(?:b|sub|m)>)')


def segments(s):
    """Mini markup: <b>bold</b>, <sub>subscript</sub>, <m>muted</m>. Returns [(text, bold, sub, muted)]."""
    out, bold, sub, muted = [], False, False, False
    for part in _TAGS.split(s):
        if part in ('<b>', '</b>'):
            bold = part == '<b>'
        elif part in ('<sub>', '</sub>'):
            sub = part == '<sub>'
        elif part in ('<m>', '</m>'):
            muted = part == '<m>'
        elif part:
            out.append((part, bold, sub, muted))
    return out


def text_width(s, size, bold=False, spacing=0.0):
    total = 0.0
    for t, b, sub, _ in segments(s):
        k = size * (0.72 if sub else 1.0) * (1.07 if (b or bold) else 1.0) / 1000.0
        total += sum(_WIDTHS.get(ch, 600) for ch in t) * k + spacing * len(t)
    return total


def plain(s):
    return _TAGS.sub('', s)


def n(v):
    s = f'{v:.1f}'
    return s[:-2] if s.endswith('.0') else s


class Fig:
    def __init__(self, pid, h, title, desc):
        self.pid, self.h, self.title, self.desc, self.parts = pid, h, title, desc, []

    def rect(self, x, y, w, h, fill=PAPER, stroke=EDGE, sw=2, dash=None, opacity=None):
        d = f' stroke-dasharray="{dash}"' if dash else ''
        o = f' fill-opacity="{opacity}"' if opacity is not None else ''
        self.parts.append(f'<rect x="{n(x)}" y="{n(y)}" width="{n(w)}" height="{n(h)}" fill="{fill}"{o} '
                          f'stroke="{stroke}" stroke-width="{n(sw)}"{d}/>')

    def line(self, x1, y1, x2, y2, stroke=MUTED, sw=2, dash=None, arrow=None):
        d = f' stroke-dasharray="{dash}"' if dash else ''
        m = f' marker-end="url(#{self.pid}-{arrow})"' if arrow else ''
        self.parts.append(f'<line x1="{n(x1)}" y1="{n(y1)}" x2="{n(x2)}" y2="{n(y2)}" stroke="{stroke}" '
                          f'stroke-width="{n(sw)}"{d}{m}/>')

    def arrow(self, x1, y1, x2, y2, stroke=MUTED, sw=2.4, dash=None):
        self.line(x1, y1, x2, y2, stroke, sw, dash,
                  arrow={ACCENT: 'accent', TEAL: 'teal'}.get(stroke, 'arr'))

    def path(self, d, stroke=MUTED, sw=2, fill='none', dash=None):
        da = f' stroke-dasharray="{dash}"' if dash else ''
        self.parts.append(f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{n(sw)}"{da}/>')

    def circle(self, x, y, r, fill=INK, stroke='none', sw=0):
        self.parts.append(f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(r)}" fill="{fill}" stroke="{stroke}" '
                          f'stroke-width="{n(sw)}"/>')

    def text(self, x, y, s, size=BODY, bold=False, fill=INK, anchor='start', maxw=None, spacing=None):
        width = text_width(s, size, bold, spacing or 0.0)
        if maxw is not None and width > maxw:
            raise LayoutError(f'{self.pid}: {plain(s)!r} needs {width:.0f} > {maxw:.0f}')
        attrs = f' font-size="{size}"'
        if bold:
            attrs += ' font-weight="700"'
        if fill != INK:
            attrs += f' fill="{fill}"'
        if anchor != 'start':
            attrs += f' text-anchor="{anchor}"'
        if spacing:
            attrs += f' letter-spacing="{n(spacing)}"'
        body = ''
        for t, b, sub, muted in segments(s):
            a = ''
            if b and not bold:
                a += ' font-weight="700"'
            if sub:
                a += ' baseline-shift="sub" font-size="72%"'
            if muted:
                a += f' fill="{MUTED}"'
            body += f'<tspan{a}>{html.escape(t, quote=False)}</tspan>' if a else html.escape(t, quote=False)
        self.parts.append(f'<text x="{n(x)}" y="{n(y)}"{attrs}>{body}</text>')
        return width

    def lines(self, x, y, rows, size=BODY, lh=None, maxw=None, **kw):
        lh = lh or round(size * 1.32)
        for i, row in enumerate(rows):
            self.text(x, y + i * lh, row, size=size, maxw=maxw, **kw)
        return y + (len(rows) - 1) * lh

    def tag(self, x, y, label, stroke=MUTED, w=None):
        """Verdict-style tag: hairline box, uppercase bold text. y = box top. Returns the box width."""
        tw = text_width(label.upper(), TAG, True, 0.9)
        bw = w or tw + 16
        if tw + 12 > bw:
            raise LayoutError(f'{self.pid}: tag {label!r} too wide')
        self.rect(x, y, bw, 26, fill=PAPER, stroke=stroke, sw=1.5)
        self.text(x + bw / 2, y + 18.5, label.upper(), size=TAG, bold=True, anchor='middle', spacing=0.9)
        return bw

    def box(self, x, y, w, h, head, rows=(), fill=PAPER, stroke=EDGE, sw=2, dash=None, size=SMALL, center=True,
            head_size=HEAD, lh=None):
        self.rect(x, y, w, h, fill=fill, stroke=stroke, sw=sw, dash=dash)
        lh = lh or round(size * 1.3)
        block = head_size + (len(rows) * lh if rows else 0)
        top = y + (h - block) / 2 + head_size * 0.8
        cx, anchor, tx = (x + w / 2, 'middle', x + w / 2) if center else (x + 16, 'start', x + 16)
        self.text(tx, top, head, size=head_size, bold=True, anchor=anchor, maxw=w - 20)
        for i, r in enumerate(rows):
            self.text(tx, top + 6 + (i + 1) * lh, r, size=size, fill=MUTED, anchor=anchor, maxw=w - 20)

    def svg(self):
        p = self.pid
        defs = (f'<defs><marker id="{p}-arr" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6" '
                f'markerHeight="6" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{MUTED}"/></marker>'
                f'<marker id="{p}-accent" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6" markerHeight="6" '
                f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{ACCENT}"/></marker>'
                f'<marker id="{p}-teal" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6" markerHeight="6" '
                f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{TEAL}"/></marker>'
                f'<pattern id="{p}-hatch" width="9" height="9" patternUnits="userSpaceOnUse" '
                f'patternTransform="rotate(45)"><rect width="9" height="9" fill="#e7ecef"/>'
                f'<line x1="0" y1="0" x2="0" y2="9" stroke="#b4c1c9" stroke-width="3"/></pattern></defs>')
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {self.h}" width="{W}" height="{self.h}" '
                f'role="img" aria-labelledby="{p}-title {p}-desc" font-family="{FONT}" fill="{INK}">'
                f'<title id="{p}-title">{html.escape(self.title)}</title>'
                f'<desc id="{p}-desc">{html.escape(self.desc)}</desc>{defs}'
                f'<rect width="{W}" height="{self.h}" fill="{PAPER}"/>' + ''.join(self.parts) + '</svg>')


def quad(f, x, y, s=1.0, color=INK):
    """Small top-view quadrotor icon (schematic)."""
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        f.line(x, y, x + dx * 9 * s, y + dy * 9 * s, stroke=color, sw=2.4 * s)
        f.circle(x + dx * 10 * s, y + dy * 10 * s, 5.5 * s, fill=PAPER, stroke=color, sw=2 * s)
    f.circle(x, y, 5 * s, fill=color)


# ----------------------------------------------------------------------------------------------------------------------
def fig_mission(D):
    f = Fig('m', 950, 'Mission and outcome rules of MOTAR vNext (schematic)',
            f'Modes SEARCH, CONFIRM ({D("track_confirm_hits")} of {D("track_confirm_window")} frames), OBSERVE '
            f'({D("observe_band_m")} m), FINAL, STOP-HOLD (stop target {D("stop_target_d_star_m")} m). Outcomes '
            f'in priority order: CRASH (any obstacle), TARGET_COLLISION (centre distance at most '
            f'{D("outcome_target_collision_r_m")} m), OUT_OF_BOUNDS, SUCCESS (stopped at most {D("outcome_success_r_m")} m, held {D("outcome_hold_s")} s, '
            f'target in view), SAFE_MISS ({D("outcome_success_r_m")} to {D("outcome_safe_miss_r_m")} m, not closing), '
            f'TIMEOUT. '
            f'Contact ({D("outcome_target_collision_r_m")} to {D("outcome_contact_r_m")} m) is reported, not a failure.')
    f.text(24, 46, 'Mission and outcome rules', TITLE, bold=True, maxw=912)
    f.text(24, 80, 'One episode, from search to a rule-based stop (schematic)', SUB, fill=MUTED, maxw=912)
    modes = [('SEARCH', ['look behind', 'obstacles']),
             ('CONFIRM', ['detected in', f'{D("track_confirm_hits")} of {D("track_confirm_window")} frames']),
             ('OBSERVE', [f'{D("observe_band_m")} m', 'standoff']),
             ('FINAL', ['slow', 'approach']),
             ('STOP-HOLD', ['stop at', f'≤ {D("stop_target_d_star_m")} m'])]
    bw, gap, x0, y0 = 164, 25, 20, 108
    for i, (name, sub) in enumerate(modes):
        x = x0 + i * (bw + gap)
        last = i == len(modes) - 1
        f.rect(x, y0, bw, 64, fill=TEAL_WASH if last else PAPER, stroke=TEAL if last else EDGE, sw=3 if last else 2)
        f.text(x + bw / 2, y0 + 41, name, 22, bold=True, anchor='middle', maxw=bw - 12)
        f.lines(x + bw / 2, y0 + 96, sub, SMALL, lh=26, fill=MUTED, anchor='middle', maxw=bw + gap - 4)
        if not last:
            f.arrow(x + bw + 3, y0 + 32, x + bw + gap - 3, y0 + 32)

    # distance ruler (centre distance to the target drone)
    f.text(24, 268, 'Centre distance to the target drone', HEAD, bold=True, maxw=912)
    X0, S, y = 64, 840.0, 292
    c, s_, m, d = (D.v('outcome_contact_r_m'), D.v('outcome_success_r_m'), D.v('outcome_safe_miss_r_m'),
                   D.v('stop_target_d_star_m'))
    tc = D.v('outcome_target_collision_r_m')                 # D-2026-12-04-3; (tc, c] = contact flag (D-2026-12-04-2)
    bands = [(0.0, tc, ACCENT_WASH, ACCENT, ['COLLISION'], 'fail'), (tc, c, PAPER, EDGE, ['con-', 'tact'], None),
             (c, s_, TEAL_WASH, TEAL, ['SUCCESS'], 'stop + hold'), (s_, m, BLUE_WASH, BLUE, ['SAFE', 'MISS'], None)]
    for a, b, fill, stroke, words, note in bands:
        xa, xb = X0 + a * S, X0 + b * S
        f.rect(xa, y, xb - xa, 74, fill=fill, stroke=stroke, sw=2.5 if stroke == ACCENT else 2)
        if len(words) == 1:
            xr = min(xb, X0 + d * S) if a < d < b else xb      # keep the label clear of the stop-target line
            f.text((xa + xr) / 2, y + 33, words[0], 21, bold=True, anchor='middle', maxw=xr - xa - 8)
            f.text((xa + xr) / 2, y + 60, note, 18, fill=MUTED, anchor='middle', maxw=xr - xa - 8)
        else:
            f.lines((xa + xb) / 2, y + 31, words, 20, lh=25, bold=True, anchor='middle', maxw=xb - xa - 8)
    xm = X0 + m * S
    f.rect(xm, y, X0 + S - xm, 74, fill=PAPER, stroke=RULE, sw=1.5, dash='6 5')
    f.text((xm + X0 + S) / 2, y + 44, 'too far', 18, fill=MUTED, anchor='middle', maxw=X0 + S - xm - 8)
    quad(f, 34, y + 37, 1.0)
    f.text(34, y + 100, 'target', 18, fill=MUTED, anchor='middle')
    for key in ('outcome_target_collision_r_m', 'outcome_contact_r_m', 'outcome_success_r_m', 'outcome_safe_miss_r_m'):
        xx = X0 + D.v(key) * S
        f.line(xx, y + 74, xx, y + 86, stroke=INK, sw=2)
        f.text(xx, y + 108, f'{D(key)} m', SMALL, anchor='middle')
    xd = X0 + d * S
    f.line(xd, y - 8, xd, y + 86, stroke=INK, sw=3, dash='7 5')
    f.text(xd, y + 108, f'{D("stop_target_d_star_m")} m', SMALL, bold=True, anchor='middle')
    f.text(xd, y + 134, 'stop target', 18, fill=MUTED, anchor='middle')

    # outcome priority
    f.text(24, 478, 'Outcome, judged every step: the first match wins', HEAD, bold=True, maxw=912)
    rows = [('CRASH', 'any obstacle touched', EDGE),
            ('TARGET_COLLISION', f'target centre ≤ {D("outcome_target_collision_r_m")} m', EDGE),
            ('OUT_OF_BOUNDS', 'left the flight volume', EDGE),
            ('SUCCESS', f'stopped ≤ {D("outcome_success_r_m")} m, held {D("outcome_hold_s")} s, target in view',
             TEAL),
            ('SAFE_MISS', f'the same at {D("outcome_success_r_m")}–{D("outcome_safe_miss_r_m")} m, not closing',
             BLUE),
            ('TIMEOUT', 'time ran out', EDGE)]
    top = 500
    f.arrow(38, top + 8, 38, top + 6 * 50 - 14, stroke=MUTED, sw=2.4)
    f.text(30, top + 6 * 50 + 12, 'lower', 16, fill=MUTED, anchor='start')
    f.text(30, top - 2, 'higher', 16, fill=MUTED, anchor='start')
    for i, (word, desc, stroke) in enumerate(rows):
        yy = top + 6 + i * 50
        f.rect(64, yy, 232, 40, fill=PAPER, stroke=stroke, sw=2.5 if stroke != EDGE else 1.5)
        f.text(180, yy + 27, word, 19, bold=True, anchor='middle', maxw=224)
        f.text(318, yy + 28, desc, BODY, maxw=620)
    # the two user rules
    for i, rule in enumerate(['A miss is a miss of the target only. Obstacles are always avoided.',
                              'No stop through a wall: the target must be in view, with a clear line of sight.']):
        yy = 850 + i * 46
        f.rect(24, yy - 26, 5, 34, fill=BLUE, stroke=BLUE, sw=0)
        f.text(42, yy, rule, BODY, maxw=900)
    return f


def fig_perception(D):
    f = Fig('p', 1130, 'Figure 1. MOTAR vNext perception (schematic)',
            f'OAK-D RGB {D("rgb_width_px")} x {D("rgb_height_px")} and aligned depth, VIO (OpenVINS to PX4 EKF2). '
            f'Depth classes VALID {D("depth_min_m")}-{D("depth_far_m")} m, FAR, INVALID (never free), FLOOR. '
            f'Detector (simulation: emulator, the only ground-truth entry), range r = fx * {D("box_width_ref_m")} m / w, '
            f'constant-velocity track confirmed {D("track_confirm_hits")} of {D("track_confirm_window")}. '
            f'Intrinsics fx {D("intrinsics_fx")} fy {D("intrinsics_fy")} cx {D("intrinsics_cx")} cy '
            f'{D("intrinsics_cy")} (MEASURED); latency p50 {D("latency_p50_ms")} ms, p95 {D("latency_p95_ms")} ms '
            f'(MEASURED, {D("latency_steps")} steps); mount {D("mount_pitch_up_deg")} deg up (ESTIMATED); PX4 '
            f'{D("px4_version")} (MEASURED).')
    f.text(24, 46, '1 · Perception', TITLE, bold=True, maxw=912)
    f.text(24, 80, 'One forward camera and VIO, turned into a map and a target track (schematic)', SUB, fill=MUTED,
           maxw=912)
    cols = {'L': 24, 'M': 335, 'R': 646}
    cw = 290
    cx = {k: v + cw / 2 for k, v in cols.items()}
    for k, head in (('L', 'GEOMETRY'), ('M', 'EGO MOTION'), ('R', 'TARGET')):
        f.text(cx[k], 120, head, 17, bold=True, fill=MUTED, anchor='middle', spacing=1.5, maxw=cw)
    # row A: inputs
    yA, hA = 134, 76
    f.box(cols['L'], yA, cw, hA, 'OAK-D depth', ['aligned to RGB'])
    f.box(cols['M'], yA, cw, hA, 'VIO', ['OpenVINS → PX4 EKF2'])
    f.box(cols['R'], yA, cw, hA, 'OAK-D RGB', [f'{D("rgb_width_px")} × {D("rgb_height_px")}'])
    yB = 246
    for k in cols:
        f.arrow(cx[k], yA + hA + 2, cx[k], yB - 3)
    # L: depth classes
    hB = 318
    f.rect(cols['L'], yB, cw, hB)
    f.text(cx['L'], yB + 36, 'Depth classes', HEAD, bold=True, anchor='middle', maxw=cw - 20)
    classes = [(f'<b>VALID</b> {D("depth_min_m")}–{D("depth_far_m")} m', 'free ray, occupied end'),
               (f'<b>FAR</b> > {D("depth_far_m")} m', f'free up to {D("depth_far_m")} m only'),
               ('<b>INVALID</b> (no depth)', 'never clears space'),
               ('<b>FLOOR</b> (by height)', 'not an obstacle')]
    for i, (a, b) in enumerate(classes):
        yy = yB + 82 + i * 62
        f.text(cols['L'] + 18, yy, a, SMALL, maxw=cw - 30)
        f.text(cols['L'] + 18, yy + 26, b, SMALL, fill=MUTED, maxw=cw - 30)
    # M: ego state
    hM = 170
    f.box(cols['M'], yB, cw, hM, 'Ego state', ['pose and velocity', f'jump > {D("vio_jump_m")} m:',
                                               'rebuild map, HOLD'], lh=27)
    # R: detector, ground-truth boundary, range, track, mode machine
    hD = 112
    f.box(cols['R'], yB, cw, hD, 'Detector', ['real: RGB box detector', 'sim: detector emulator'], lh=27)
    yG = yB + hD + 34
    f.line(cols['R'] - 8, yG, cols['R'] + cw + 8, yG, stroke=ACCENT, sw=3, dash='10 6')
    f.text(cols['R'] + 4, yG - 9, 'ground truth stops here', 17, bold=True, maxw=cw - 52)
    f.text(cols['R'] + 4, yG + 22, 'nothing below sees it', 17, fill=MUTED, maxw=cw - 52)
    yC = yG + 46
    f.arrow(cols['R'] + cw - 30, yB + hD + 2, cols['R'] + cw - 30, yC - 3)
    hC = 104
    f.box(cols['R'], yC, cw, hC, 'Range from box size',
          [f'range = f<sub>x</sub> · {D("box_width_ref_m")} m / w', 'w = box width in pixels'], lh=28)
    yT = yC + hC + 30
    f.arrow(cx['R'], yC + hC + 2, cx['R'], yT - 3)
    hT = 104
    f.box(cols['R'], yT, cw, hT, 'Track', ['constant-velocity KF',
                                           f'confirmed: {D("track_confirm_hits")} of {D("track_confirm_window")} '
                                           f'frames'], lh=28)
    yE = yT + hT + 30
    f.arrow(cx['R'], yT + hT + 2, cx['R'], yE - 3)
    hE = 84
    f.box(cols['R'], yE, cw, hE, 'Mode machine', ['SEARCH … STOP-HOLD'])
    f.box(cols['L'], yE, cw, hE, 'Local 3D map', ['→ Figure 2'])
    f.arrow(cx['L'], yB + hB + 2, cx['L'], yE - 3)
    # ego bus: pose to the map, the track and the mode machine
    xb = cx['M']
    f.line(xb, yB + hM, xb, yE + hE / 2, stroke=MUTED, sw=2.4)
    f.arrow(xb, yE + hE / 2, cols['L'] + cw + 3, yE + hE / 2)
    f.arrow(xb, yE + hE / 2, cols['R'] - 3, yE + hE / 2)
    f.arrow(xb, yT + hT / 2, cols['R'] - 3, yT + hT / 2)
    f.circle(xb, yT + hT / 2, 4, fill=MUTED)
    f.circle(xb, yE + hE / 2, 4, fill=MUTED)
    f.text(xb + 10, yB + hM + 34, 'pose', 18, fill=MUTED)

    # vehicle facts
    yF = yE + hE + 44
    f.line(24, yF - 20, 936, yF - 20, stroke=RULE, sw=1.5)
    f.text(24, yF + 12, 'Vehicle facts used by the simulation', HEAD, bold=True, maxw=912)
    facts = [('MEASURED', [f'RGB intrinsics from the factory EEPROM ({D("rgb_width_px")} × '
                           f'{D("rgb_height_px")}):',
                 f'f<sub>x</sub> {D("intrinsics_fx")} · f<sub>y</sub> {D("intrinsics_fy")} · '
                 f'c<sub>x</sub> {D("intrinsics_cx")} · c<sub>y</sub> {D("intrinsics_cy")} px']),
             ('MEASURED', [f'Capture → result latency: p50 {D("latency_p50_ms")} ms, p95 {D("latency_p95_ms")} ms',
                           f'({D("latency_steps")} steps, vehicle computer)']),
             ('ESTIMATED', [f'Camera axis about {D("mount_pitch_up_deg")}° above the flight-controller axis']),
             ('MEASURED', [f'Flight-controller firmware: PX4 {D("px4_version")}'])]
    yy = yF + 46
    for label, rows in facts:
        f.tag(24, yy - 19, label, w=132)
        f.lines(172, yy, rows, BODY, lh=29, maxw=764)
        yy += 29 * len(rows) + 16
    if yy > f.h:
        raise LayoutError(f'perception figure too short: {yy} > {f.h}')
    return f


def fig_world_model(D):
    f = Fig('w', 1355, 'Figure 2. MOTAR vNext world model and memory (schematic)',
            f'Explicit local 3D map: {D("map_voxel_m")} m voxels, {D("map_dims")} = {D("map_extent_m")} m ring '
            f'buffer, classes free, occupied, unknown, stale (after {D("map_stale_s")} s), dynamic; frame buffer '
            f'{D("frame_buffer_s")} s for re-pose after VIO jumps. Presence belief lowered only by detector misses '
            f'with a clear line of sight ({D("belief_cell_m")} m cells; occluder map {D("occluder_cell_m")} m). '
            f'Predictions never used for safety. Alternative S compared in X3/X4. X1 sealed run '
            f'{D("x1_status")}: inside {D("x1_primary_r_m")} m, all {D("x1_stage_a_cells")} map configurations '
            f'{D("x1_stage_a_ff_points")} of {D("x1_stage_a_points")} points, {D("x1_stage_a_event_episodes")} of '
            f'{D("x1_stage_a_episodes")} episodes; known-bad controls unknown = free {D("x1_ctrl_unknown_pct")} %, '
            f'{D("filter_free_sphere_m")} m free sphere {D("x1_ctrl_fs60_pct")} %; Stage B {D("x1_stage_b_label")}.')
    f.text(24, 46, '2 · World model and memory', TITLE, bold=True, maxw=912)
    f.text(24, 80, 'What the vehicle remembers, kept apart from what it predicts (schematic)', SUB, fill=MUTED,
           maxw=912)
    # ---- left panel: local 3D map (top view)
    px, py, pw, ph = 24, 104, 540, 588
    f.rect(px, py, pw, ph, stroke=EDGE)
    f.text(px + 20, py + 38, 'Explicit local 3D map (R)', HEAD, bold=True, maxw=pw - 40)
    f.text(px + 20, py + 66, 'top view of the ring buffer around the vehicle', SMALL, fill=MUTED, maxw=pw - 40)
    gx, gy, cs, nc = px + 22, py + 88, 32, 11
    vc, vr = 5, 8                                   # vehicle cell (schematic)
    occ = {(3, 3), (3, 4), (8, 3)}
    dyn = {(6, 2)}
    half_fov, rng = 33.0, 7.3                       # schematic wedge, not a measured value

    def blocked(c, r):
        for k in range(1, 40):
            t = k / 40.0
            sx, sy = vc + (c - vc) * t, vr + (r - vr) * t
            cell = (int(math.floor(sx + 0.5)), int(math.floor(sy + 0.5)))
            if cell != (c, r) and (cell in occ or cell in dyn):
                return True
        return False

    for r in range(nc):
        for c in range(nc):
            dx, dy = c - vc, vr - r
            ang = math.degrees(math.atan2(dx, dy)) if (dx or dy) else 0.0
            in_fov = dy > 0 and abs(ang) <= half_fov and math.hypot(dx, dy) <= rng
            if (c, r) in occ:
                fill = INK
            elif (c, r) in dyn:
                fill = TEAL_WASH
            elif (c, r) == (vc, vr) or (in_fov and not blocked(c, r)):
                fill = PAPER
            elif r >= 7 and c <= 3 or r >= 9:
                fill = '#b3c1ca'
            else:
                fill = f'url(#{f.pid}-hatch)'
            f.rect(gx + c * cs, gy + r * cs, cs, cs, fill=fill, stroke='#c9d3d9', sw=1)
    for (c, r) in dyn:
        f.rect(gx + c * cs + 1.5, gy + r * cs + 1.5, cs - 3, cs - 3, fill='none', stroke=TEAL, sw=3)
        quad(f, gx + c * cs + cs / 2, gy + r * cs + cs / 2, 0.62, TEAL)
    vxp, vyp = gx + vc * cs + cs / 2, gy + vr * cs + cs / 2
    for sgn in (-1, 1):
        a = math.radians(half_fov) * sgn
        f.line(vxp, vyp, vxp + math.sin(a) * rng * cs, vyp - math.cos(a) * rng * cs, stroke=BLUE, sw=2.2,
               dash='7 5')
    quad(f, vxp, vyp, 0.8)
    f.rect(gx, gy, nc * cs, nc * cs, fill='none', stroke=MUTED, sw=1.5)
    # legend
    lx, ly = gx + nc * cs + 22, gy + 14
    legend = [('free', PAPER), ('occupied', INK), ('unknown', f'url(#{f.pid}-hatch)'), ('stale', '#b3c1ca'),
              ('dynamic', TEAL_WASH)]
    for i, (word, fill) in enumerate(legend):
        yy = ly + i * 46
        f.rect(lx, yy, 28, 28, fill=fill, stroke=TEAL if word == 'dynamic' else MUTED,
               sw=3 if word == 'dynamic' else 1.5)
        f.text(lx + 38, yy + 21, word, SMALL, maxw=px + pw - lx - 46)
    f.text(lx, ly + 5 * 46 + 16, 'camera', 17, fill=MUTED)
    f.line(lx, ly + 5 * 46 + 30, lx + 60, ly + 5 * 46 + 30, stroke=BLUE, sw=2.2, dash='7 5')
    f.text(lx, ly + 5 * 46 + 54, 'view', 17, fill=MUTED)
    yt = gy + nc * cs + 38
    f.lines(px + 20, yt, [f'{D("map_voxel_m")} m voxels · {D("map_dims")} = {D("map_extent_m")} m',
                          f'stale after {D("map_stale_s")} s → treated as unknown',
                          f'frame buffer {D("frame_buffer_s")} s: re-pose after a VIO jump'],
            SMALL, lh=28, maxw=pw - 40)
    # ---- right panel: presence belief
    bx, bw_ = 588, 348
    f.rect(bx, py, bw_, ph, stroke=EDGE)
    f.text(bx + 20, py + 38, 'Presence belief', HEAD, bold=True, maxw=bw_ - 40)
    f.text(bx + 20, py + 66, 'where can the hidden drone be?', SMALL, fill=MUTED, maxw=bw_ - 40)
    bc, bn = 36, 8
    bgx, bgy = bx + (bw_ - bc * bn) / 2, py + 88
    bvc, bvr = 1, 7
    occl = {(3, 4)}

    def bel_blocked(c, r):
        for k in range(1, 40):
            t = k / 40.0
            cell = (int(math.floor(bvc + (c - bvc) * t + 0.5)), int(math.floor(bvr + (r - bvr) * t + 0.5)))
            if cell != (c, r) and cell in occl:
                return True
        return False

    for r in range(bn):
        for c in range(bn):
            dx, dy = c - bvc, bvr - r
            ang = math.degrees(math.atan2(dx, dy)) if (dx or dy) else 0.0
            in_fov = (dx or dy) and abs(ang - 40.0) <= 26.0 and math.hypot(dx, dy) <= 6.2
            if (c, r) in occl:
                f.rect(bgx + c * bc, bgy + r * bc, bc, bc, fill=INK, stroke='#c9d3d9', sw=1)
                continue
            if in_fov and not bel_blocked(c, r):
                op = 0.06
            elif in_fov:
                op = 0.78
            else:
                op = 0.38
            f.rect(bgx + c * bc, bgy + r * bc, bc, bc, fill=BLUE, stroke='#c9d3d9', sw=1, opacity=op)
    bvx, bvy = bgx + bvc * bc + bc / 2, bgy + bvr * bc + bc / 2
    for a in (14.0, 66.0):
        ra = math.radians(a)
        f.line(bvx, bvy, bvx + math.sin(ra) * 6.2 * bc, bvy - math.cos(ra) * 6.2 * bc, stroke=BLUE, sw=2.2,
               dash='7 5')
    quad(f, bvx, bvy, 0.8)
    f.rect(bgx, bgy, bn * bc, bn * bc, fill='none', stroke=MUTED, sw=1.5)
    ky = bgy + bn * bc + 24
    for i, (op, word) in enumerate(((0.78, 'high'), (0.38, 'prior'), (0.06, 'ruled out'))):
        kx = bx + 20 + i * 106
        f.rect(kx, ky, 22, 22, fill=BLUE, stroke=MUTED, sw=1, opacity=op)
        f.text(kx + 30, ky + 18, word, 17, fill=MUTED, maxw=76)
    f.lines(bx + 20, ky + 60, ['lowered only by a detector miss',
                               'with a clear line of sight;',
                               'depth decides line of sight,',
                               'never presence',
                               f'{D("belief_cell_m")} m cells; occluder map {D("occluder_cell_m")} m'],
            SMALL, lh=27, maxw=bw_ - 36)
    # ---- prediction layer: never used for safety
    yP = py + ph + 34
    f.rect(24, yP, 380, 128, fill=PAPER, stroke=MUTED, sw=2, dash='9 6')
    f.text(44, yP + 36, 'Predictive layer (spec §8)', 22, bold=True, maxw=344)
    f.lines(44, yP + 68, ['what a move would reveal:', 'voxel probability + confidence'], SMALL, lh=27,
            fill=MUTED, maxw=344)
    f.box(560, yP, 376, 52, 'Goal and information scores', head_size=21)
    f.box(560, yP + 76, 376, 52, 'Collision checks, safety filter', head_size=21)
    f.arrow(406, yP + 40, 556, yP + 26)
    f.text(470, yP + 22, 'used', 18, bold=True, anchor='middle')
    f.arrow(406, yP + 88, 556, yP + 102, stroke=ACCENT, sw=2.6)
    mx, my = 481, yP + 95
    f.line(mx - 11, my - 11, mx + 11, my + 11, stroke=ACCENT, sw=3.5)
    f.line(mx - 11, my + 11, mx + 11, my - 11, stroke=ACCENT, sw=3.5)
    f.text(481, yP + 128, 'NEVER', 18, bold=True, anchor='middle')
    # ---- alternative S
    yS = yP + 160
    f.rect(24, yS, 912, 92, fill=WASH, stroke=EDGE, sw=1.5)
    f.lines(44, yS + 36, ['<b>Alternative S:</b> one learned policy with a latent memory (depth CNN + GRU);',
                          'its maps are decoded only in training. <b>X3 and X4</b> compare R with S.'],
            BODY, lh=30, maxw=872)
    # ---- X1 sealed result (reading_amendment2.json, summary.json; wording of addendum 09 P1-1)
    yX = yS + 116
    hX = 348
    f.rect(24, yX, 912, hX, fill=PAPER, stroke=EDGE, sw=2)
    f.text(44, yX + 38, 'X1 memory check: sealed run', 22, bold=True)
    tx = 44 + text_width('X1 memory check: sealed run', 22, True) + 16
    tx += f.tag(tx, yX + 18, D('x1_status'), stroke=INK) + 12
    f.text(tx, yX + 38, 'after results review', 18, fill=MUTED, maxw=936 - tx - 12)
    recs = [x1_pair_label(D, p_) for p_ in D.v('x1_recommended')]
    cav = [x1_pair_label(D, p_) for p_ in D.v('x1_recommended_caveat')]
    rows = [f'primary: false-free rate inside the {D("x1_primary_r_m")} m stopping envelope',
            f'<b>Stage A</b>, all {D("x1_stage_a_cells")} map settings: {D("x1_stage_a_ff_points")} of '
            f'{D("x1_stage_a_points")} obstacle points,',
            f'in {D("x1_stage_a_event_episodes")} of {D("x1_stage_a_episodes")} episodes (episode share up to '
            f'{D("x1_stage_a_share_upper_pct")} %)',
            f'<b>Known-bad controls fail</b>: unknown = free {D("x1_ctrl_unknown_pct")} % '
            f'({D("x1_ctrl_unknown_events")}/{D("x1_ctrl_episodes")} episodes);',
            f'{D("filter_free_sphere_m")} m free sphere {D("x1_ctrl_fs60_pct")} % '
            f'({D("x1_ctrl_fs60_events")}/{D("x1_ctrl_episodes")} episodes)',
            f'<b>Recommended</b> (conservatism and cost only): {recs[0][0]}, then {recs[1][0]}, at {recs[0][1]};',
            f'{cav[0][0]} at {cav[0][1]} with a configuration-space caveat',
            f'<b>Stage B:</b> {D("x1_stage_b_label")}']
    f.lines(44, yX + 74, rows, SMALL, lh=28, maxw=872)
    f.lines(44, yX + 74 + len(rows) * 28 + 6,
            [f'Scope: DECLARED drift; paths at least {D("x1_clear_m")} m from bars; not a collision bound;',
             'filter v2 not tested'], 18, lh=24, fill=MUTED, maxw=872)
    if yX + hX > f.h:
        raise LayoutError('world-model figure too short')
    return f


def x1_text_pairs(D, key):
    labels = [x1_pair_label(D, p_) for p_ in D.v(key)]
    if len(labels) == 1:
        return f'{labels[0][0]} at {labels[0][1]}'
    return ', then '.join(m for m, _ in labels) + f', at {labels[0][1]}'


def x1_pair_label(D, pair):
    """'Mb_d8' -> ('M-b', '78 x 58'). Only the d8 resolution is recommended; any other pair is refused."""
    m, res = pair.split('_')
    if res != 'd' + D('x1_downsample_d8') or not re.fullmatch(r'M[abc]', m):
        raise LayoutError(f'unexpected X1 pair {pair!r}')
    return 'M-' + m[1], D('x1_res_d8_px')


def fig_safety(D):
    f = Fig('s', 2140, 'Figure 3. MOTAR vNext safety filter and command path (schematic)',
            f'S0 riskcap never caps below {D("riskcap_floor_mps")} m/s and keeps the direction. Ladder S0, S0b, R1, '
            f'R2 ({D("filter_latency_s")} s latency rollout), R3, R4 (unknown and stale block, inflation '
            f'{D("filter_inflation_m")} m), R5 (target keep-out {D("target_d_min_m")} m, {D("keepout_final_m")} m in '
            f'FINAL), R6 filter v2 (HARD {D("r6_hard_m")} m, SOFT {D("r6_soft_m")} m, escape at most '
            f'{D("r6_escape_vmax_mps")} m/s, occupied hold {D("r6_occ_hold_s")} s; proposed default, X2-F NOT_RUN), '
            f'ORACLE. Development bench, not a gate: deadlock episodes {D("bench_deadlock_r4")} to '
            f'{D("bench_deadlock_r6")}, successes {D("bench_success_r4")} to {D("bench_success_r6")} of '
            f'{D("bench_episodes")} (oracle {D("bench_success_oracle")}), no crash. '
            f'STOP-HOLD latch at {D("stop_target_d_star_m")} m. Gateway: {D("gw_vxy_max_mps")} m/s, '
            f'{D("gw_vz_max_mps")} m/s, {D("gw_yaw_rate_max_dps")} deg/s, hover after {D("gw_stale_s")} s. PX4 '
            f'{D("px4_version")} SITL smoke 5 COMPLETED.')
    f.text(24, 46, '3 · Safety filter: a backstop, not the pilot', TITLE, bold=True, maxw=912)
    f.text(24, 80, 'Command path, the filter ladder, the stop rule and the gateway clamps (schematic)', SUB,
           fill=MUTED, maxw=912)
    spine = [('Policy or', 'planner A'), ('Safety filter', '(F)'), ('STOP-HOLD', 'latch'), ('Command', 'gateway'),
             ('PX4', D('px4_version'))]
    bw, gap, x0, y0 = 164, 25, 20, 104
    for i, (a, b) in enumerate(spine):
        x = x0 + i * (bw + gap)
        hl = i == 1
        f.rect(x, y0, bw, 76, fill=BLUE_WASH if hl else PAPER, stroke=BLUE if hl else EDGE, sw=3 if hl else 2)
        f.text(x + bw / 2, y0 + 33, a, 21, bold=True, anchor='middle', maxw=bw - 10)
        f.text(x + bw / 2, y0 + 60, b, SMALL, fill=MUTED, anchor='middle', maxw=bw - 10)
        if i < len(spine) - 1:
            f.arrow(x + bw + 3, y0 + 38, x + bw + gap - 3, y0 + 38)
    # ---- why speed alone is not enough
    f.text(24, 236, 'Why speed alone is not enough', HEAD, bold=True, maxw=912)
    for k, (x, head, rows) in enumerate(((24, 'S0 riskcap (current)', ['shortens the arrow, keeps the direction;',
                                                                       f'never below {D("riskcap_floor_mps")} m/s,',
                                                                       'no time-to-collision term']),
                                         (492, 'R1 and above', ['tries other directions and speeds;',
                                                                'takes the clear one nearest',
                                                                'the request']))):
        y = 254
        f.rect(x, y, 444, 250, stroke=EDGE)
        f.text(x + 18, y + 34, head, 22, bold=True, maxw=408)
        f.lines(x + 18, y + 64, rows, SMALL, lh=26, fill=MUTED, maxw=408)
        sy = y + 196
        vx, barx = x + 52, x + 330
        quad(f, vx, sy, 0.8)
        f.circle(barx, sy, 22, fill=INK)
        f.text(barx, sy + 46, 'bar', 17, fill=MUTED, anchor='middle')
        if k == 0:
            f.arrow(vx + 20, sy, barx - 30, sy, stroke=RULE, sw=3, dash='8 6')
            f.arrow(vx + 20, sy, vx + 150, sy, stroke=BLUE, sw=4)
            f.text(vx + 86, sy - 16, 'slower, same line', 17, fill=MUTED, anchor='middle')
        else:
            f.arrow(vx + 20, sy, barx - 30, sy, stroke=RULE, sw=3, dash='8 6')
            f.arrow(vx + 20, sy - 4, barx + 70, sy - 52, stroke=BLUE, sw=4)
            f.text(vx + 236, sy - 62, 'clear direction', 17, fill=MUTED, anchor='middle')
    # ---- ladder
    yL = 548
    f.text(24, yL, 'The ladder: one change at a time', HEAD, bold=True, maxw=912)
    ladder = [('S0', f'riskcap + blind cap {D("blind_cap_mps")} m/s: speed only'),
              ('S0b', 'stopping-distance cap: speed only'),
              ('R1', '+ change direction (candidate headings, speeds)'),
              ('R2', f'+ check the path after {D("filter_latency_s")} s latency, then braking'),
              ('R3', '+ invalid depth counts as a near obstacle'),
              ('R4', f'+ memory: unknown and stale block; inflation {D("filter_inflation_m")} m'),
              ('R5', f'+ target keep-out {D("target_d_min_m")} m, {D("keepout_final_m")} m in FINAL'),
              ('R6', f'filter v2: HARD / SOFT envelopes + escape (below)'),
              ('ORACLE', 'true geometry and true delay (reference only)')]
    for i, (lvl, desc) in enumerate(ladder):
        x = 24 + i * 12
        y = yL + 18 + i * 54
        default = lvl == 'R6'
        f.rect(x, y, 936 - x, 46, fill=BLUE_WASH if default else PAPER, stroke=BLUE if default else EDGE,
               sw=2.5 if default else 1.5)
        f.text(x + 16, y + 31, lvl, 21, bold=True, maxw=100)
        f.text(x + 118, y + 31, desc, 21, maxw=936 - x - 130)
    yN = yL + 18 + len(ladder) * 54 + 18
    f.rect(24, yN - 16, 22, 22, fill=BLUE_WASH, stroke=BLUE, sw=2.5)
    f.text(56, yN + 2, f'proposed default: R6, pending X2-F (NOT_RUN); code default still '
                       f'{D("filter_code_default_level")}', SMALL, fill=MUTED, maxw=860)
    # ---- filter v2 (R6): envelopes around a bar, schematic
    yV = yN + 36
    hV = 318
    f.rect(24, yV, 912, hV, stroke=BLUE, sw=2)
    hard, soft = D.v('r6_hard_m'), D.v('r6_soft_m')
    sc, br = 300.0, 30.0                                     # schematic: px per metre, bar radius in px
    cxb, cyb = 190, yV + 160
    f.circle(cxb, cyb, br + soft * sc, fill=BLUE_WASH, stroke=BLUE, sw=2)
    f.circle(cxb, cyb, br + hard * sc, fill=PAPER, stroke=INK, sw=2.5)
    f.circle(cxb, cyb, br, fill=INK)
    f.text(cxb, cyb + 6, 'bar', 17, bold=True, fill=PAPER, anchor='middle')
    f.text(cxb, yV + 26, f'SOFT {D("r6_soft_m")} m', 18, bold=True, anchor='middle')
    f.text(cxb, cyb + br + 26, f'HARD {D("r6_hard_m")} m', 17, bold=True, anchor='middle')
    vx_, vy_ = cxb + 0.72 * (br + soft * sc), cyb + 0.55 * (br + soft * sc)
    quad(f, vx_, vy_, 0.6)
    f.arrow(vx_ + 12, vy_ + 9, vx_ + 62, vy_ + 47, stroke=TEAL, sw=3.5)
    f.text(vx_ + 66, vy_ + 66, 'escape', 17, bold=True, anchor='start')
    f.text(372, yV + 40, 'Filter v2 (R6)', HEAD, bold=True, maxw=544)
    f.lines(372, yV + 80, [f'HARD {D("r6_hard_m")} m: no candidate enters it',
                           f'SOFT {D("r6_soft_m")} m: inside it, only escapes',
                           f'escape: never reduces clearance, \u2264 {D("r6_escape_vmax_mps")} m/s',
                           f'occupied voxels kept for {D("r6_occ_hold_s")} s',
                           f'mode layer: RECOVER \u2192 HOLD (switch, {D("recover_enable")} by default)'],
            SMALL, lh=31, maxw=544)
    yB = yV + hV + 22
    hB = 176
    f.rect(24, yB, 912, hB, fill=WASH, stroke=EDGE, sw=1.5)
    tw_ = f.tag(44, yB + 18, 'dev, not a gate', stroke=INK)
    f.text(44 + tw_ + 14, yB + 38, f'Bench, {D("bench_episodes")} paired episodes per arm', 20, bold=True,
           maxw=420)
    f.lines(44, yB + 80, [f'deadlock episodes: {D("bench_deadlock_r4")} \u2192 {D("bench_deadlock_r6")}',
                          f'successes: {D("bench_success_r4")} \u2192 {D("bench_success_r6")} of '
                          f'{D("bench_episodes")} (oracle {D("bench_success_oracle")})',
                          'no crash in any arm' if D.v('bench_crash_total') == 0 else 'crash recorded'],
            SMALL, lh=30, maxw=420)
    bars = [('R4', 'bench_success_r4', '#b9c6ce'), ('R6', 'bench_success_r6', BLUE),
            ('R6 oracle', 'bench_success_oracle', PAPER)]
    bx0, bwid = 600, 250.0
    f.text(bx0 - 6, yB + 38, f'successes of {D("bench_episodes")}', 17, fill=MUTED, maxw=330)
    for i, (lab, key, fill) in enumerate(bars):
        yy = yB + 62 + i * 36
        f.text(bx0 - 12, yy + 19, lab, 17, anchor='end', maxw=120)
        f.rect(bx0, yy, bwid, 24, fill='none', stroke=RULE, sw=1)
        f.rect(bx0, yy, bwid * D.v(key) / D.v('bench_episodes'), 24, fill=fill,
               stroke=BLUE if fill != '#b9c6ce' else MUTED, sw=1.5)
        f.text(bx0 + bwid + 10, yy + 19, D(key), 18, bold=True, maxw=60)
    # ---- latch and gateway
    yK = yB + hB + 30
    f.rect(24, yK, 444, 240, stroke=TEAL, sw=2.5)
    f.text(42, yK + 36, 'STOP-HOLD latch', HEAD, bold=True, maxw=408)
    f.text(42, yK + 66, 'stops only if, in the same frame:', SMALL, fill=MUTED, maxw=408)
    for i, row in enumerate(['the detector sees the target', 'its box is not cut by the image edge',
                             f'range − v · t<sub>lat</sub> ≤ {D("stop_target_d_star_m")} m']):
        yy = yK + 104 + i * 36
        f.path(f'M{n(48)},{n(yy - 7)} l6,7 l12,-14', stroke=TEAL, sw=3.5)
        f.text(78, yy, row, SMALL, maxw=380)
    f.text(42, yK + 216, '→ hold; yaw keeps facing the target', SMALL, maxw=408)
    f.rect(492, yK, 444, 240, stroke=EDGE, sw=2)
    f.text(510, yK + 36, 'Command gateway clamps', HEAD, bold=True, maxw=408)
    for i, row in enumerate([f'|v<sub>xy</sub>| ≤ {D("gw_vxy_max_mps")} m/s',
                             f'|v<sub>z</sub>| ≤ {D("gw_vz_max_mps")} m/s',
                             f'|yaw rate| ≤ {D("gw_yaw_rate_max_dps")}°/s',
                             f'no command for {D("gw_stale_s")} s → hover']):
        f.text(510, yK + 88 + i * 42, row, BODY, maxw=408)
    # ---- SITL smoke 5
    yQ = yK + 270
    f.rect(24, yQ, 912, 128, fill=WASH, stroke=EDGE, sw=1.5)
    tw_ = f.tag(44, yQ + 18, 'SITL, not a flight', stroke=INK)
    f.text(44 + tw_ + 14, yQ + 38, f'PX4 {D("px4_version")} SITL smoke 5: COMPLETED', 22, bold=True,
           maxw=912 - tw_ - 40)
    f.lines(44, yQ + 76, [f'yaw {D("sitl_yaw_cmd_dps")}°/s requested → gateway sent '
                          f'{D("sitl_yaw_sent_dps")}°/s (mean; cap {D("gw_yaw_rate_max_dps")}°/s)',
                          f'hover {D("sitl_hover_after_s")} s after the last command · EKF vs simulator truth: '
                          f'max {D("sitl_ekf_err_cm")} cm'], SMALL, lh=28, maxw=872)
    # ---- footer
    yR = yQ + 162
    f.rect(24, yR - 26, 5, 66, fill=BLUE, stroke=BLUE, sw=0)
    f.lines(42, yR, ['The policy must learn avoidance itself: an intervention penalty in training',
                     'and a filter-OFF test arm. Planned check: X2-F (NOT_RUN).'], BODY, lh=30, maxw=894)
    if yR + 50 > f.h:
        raise LayoutError('safety figure too short')
    return f


# ----------------------------------------------------------------------------------------------------------------------
class Values:
    def __init__(self, rec):
        self.rec = rec['values']

    def __call__(self, key):
        return self.rec[key]['display']

    def v(self, key):
        return self.rec[key]['value']


def figure_block(fid, fig, caption):
    return (f'<figure class="paper-figure vn-figure" id="{fid}"><div class="figure-surface">{fig.svg()}</div>'
            f'<figcaption><div class="caption-copy">{caption}</div></figcaption></figure>')


def ul(items):
    items = [re.sub(r'(D-\d{4}-\d{2}-\d{2}-\d+)', r'<span class="vn-id">\1</span>', i) for i in items]
    return '<ul class="vn-points">' + ''.join(f'<li>{i}</li>' for i in items) + '</ul>'


def build():
    rec = json.loads(DATA.read_text(encoding='utf-8'))
    D = Values(rec)
    figs = {'mission': fig_mission(D), 'perception': fig_perception(D), 'world': fig_world_model(D),
            'safety': fig_safety(D)}
    data_rel = 'data/' + DATA.name
    style = ('<style>.vn-tags{display:flex;flex-wrap:wrap;gap:8px 10px;margin-top:24px}'
             '.vn-tag{font-size:11px;font-weight:650;letter-spacing:.07em;text-transform:uppercase;'
             'border:1px solid var(--ink);padding:3px 8px;color:var(--ink);line-height:1.5}'
             '.vn-figure .figure-surface{padding:16px}.vn-figure svg{display:block;width:100%;max-width:900px;'
             'height:auto;margin:0 auto}.vn-figure figcaption{display:block}'
             '.vn-points{max-width:860px;margin:28px 0 0;padding-left:20px;font-size:15px;line-height:1.7}'
             '.vn-id{white-space:nowrap}.vn-points li{margin:9px 0}.vn-points li::marker{color:var(--muted)}'
             '.limitation{border-left:3px solid #4a4a4f;background:#fff;padding:10px 14px;font-size:15px;margin:22px 0;'
             'max-width:860px}.vn-labels{font-size:13px;color:var(--muted);max-width:860px}'
             '.vn-labels dt{font-weight:650;color:var(--ink);float:left;clear:left;width:130px}'
             '.vn-labels dd{margin:0 0 6px 140px}'
             '@media(max-width:600px){.vn-figure .figure-surface{padding:8px}.vn-figure svg{min-width:600px}'
             '.vn-figure .figure-surface:after{content:"Scroll the figure sideways"}.vn-labels dt{float:none;width:auto}'
             '.vn-labels dd{margin-left:0}}</style>')
    labels = ''.join(f'<dt>{html.escape(k)}</dt><dd>{html.escape(v)}</dd>' for k, v in rec['labels'].items())

    mission = ul([
        'No goal point. The vehicle searches for a cooperative drone (hovering or scripted, never evasive) that is '
        'hidden behind obstacles, confirms it, watches it without contact and ends with a stop near it '
        '(D-2026-11-30-1).',
        f'OBSERVE keeps {D("observe_band_m")} m from the target. In FINAL a non-learned STOP-HOLD latch stops the '
        f'vehicle once the estimated distance minus the latency allowance is at most {D("stop_target_d_star_m")} m '
        '(D-2026-11-30-7).',
        f'SUCCESS: stopped at a centre distance of at most {D("outcome_success_r_m")} m, held {D("outcome_hold_s")} s, '
        f'with the target in view. SAFE_MISS: the same at {D("outcome_success_r_m")}–'
        f'{D("outcome_safe_miss_r_m")} m (upper bound provisional), counting only steps that are not closing on the '
        f'target (range rate at least −{D("outcome_safe_miss_max_closing_mps")} m/s, provisional); a closing step '
        'restarts the SAFE_MISS hold and the episode continues, so it can still become SUCCESS. Both are counted '
        'separately (D-2026-11-30-2, D-2026-11-30-3, D-2026-11-30-4, D-2026-12-04-7).',
        'Any obstacle hit is CRASH and outranks every other outcome; a stop seen through a wall or bar counts as '
        'neither SUCCESS nor SAFE_MISS (D-2026-11-30-4, D-2026-11-30-7). Judged in '
        '<code>motar_vnext/outcome_reward.py</code>.'])
    perception = ul([
        f'Depth is classified by rule, not learned. Invalid depth (zero, no return) never counts as free space; a FAR '
        f'return clears space only up to {D("depth_far_m")} m (spec §21.2).',
        'The target is found in RGB. In simulation a detector emulator turns the true target position into a box '
        'with misses, noise and false alarms. It is the only place where ground truth enters; the port plan tests '
        'that the actor input does not change when ground truth changes after it.',
        f'Range comes from the box width: r̂ = fx · {D("box_width_ref_m")} m / w. Contact rules use the '
        f'conservative bound r_low = {D("range_low_factor")} · r̂ − v · t_lat. A box cut by '
        'the image edge gives no range and forces a retreat to OBSERVE (spec §21.2, §22.3).',
        f'The track is a constant-velocity Kalman filter, confirmed after {D("track_confirm_hits")} detections in '
        f'{D("track_confirm_window")} frames. The ego state is PX4 EKF2 fused with OpenVINS; a jump above '
        f'{D("vio_jump_m")} m rebuilds the map and puts the vehicle in HOLD (spec §21.3).',
        'Vehicle facts come from the vehicle team’s reply of 2026-11-30: intrinsics and latency MEASURED (we '
        'recomputed both), camera mount ESTIMATED, firmware MEASURED. Values not yet measured, such as the PX4 '
        'response delay, are randomised in simulation.'])
    world = ul([
        f'Structure R keeps an explicit memory that can be inspected: a {D("map_voxel_m")} m voxel ring buffer of '
        f'{D("map_dims")} cells ({D("map_extent_m")} m) around the vehicle, aligned with the world axes, so moving '
        'the window never resamples it (<code>motar_vnext/local_map.py</code>).',
        f'A voxel not observed for {D("map_stale_s")} s becomes stale, and planning blocks stale space like unknown. '
        f'The last {D("frame_buffer_s")} s of depth frames and poses are kept to re-pose the map after a VIO jump; '
        'X1 could not yet show whether that is needed (Stage B below).',
        f'Presence belief: a 2-D grid over all flyable space. Depth never lowers it; only a detector miss on a cell '
        f'that was in view with a clear line of sight does. A 2-D occluder map ({D("occluder_cell_m")} m) decides '
        f'line of sight. The code uses {D("belief_cell_m")} m belief cells, while the spec §21.4 text says '
        f'{D("belief_cell_spec_m")} m; to be reconciled.',
        'Predictions (spec §8) live in their own layer. They may rank where to look next; they never enter a '
        'collision check.',
        'Alternative S, a single learned policy with a latent memory, is the strongest rival. X3 and X4 compare R '
        'and S with the same information and budget on held-out layouts (spec §3.2).',
        f'X1, the sealed preregistered run (VALID; {D("x1_status")} after the independent results review). '
        f'Primary metric: the false-free rate inside the {D("x1_primary_r_m")} m stopping envelope, i.e. the share of '
        f'real obstacle points that the map presents as traversable. With a {D("x1_free_sphere_m")} m free sphere, all '
        f'{D("x1_stage_a_cells")} Stage A map configurations showed {D("x1_stage_a_ff_points")} of '
        f'{D("x1_stage_a_points")} such points, in {D("x1_stage_a_event_episodes")} of {D("x1_stage_a_episodes")} '
        f'episodes (episode share up to {D("x1_stage_a_share_upper_pct")} %), under the DECLARED VIO drift and on '
        f'trajectories at least {D("x1_clear_m")} m from every bar.',
        f'Both known-bad controls failed, as they must: unknown = free gave {D("x1_ctrl_unknown_pct")} % '
        f'({D("x1_ctrl_unknown_events")} of {D("x1_ctrl_episodes")} episodes), and the {D("filter_free_sphere_m")} m '
        f'free sphere of the R4/R5 filter and planner A gave {D("x1_ctrl_fs60_pct")} % ({D("x1_ctrl_fs60_events")} '
        f'of {D("x1_ctrl_episodes")} episodes).',
        f'Recommended for conservatism and cost only, not for risk: {x1_text_pairs(D, "x1_recommended")}. '
        f'{x1_text_pairs(D, "x1_recommended_caveat")} carries a configuration-space caveat '
        f'({D("x1_mb_d8_cs_points")} points in {D("x1_mb_d8_cs_episodes")} episodes). Stage B, the VIO-jump handling, '
        f'is {D("x1_stage_b_label")} ({D("x1_stage_b_n")} jump episodes).',
        f'X1 does not bound a collision probability, did not test flight closer than {D("x1_clear_m")} m to a bar, '
        'and did not test filter v2; the free-sphere radius of filter v2 is a design decision, not an X1 result '
        '(<a href="../evidence/vnext_2026-11-30/09_x1_result_addendum_r1.md">results addendum</a>, '
        '<a href="../evidence/vnext_2026-11-30/x1_sealed_61001/reading_amendment2.json">machine-readable reading</a>).'])
    safety = ul([
        f'The current filter (S0, riskcap) only scales the speed. It never caps below {D("riskcap_floor_mps")} m/s '
        'and has no time-to-collision term, so it cannot steer around a bar '
        '(<code>motar_vnext/safety_filter.py</code>, <code>speed_governor.py</code>).',
        f'The ladder adds one change at a time so that each can be measured: direction (R1), a rollout after '
        f'{D("filter_latency_s")} s latency (R2), invalid depth as a near obstacle (R3), memory with unknown and '
        f'stale blocking and {D("filter_inflation_m")} m inflation (R4), and a keep-out around the tracked drone '
        f'(R5: {D("target_d_min_m")} m; in FINAL {D("keepout_final_m")} m = ({D("outcome_contact_r_m")} + '
        f'{D("keepout_margin_m")}) / {D("range_low_factor")}). ORACLE uses true geometry and the true delay as a '
        'reference (spec §4A, §20.3).',
        'The filter is an auxiliary backstop (user rule of 2026-11-25): training pays an intervention penalty and '
        'evaluations keep a filter-OFF arm, so the policy has to learn avoidance itself.',
        f'Command gateway (ROS 1, <code>cmd_gateway.py</code>): |v_xy| ≤ {D("gw_vxy_max_mps")} m/s, |v_z| '
        f'≤ {D("gw_vz_max_mps")} m/s, |yaw rate| ≤ {D("gw_yaw_rate_max_dps")}°/s (D-2026-11-30-6); '
        f'a command older than {D("gw_stale_s")} s is replaced by hover.',
        f'PX4 {D("px4_version")} SITL smoke 5 (Gazebo, simulator time) COMPLETED: a {D("sitl_yaw_cmd_dps")}°/s '
        f'yaw request left the gateway at {D("sitl_yaw_sent_dps")}°/s, hover followed '
        f'{D("sitl_hover_after_s")} s after the last command, and the EKF stayed within {D("sitl_ekf_err_cm")} cm '
        'of simulator truth. SITL, not a flight (WORKLOG, 2026-11-30).',
        f'Filter v2 (R6) replaces R4\u2019s single inflated grid with two envelopes. HARD: occupied space within '
        f'{D("r6_hard_m")} m, which no candidate enters. SOFT: occupied space within {D("r6_soft_m")} m, or unknown '
        f'space within {D("r6_soft_m")} m outside the free sphere. Inside SOFT only an escape is allowed, a command '
        f'that never reduces clearance, at most {D("r6_escape_vmax_mps")} m/s; because a voxel can sit in front of '
        f'the surface, the escape rule also applies inside HARD (switch {D("r6_escape_in_hard")} by default). A '
        f'voxel seen occupied stays an obstacle for {D("r6_occ_hold_s")} s.',
        f'The mode layer gains RECOVER, entered after {D("recover_after_s")} s without a feasible command and '
        f'ending in HOLD after {D("recover_max_s")} s; it is a switch, {D("recover_enable")} by default.',
        f'Development bench, not a gate ({D("bench_episodes")} paired episodes per arm, planner A; '
        '<a href="../evidence/vnext_2026-11-30/filter_v2_dev/compare_summary_final.json">record</a>): the share of '
        f'episodes with a deadlock (at least {D("bench_deadlock_steps")} steps without a feasible command) fell from '
        f'{D("bench_deadlock_r4")} with R4 to {D("bench_deadlock_r6")} with R6; successes rose from '
        f'{D("bench_success_r4")} to {D("bench_success_r6")} of {D("bench_episodes")} (R6 with true geometry: '
        f'{D("bench_success_oracle")}). No arm had a crash or a contact; these layouts do not stress the filters.',
        f'Proposed default: R6, pending X2-F, which will compare the ladder on the same planner, map and layouts; '
        f'its preregistration is drafted but not committed, so X2-F is NOT_RUN. The code default is still '
        f'{D("filter_code_default_level")}.'])
    status = ul([
        f'<b>X1 memory benchmark</b>: sealed run done, {D("x1_status")} after the independent results review; '
        f'Stage B {D("x1_stage_b_label")} '
        '(<a href="../evidence/vnext_2026-11-30/09_x1_result_addendum_r1.md">results addendum</a>).',
        '<b>Filter v2 (R6)</b>: implemented; development bench comparison only, not a gate.',
        '<b>X2-F safety-filter ladder</b>: preregistration drafted, not committed; NOT_RUN.',
        '<b>Isaac Gym port, stage 1</b>: CPU pipeline, detector emulator, mode machine and STOP-HOLD latch done on '
        'CPU; no GPU run (<a href="../evidence/vnext_2026-11-30/07_isaac_port_plan.md">port plan</a>).',
        '<b>First training pilot</b>: needs a committed preregistration, an independent review and the user’s '
        'approval; NOT_RUN.'])
    sources = ul([
        '<a href="../plans/vnext_design_spec_2026-11-30.md">Design spec</a> (§3, §4, §4A, §7, '
        '§8, §20.2, §20.3, §21, §22)',
        '<a href="../DECISIONS.md">Decisions</a> D-2026-11-30-1 to D-2026-11-30-7',
        '<a href="../evidence/vnext_2026-11-30/06_vehicle_reply_R1.md">Vehicle team reply</a> and its files in '
        '<code>field_data/jetson_reply_2026-11-30/</code>',
        '<a href="../evidence/vnext_2026-11-30/07_isaac_port_plan.md">Isaac port plan</a> · '
        '<a href="../plans/prereg_vnext_x1_v1_2026-11-30.md">X1 preregistration</a> and its amendments · '
        '<a href="../evidence/vnext_2026-11-30/x1_sealed_61001/summary.json">X1 sealed summary</a> · '
        '<a href="../evidence/vnext_2026-11-30/09_x1_result_addendum_r1.md">X1 results addendum</a>',
        '<a href="../evidence/vnext_2026-11-30/filter_v2_dev/compare_summary_final.json">Filter v2 bench '
        'comparison</a> (development) · the 2026-11-30 entries of <code>WORKLOG.md</code>',
        f'Every number on this page: <a href="{data_rel}"><code>{data_rel}</code></a>, each with its source; '
        'page built by <code>tools/build_vnext_design_page.py</code> and checked by '
        '<code>tests/test_vnext_design_page.py</code>'])

    body = f'''<main id="main" class="page"><header class="evidence-hero"><p class="eyebrow">MOTAR / vNext design</p>
<h1>MOTAR vNext design — world model, perception, safety filter (2026-11-30)</h1>
<p>The vNext lineage searches with the vehicle’s single forward OAK-D camera and VIO for a drone hidden behind
obstacles, watches it without contact and ends with a rule-based stop near it. This page shows the design in three
figures. It is design and simulation development only.</p>
<p class="vn-tags"><span class="vn-tag">Design and simulation development only</span><span class="vn-tag">X1: {D("x1_status")}</span><span class="vn-tag">X2-F, X3, X4: NOT_RUN</span><span class="vn-tag">No real-flight claim</span><span class="vn-tag">No state-of-the-art claim</span></p></header>
<section class="chapter" id="mission"><div class="chapter-head"><p class="eyebrow">00 / Mission</p><div><h2>Find it, watch it, stop near it.</h2>
<p>Five modes and one outcome order. Obstacles are never traded for the target.</p></div></div>
{figure_block('fig-mission', figs['mission'], '<strong>Mission and outcome rules.</strong> Modes and the per-step outcome order of the vNext simulation contract. Schematic; distances are centre distances; the thresholds are user decisions as implemented in code.')}
{mission}</section>
<section class="chapter" id="perception"><div class="chapter-head"><p class="eyebrow">01 / Perception</p><div><h2>Geometry, ego motion and the target, kept apart.</h2>
<p>Depth builds the map, RGB finds the target, VIO places both in the world.</p></div></div>
{figure_block('fig-perception', figs['perception'], '<strong>Figure 1. Perception.</strong> Data flow from the OAK-D camera and VIO to the map, the target track and the mode machine. Schematic; the vehicle facts are labelled MEASURED or ESTIMATED as recorded by the vehicle team; no flight result is shown.')}
{perception}</section>
<section class="chapter" id="world-model"><div class="chapter-head"><p class="eyebrow">02 / World model</p><div><h2>Remember what was seen; never assume the rest is free.</h2>
<p>An explicit local 3D map, a presence belief for the hidden drone and a separate predictive layer.</p></div></div>
{figure_block('fig-world-model', figs['world'], '<strong>Figure 2. World model and memory.</strong> Classes, belief and prediction layers of structure R. Schematic drawing, not recorded data; the X1 box is the sealed preregistered run, read after the independent results review, with the limits listed below.')}
{world}</section>
<section class="chapter" id="safety-filter"><div class="chapter-head"><p class="eyebrow">03 / Safety filter</p><div><h2>A backstop that can steer, not only slow down.</h2>
<p>The filter ladder, the rule-based stop and the command gateway between the policy and PX4.</p></div></div>
{figure_block('fig-safety-filter', figs['safety'], '<strong>Figure 3. Safety filter and command path.</strong> Ladder levels and clamps as implemented in code. Schematic; R6 is the proposed default and X2-F is NOT_RUN; the bench numbers are a development comparison, not a gate; the SITL numbers are a software-in-the-loop smoke, not a flight.')}
{safety}</section>
<section class="chapter" id="status"><div class="chapter-head"><p class="eyebrow">04 / Status</p><div><h2>Status and next steps.</h2>
<p>Each step below needs its own approval where AGENTS.md reserves it.</p></div></div>
{status}
<div class="limitation"><p>Design and simulation development only. X1 is a CPU module benchmark ({D("x1_status")}); X2-F, X3 and X4
are NOT_RUN. There is no real-flight claim and no state-of-the-art claim.</p></div></section>
<section class="chapter" id="sources"><div class="chapter-head"><p class="eyebrow">05 / Sources</p><div><h2>Where each part comes from.</h2>
<p>Labels used on this page and in the data record.</p></div></div>
{sources}
<dl class="vn-labels">{labels}</dl></section>
</main>'''
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="MOTAR vNext design: perception, world model and memory, and the safety filter of the camera-only hidden-drone search lineage. Design and simulation development only.">
<meta name="theme-color" content="#f9faf9"><title>MOTAR · vNext design</title>
<link rel="stylesheet" href="publication.css?v=20261022-redesign"><link rel="stylesheet" href="front.css?v=20261209">{style}<script src="lang.js?v=20261209"></script></head>
<body class="evidence-page"><a class="skip-link" href="#main">Skip to content</a>
<header class="masthead"><div class="nav-inner"><a class="wordmark" href="index.html">MOTAR</a><nav aria-label="Primary">{NAV}</nav>{LANG_SWITCH}</div></header>
{body}
<footer class="footer"><p>MOTAR · vNext design · generated by tools/build_vnext_design_page.py</p></footer></body></html>
''', figs


def main(argv):
    text, figs = build()
    if '--svg' in argv:
        out = Path(argv[argv.index('--svg') + 1])
        out.mkdir(parents=True, exist_ok=True)
        for name, fig in figs.items():
            (out / f'vnext_{name}.svg').write_text(fig.svg(), encoding='utf-8')
    if '--check' in argv:
        if not PAGE.exists() or PAGE.read_text(encoding='utf-8') != text:
            print('FAIL: docs/status/vnext-design.html differs from its record; rebuild it')
            return 1
        print('PASS: vNext design page matches its record')
        return 0
    PAGE.write_text(text, encoding='utf-8')
    print('PASS: wrote', PAGE.relative_to(ROOT))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
