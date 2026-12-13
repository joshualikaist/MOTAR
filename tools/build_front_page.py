#!/usr/bin/env python3
"""Generate docs/status/index.html, the MOTAR front page (English and Korean).

    python tools/build_front_page.py            # write the page
    python tools/build_front_page.py --check    # exit 1 if the committed page or record is stale
    python tools/build_front_page.py --refresh  # re-read every source into the record, then write the page

Every number on the page is the display string of a value in docs/status/data/front_page_2026-12-09.json. Each value
names its source (a key of a committed JSON record, a code default read with ast, or a quoted line of a committed
prose record with a regex). The build refuses to run when a value no longer equals its source.
tests/test_front_page.py re-derives every value independently and checks that the page shows no other number.
"""
import ast
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'docs/status/data/front_page_2026-12-09.json'
PAGE = ROOT / 'docs/status/index.html'
ARCHIVE = 'archive-2026-12-09.html'
BLOB = 'https://github.com/joshualikaist/MOTAR/blob/main/'
PUBLIC = 'https://github.com/joshualikaist/MOTAR-public'

NAV = ('<a href="index.html"><span lang="en">Overview</span><span lang="ko">개요</span></a>'
       '<a href="vnext-design.html"><span lang="en">vNext design</span><span lang="ko">vNext 설계</span></a>'
       '<a href="field-2026-11-26.html"><span lang="en">Field data</span><span lang="ko">현장 데이터</span></a>'
       f'<a href="{ARCHIVE}"><span lang="en">Policy F</span><span lang="ko">Policy F</span></a>'
       '<a href="figures.html"><span lang="en">Figures</span><span lang="ko">그림</span></a>'
       '<a href="evidence.html"><span lang="en">Evidence</span><span lang="ko">근거</span></a>')
LANG_SWITCH = ('<div class="lang-switch" role="group" aria-label="Language · 언어">'
               '<button type="button" data-lang-set="en" aria-pressed="false">EN</button>'
               '<span class="sep" aria-hidden="true">|</span>'
               '<button type="button" data-lang-set="ko" aria-pressed="false">한국어</button></div>')


# ---------------------------------------------------------------------------------------------------------- sources
def sub_key(d, key):
    for k in key.split('.'):
        d = d[int(k)] if isinstance(d, list) else d[k]
    return d


def norm(text):
    return ' '.join(text.split())


def py_default(path, cls, field=None, function=None, arg=None, call=None):
    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
        if not (isinstance(node, ast.ClassDef) and node.name == cls):
            continue
        for st in node.body:
            if field and isinstance(st, ast.AnnAssign) and getattr(st.target, 'id', None) == field:
                return ast.literal_eval(st.value)
            if function and isinstance(st, ast.FunctionDef) and st.name == function:
                names = [a.arg for a in st.args.args]
                d = st.args.defaults[names.index(arg) - (len(names) - len(st.args.defaults))]
                if call:
                    if not (isinstance(d, ast.Call) and getattr(d.func, 'attr', None) == call.split('.')[-1]):
                        raise ValueError(f'{arg} default is not a {call} call')
                    return ast.literal_eval(d.args[0])
                return ast.literal_eval(d)
    raise KeyError(f'{path}: {cls}.{field or arg} not found')


def number(raw):
    raw = raw.replace(',', '')
    return int(raw) if raw.isdigit() else float(raw)


def resolve(src, values, root=ROOT):
    kind = src['kind']
    path = root / src['path'] if 'path' in src else None
    if kind == 'json':
        try:
            return sub_key(json.loads(path.read_text(encoding='utf-8')), src['key'])
        except KeyError:
            if 'missing' in src:
                return src['missing']
            raise
    if kind == 'json_regex':
        return number(re.search(src['regex'], sub_key(json.loads(path.read_text(encoding='utf-8')), src['key'])).group(1))
    if kind == 'text':
        if norm(src['quote']) not in norm(path.read_text(encoding='utf-8')):
            raise ValueError(f'quote not found in {src["path"]}: {src["quote"]!r}')
        raw = re.search(src['regex'], src['quote']).group(1)
        return number(raw) if re.fullmatch(r'[\d.,]+', raw) else raw
    if kind == 'py_default':
        return py_default(path, src['class'], src.get('field'), src.get('function'), src.get('arg'), src.get('call'))
    if kind == 'derived':
        a = [values[k]['value'] for k in src['of']]
        if src['op'] == 'add':
            return sum(a)
        if src['op'] == 'ratio':
            return a[0] / a[1]
        if src['op'] == 'span':
            return a[1] - a[0] + 1
    raise KeyError(kind)


def display(rec):
    v = rec['value']
    if isinstance(v, (str, bool)):
        return str(v).lower() if isinstance(v, bool) else v
    x = v * rec.get('scale', 1)
    return f'{x:,.{rec["decimals"]}f}' if rec.get('thousands') else f'{x:.{rec["decimals"]}f}'


def refreshed(rec, root=ROOT):
    out = json.loads(json.dumps(rec))
    for key, r in out['values'].items():
        r['value'] = resolve(r['source'], out['values'], root)
        r['display'] = display(r)
    return out


def stale(rec, root=ROOT):
    fresh = refreshed(rec, root)['values']
    return [k for k, r in rec['values'].items()
            if (r.get('value'), r.get('display')) != (fresh[k]['value'], fresh[k]['display'])]


# ------------------------------------------------------------------------------------------------------------ markup
def esc(s):
    return html.escape(s, quote=False)


def t(en, ko):
    return f'<span lang="en">{en}</span><span lang="ko">{ko}</span>'


def p(en, ko, cls='desc'):
    return f'<p class="{cls}" lang="en">{en}</p><p class="{cls}" lang="ko">{ko}</p>'


def tag(label):
    return f'<span class="tag">{esc(label)}</span>'


def table(cap_en, cap_ko, head, rows, num_cols=(), nowrap_cols=()):
    """head: list of (en, ko) or str; rows: list of cell lists; num_cols: right-aligned numeric columns."""
    def cell(tagname, i, c):
        cls = ' class="num"' if i in num_cols else ' class="nowrap"' if i in nowrap_cols else ''
        return f'<{tagname}{cls}>{c if isinstance(c, str) else t(*c)}</{tagname}>'
    out = [f'<div class="table-wrap" role="region" aria-label="{esc(cap_en)}" tabindex="0"><table>',
           f'<caption>{t(cap_en, cap_ko)}</caption><thead><tr>',
           ''.join(cell('th', i, h).replace('<th', '<th scope="col"', 1) for i, h in enumerate(head)),
           '</tr></thead><tbody>']
    for r in rows:
        out.append('<tr>' + ''.join(cell('td', i, c) for i, c in enumerate(r)) + '</tr>')
    out.append('</tbody></table></div>')
    return ''.join(out)


def section(sid, h_en, h_ko, d_en, d_ko, body):
    return (f'<section class="block" id="{sid}" aria-labelledby="{sid}-h"><h2 id="{sid}-h">{t(h_en, h_ko)}</h2>'
            f'{p(d_en, d_ko)}{body}</section>')


def sub(h_en, h_ko, d_en, d_ko, body):
    return f'<div class="sub"><h3>{t(h_en, h_ko)}</h3>{p(d_en, d_ko)}{body}</div>'


def pending_cell(rec, root=ROOT, slot_paths=None):
    slot = rec['pending']['search_reward']
    path = Path((slot_paths or {}).get('search_reward', root / slot['path']))
    if not path.is_file():
        words = t('<strong>pending</strong> — added from the run record after the run ends',
                  '<strong>대기 중</strong> — 실행이 끝나면 실행 기록에서 추가')
        return f'<span data-slot="search_reward" data-record="{esc(slot["path"])}">{words}</span>'
    label = sub_key(json.loads(path.read_text(encoding='utf-8')), slot['key'])
    link = '../' + slot['path'][len('docs/'):]
    return f'<span data-slot="search_reward" data-record="{esc(slot["path"])}">{tag(label)} <a href="{link}">{t("record", "기록")}</a></span>'


# -------------------------------------------------------------------------------------------------------------- page
def build(rec=None, root=ROOT, slot_paths=None):
    rec = rec or json.loads(DATA.read_text(encoding='utf-8'))
    drift = stale(rec, root)
    if drift:
        raise ValueError('record differs from its sources (run --refresh and review): ' + ', '.join(drift))
    V = {k: esc(r['display']) for k, r in rec['values'].items()}
    val = {k: r['value'] for k, r in rec['values'].items()}
    ev = '../evidence/'
    k24_rec = ev + 'vnext_2026-11-30/student_imitation/RESULT_WATCH_V1_K24_2026-12-08.md'
    g0_rec = ev + 'vnext_search_v1_g0_2026-12-08/RESULT_G0_2026-12-08.md'
    sr_plan = ev + 'vnext_search_reward_2026-12-08/PLAN_SEARCH_REWARD_2026-12-08.md'

    hero = f'''<header class="hero" id="top">
<p class="eyebrow">{t("Robotics research · simulation study", "로보틱스 연구 · 시뮬레이션 연구")}</p>
<h1>MOTAR</h1>
<p class="more"><a href="k48-review.html"><span lang="en">Latest PPO results and design rationale →</span><span lang="ko">최신 PPO 성적과 설계 근거 보기 →</span></a></p>
<p class="expansion">Moving Object Tracking And Rendezvous</p>
<p class="subtitle">{t("Reinforcement Learning for UAV Tracking and Close Approach in Random Obstacle Fields",
                       "무작위 장애물 환경에서 UAV 추적과 근접 접근을 위한 강화학습")}</p>
{p("MOTAR trains and tests, in simulation, a quadrotor policy that finds a moving drone among obstacles and watches it at close range without contact.",
   "MOTAR는 장애물 사이에서 움직이는 드론을 찾아 충돌 없이 가까이에서 지켜보는 쿼드로터 정책을 시뮬레이션에서 학습하고 평가합니다.", "lead")}
<p class="tags"><span class="tag">{t("Simulation only", "시뮬레이션 전용")}</span><span class="tag">{t("No real-flight claim", "실비행 주장 없음")}</span><span class="tag">{t("No state-of-the-art claim", "최고 성능 주장 없음")}</span><span class="asof">{t("As of " + rec["date"], rec["date"] + " 기준")}</span></p>
</header>'''

    about = section('about', 'What MOTAR vNext is', 'MOTAR vNext란',
                    'The current research line: search for a moving drone hidden among obstacles, then watch it at close range without touching it.',
                    '현재 연구 라인입니다. 장애물 사이에 숨어 움직이는 드론을 찾아낸 뒤, 닿지 않고 가까이에서 지켜봅니다.',
                    table('MOTAR vNext at a glance', 'MOTAR vNext 한눈에 보기', [('Item', '항목'), ('Description', '내용')], [
                        [('Task', '과제'), ('Find the target drone, then keep it fully in view at close range.',
                                          '표적 드론을 찾은 뒤, 가까운 거리에서 화면 안에 온전히 담아 지켜봅니다.')],
                        [('Sensors', '센서'), ('A forward OAK-D Pro RGB-D camera and visual-inertial odometry (VIO). No LiDAR.',
                                             '전방 OAK-D Pro RGB-D 카메라와 시각-관성 주행 기록계(VIO). LiDAR는 쓰지 않습니다.')],
                        [('Target', '표적'), ('The same quadrotor model, flying smooth, pre-planned, collision-free routes.',
                                            '같은 기종의 쿼드로터가 미리 계획된 충돌 없는 경로를 부드럽게 비행합니다.')],
                        [('Vehicle', '기체'), ('Quadrotor with a Jetson Orin NX companion computer (ROS) and a PX4 flight controller.',
                                             'Jetson Orin NX 보조 컴퓨터(ROS)와 PX4 비행 제어기를 갖춘 쿼드로터입니다.')],
                        [('Method', '방법'), ('Imitation of an expert planner, then PPO. A safety filter is a backstop; the policy itself must learn safe behaviour.',
                                            '전문가 플래너를 모방 학습한 뒤 PPO로 학습합니다. 안전 필터는 보조 장치이며, 안전한 행동은 정책이 스스로 배워야 합니다.')],
                        [('Scope', '범위'), ('Simulation development. No real-flight claim and no state-of-the-art claim.',
                                           '시뮬레이션 개발 단계입니다. 실비행 성능이나 최고 성능을 주장하지 않습니다.')],
                    ]) + f'<p class="more"><a href="vnext-design.html">{t("Design figures: vNext design page →", "설계 그림: vNext 설계 페이지 →")}</a></p>')

    def k24_row(u, b):
        pre = f'k24_u{u}_{b}_'
        bars = t('both', '합계') if b == 'all' else V['bars_low' if b == 170 else 'bars_high']
        return [f'k{u}', bars, V[pre + 'n'], V[pre + 'success'], V[pre + 'success_pct'] + ' %', V[pre + 'tc'],
                V[pre + 'crash']]
    k24 = sub('watch_v1 PPO to k24 (DEV)', 'watch_v1 PPO, k24까지 (DEV)',
              'Gives the current policy. The same paired validation scenes before (k0) and after (k24) training; success follows watch_v1.',
              '현재 정책을 만든 실행입니다. 학습 전(k0)과 후(k24)를 같은 짝지은 검증 장면에서 평가했고, 성공 기준은 watch_v1입니다.',
              table('Fixed validation, episodes per row', '고정 검증 결과(행별 에피소드 수)',
                    [('Policy', '정책'), ('Bars', '장애물 수'), ('Episodes', '에피소드'), ('Success', '성공'),
                     ('Success rate', '성공률'), 'TARGET_COLLISION', 'CRASH'],
                    [k24_row(u, b) for u in (0, 24) for b in (170, 205, 'all')], num_cols=(1, 2, 3, 4, 5, 6))
              + p(f'Independent review {tag(V["k24_review"])} · {tag(V["k24_stop_label"])}: user stop after {V["k24_updates"]} of {V["k24_plan_updates"]} planned updates · fresh final test {tag(V["k24_final_test"])} · <a href="{k24_rec}">record</a>',
                  f'독립 리뷰 {tag(V["k24_review"])} · {tag(V["k24_stop_label"])}: 계획한 {V["k24_plan_updates"]}회 중 {V["k24_updates"]}회 업데이트 후 사용자 중단 · 새 장면 최종 시험 {tag(V["k24_final_test"])} · <a href="{k24_rec}">기록</a>', 'labels'))

    word = {True: ('in range', '범위 안'), False: ('out of range', '범위 밖')}[val['g0_c1_in_range']]
    g0_rows = [
        ['C1', ('belief calibration', 'belief 보정'), f'η* = {V["g0_eta"]} ({t("range", "범위")} {V["g0_eta_lo"]}–{V["g0_eta_hi"]})', word],
        ['C2', ('belief predicts the first detection', 'belief가 첫 탐지를 예측하는가'),
         f'AUC {V["g0_auc"]} [{V["g0_auc_ci_lo"]}, {V["g0_auc_ci_hi"]}] ({t("needs", "기준")} ≥ {V["g0_auc_min"]}, {t("lower bound", "하한")} ≥ {V["g0_auc_lo_min"]})',
         tag('PASS' if val['g0_c2_pass'] else 'FAIL')],
        ['C3', ('the belief does not rule out the true cell', 'belief가 실제 위치를 배제하지 않는가'), '—',
         tag('PASS' if val['g0_c3_tested'] else 'NOT TESTED')],
        ['C4', ('a known-bad searcher scores lower', '알려진 나쁜 탐색기가 더 낮게 나오는가'), '—', tag(V['g0_c4_status'])],
    ]
    arms = [('POLICY', ('k24 policy with rule set C', '규칙 세트 C를 켠 k24 정책')),
            ('PLANNER', ('scripted planner', '스크립트 플래너')), ('SPIN', ('spin in place', '제자리 회전'))]
    g0 = sub('search_v1 gate G0', 'search_v1 게이트 G0',
             'Tested whether the search belief predicts when the target is first detected. It does not, so search_v1 is not trained as designed.',
             '탐색 belief가 표적의 첫 탐지 시점을 예측하는지 시험했습니다. 예측하지 못했으므로 search_v1은 설계대로 학습하지 않습니다.',
             table('G0 criteria', 'G0 판정 기준', [('Criterion', '기준'), ('What it checks', '확인 내용'), ('Measured', '측정값'), ('Result', '결과')], g0_rows)
             + p(f'Verdict {tag(V["g0_verdict"])} · independent results review {tag(V["g0_review"])} · <a href="{g0_rec}">record</a>',
                 f'판정 {tag(V["g0_verdict"])} · 독립 결과 리뷰 {tag(V["g0_review"])} · <a href="{g0_rec}">기록</a>', 'labels')
             + table('Search arms, descriptive (no verdict)', '탐색 방식별 결과(서술용, 판정 없음)',
                     [('Arm', '방식'), ('Episodes', '에피소드'), ('Success', '성공'), 'TARGET_COLLISION', 'CRASH',
                      ('Never detected', '끝내 미탐지')],
                     [[f'{a} · {t(*d)}'] + [V[f'g0_{a.lower()}_{f}'] for f in ('episodes', 'success', 'tc', 'crash', 'never')]
                      for a, d in arms], num_cols=(1, 2, 3, 4, 5))
             + p('Spinning in place left fewer targets undetected than either moving searcher.',
                 '제자리 회전이 이동하는 두 탐색 방식보다 미탐지 표적을 적게 남겼습니다.', 'note'))

    sr_res = ev + 'vnext_search_reward_2026-12-08/RESULT_SEARCH_REWARD_2026-12-09.md'
    sr_rows = []
    for k, a, d in (('i', 'k24', ('start', '시작점')), ('c', 'CTRL', ('k36, no search reward', 'k36, 탐색 보상 없음')),
                    ('s', 'SEARCH', ('k36, search reward', 'k36, 탐색 보상'))):
        for b in ('170', '205'):
            sr_rows.append([f'{a} · {t(*d)}', b, V[f'sr_n_{b}'], V[f'sr_{k}_succ_{b}'], V[f'sr_{k}_crash_{b}'],
                            V[f'sr_{k}_tc_{b}'], f'{V[f"sr_{k}_col_{b}"]} ({V[f"sr_{k}_col_{b}_pct"]} %)'])
        sr_rows.append([f'{a} · {t(*d)}', t('both', '합계'), V['sr_n'], f'{V[f"sr_{k}_succ"]} ({V[f"sr_{k}_succ_pct"]} %)',
                        '—', '—', '—'])
    sr = sub('Closed: search-reward DEV run', '종료: 탐색 보상 DEV 실행',
             'Asked whether a capped search reward, paid before the first detection, helps when training continues from the same k24 state. It did not change success.',
             '첫 탐지 전에 상한이 있는 탐색 보상을 주면, 같은 k24 상태에서 이어 학습할 때 도움이 되는지 확인했습니다. 성공률은 달라지지 않았습니다.',
             table('Final test, episodes per row', '최종 시험(행별 에피소드 수)',
                   [('Policy', '정책'), ('Bars', '장애물 수'), ('Episodes', '에피소드'), ('Success', '성공'), 'CRASH',
                    'TARGET_COLLISION', ('Obstacle + target', '장애물 + 표적')],
                   sr_rows, num_cols=(1, 2, 3, 4, 5, 6))
             + p(f'SEARCH vs CTRL on the same episodes: p = {V["sr_p"]} (paired). Every policy stays under the {V["collision_bar"]} % collision bar. Independent review: {V["sr_review"]}.',
                 f'같은 에피소드에서 SEARCH와 CTRL 비교: p = {V["sr_p"]} (짝지은 검정). 모든 정책이 충돌 기준 {V["collision_bar"]} % 아래입니다. 독립 검토: {V["sr_review"]}.', 'note')
             +
             table('Run design', '실행 설계', [('Item', '항목'), ('Setting', '설정')], [
                 [('Arms', '비교 대상'), f'CTRL <code>{V["sr_ctrl_reward"]}</code> · SEARCH <code>{V["sr_search_reward"]}</code>'],
                 [('Start', '시작점'), t(f'k{V["sr_start_k"]}, both arms', f'k{V["sr_start_k"]}, 두 조건 동일')],
                 [('Training', '학습'), t(f'{V["sr_updates"]} updates per arm (k{V["sr_first"]}–k{V["sr_last"]})',
                                         f'조건별 {V["sr_updates"]}회 업데이트 (k{V["sr_first"]}–k{V["sr_last"]})')],
                 [('Final test', '최종 시험'), t(f'{V["sr_test_episodes"]} paired episodes on fresh seeds',
                                               f'새 시드의 짝지은 에피소드 {V["sr_test_episodes"]}개')],
                 [('Safety bars of the label', '라벨 안전 기준'),
                  t(f'SEARCH CRASH ≤ {V["sr_cap_crash"]} % and TARGET_COLLISION ≤ {V["sr_cap_tc"]} % at each density (amendment A2)',
                    f'밀도별 SEARCH CRASH ≤ {V["sr_cap_crash"]} %, TARGET_COLLISION ≤ {V["sr_cap_tc"]} % (수정안 A2)')],
                 [('Class', '분류'), f'{tag(V["sr_label"])} {t("plan " + V["sr_plan_date"], "계획 " + V["sr_plan_date"])} · <a href="{sr_plan}">{t("plan", "계획서")}</a>'],
                 [('Result label', '결과 라벨'), pending_cell(rec, root, slot_paths) + f' · <a href="{sr_res}">{t("result", "결과")}</a>'],
             ]))

    status = section('status', 'Current status', '현재 상태',
                     'The policy in use, the k24 checks and the last closed results.',
                     '현재 쓰는 정책, k24 점검 결과, 최근 종료된 결과입니다.', k24 + g0 + sr)

    dec = '../DECISIONS.md'
    rules = section('rules', 'Rules in force', '적용 중인 규칙',
                    'Outcome and safety rules for new vNext runs. Committed plans keep the bars they recorded.',
                    '새 vNext 실행에 적용되는 결과·안전 규칙입니다. 이미 커밋된 계획은 기록된 기준을 그대로 유지합니다.',
                    table('Rules for new runs', '새 실행의 규칙', [('Topic', '항목'), ('Rule', '규칙'), ('Decision', '결정')], [
                        [('Environment', '환경'),
                         ('Fixed vertical bars at the density the plan sets; no moving obstacles. The run plan lists every environment element.',
                          '계획에서 정한 밀도의 고정 수직 기둥만 있고 움직이는 장애물은 없습니다. 실행 계획에 환경 요소를 모두 적습니다.'),
                         'D-2026-12-09-4'],
                        [('Success (watch_v1)', '성공 (watch_v1)'),
                         t(f'Whole target in frame with a clear line of sight at {V["watch_r_min"]}–{V["watch_r_max"]} m centre distance, {V["watch_s"]} s in total',
                           f'표적 전체가 화면 안에 있고 시선이 막히지 않은 상태로, 중심 거리 {V["watch_r_min"]}–{V["watch_r_max"]} m에서 누적 {V["watch_s"]}초'),
                         'D-2026-12-07-2'],
                        ['TARGET_COLLISION',
                         t(f'Centre distance ≤ {V["tc_r"]} m to the target drone; a failure that ends the episode',
                           f'표적 드론과의 중심 거리 ≤ {V["tc_r"]} m; 에피소드를 끝내는 실패'),
                         'D-2026-12-04-3'],
                        [('Collision bar', '충돌 기준'),
                         t(f'CRASH (any obstacle hit) + TARGET_COLLISION ≤ {V["collision_bar"]} % at each density; results split collisions by what was hit',
                           f'밀도별 CRASH(장애물 충돌) + TARGET_COLLISION ≤ {V["collision_bar"]} %; 결과는 무엇에 부딪혔는지 나눠 보고'),
                         'D-2026-12-09-1'],
                        [('Target speed', '표적 속도'),
                         t(f'{V["target_v_min"]}–{V["target_v_max"]} m/s; our vehicle at most {V["own_v_max"]} m/s',
                           f'{V["target_v_min"]}–{V["target_v_max"]} m/s; 우리 기체는 최대 {V["own_v_max"]} m/s'),
                         'D-2026-12-01-5'],
                        [('Command limits (vehicle gateway)', '명령 제한 (기체 게이트웨이)'),
                         t(f'|v_xy| ≤ {V["gw_vxy"]} m/s, |v_z| ≤ {V["gw_vz"]} m/s, yaw rate ≤ {V["gw_yaw"]} deg/s',
                           f'|v_xy| ≤ {V["gw_vxy"]} m/s, |v_z| ≤ {V["gw_vz"]} m/s, 요 각속도 ≤ {V["gw_yaw"]} deg/s'),
                         'D-2026-12-09-2<br>D-2026-11-30-6'],
                        [('Observation', '관측'),
                         ('Ground truth never enters the actor observation; it serves rewards, judgement and evaluation only.',
                          '정답 정보(GT)는 액터 관측에 들어가지 않습니다. 보상·판정·평가에만 씁니다.'),
                         'D-2026-11-30-1'],
                        [('Run classes', '실행 분류'),
                         ('DEV: a run plan and descriptive labels, no gate claim. Judgement: committed preregistration and independent review.',
                          'DEV: 실행 계획과 서술적 라벨만, 게이트 판정 없음. 판정 실행: 커밋된 사전등록과 독립 리뷰 필요.'),
                         'D-2026-12-01-4<br>D-2026-12-09-3'],
                    ], nowrap_cols=(2,)) + f'<p class="more"><a href="{dec}">{t("All decisions →", "전체 결정 목록 →")}</a></p>')

    cam = ev + 'camonly_2026-11-04/'
    b1r = ' / '.join(tag(x) for x in dict.fromkeys((V['b1r_reading_pn'], V['b1r_reading_pp'])))
    history = section('history', 'Earlier lines', '이전 연구 라인',
                      'Closed or paused lines, with the verdict each record carries. Details are on the linked pages.',
                      '종료되었거나 멈춘 라인과 각 기록의 판정입니다. 자세한 내용은 링크된 기록에 있습니다.',
                      table('Earlier lines', '이전 연구 라인', [('Line', '라인'), ('Sensors', '센서'), ('Status', '상태'), ('Record', '기록')], [
                          [('Camera-only, simulation', '카메라 전용, 시뮬레이션'), ('RGB-D camera', 'RGB-D 카메라'),
                           t(f'S3-W crash {V["cam_w_crash"]} · {tag(V["cam_q1"])} · W − S0 {tag(V["cam_w_s0"])} · {tag(V["cam_pointer"])} · review {tag(V["cam_review"])}',
                             f'S3-W 충돌 {V["cam_w_crash"]} · {tag(V["cam_q1"])} · W − S0 {tag(V["cam_w_s0"])} · {tag(V["cam_pointer"])} · 리뷰 {tag(V["cam_review"])}'),
                           f'<a href="{cam}cams3/REVIEW_E_results_r1.md">{t("review", "리뷰")}</a>'],
                          [('Camera-only, vehicle runtime', '카메라 전용, 기체 런타임'), ('RGB-D camera', 'RGB-D 카메라'),
                           t(f'Review {tag(V["cam_runtime_review"])} for a desk or hand-held shadow test only; no flight approved',
                             f'책상·손으로 든 shadow 시험에 한해 리뷰 {tag(V["cam_runtime_review"])}; 비행 승인 없음'),
                           f'<a href="{cam}rt_s3w/REVIEW_r1.md">{t("review", "리뷰")}</a>'],
                          [('Outdoor depth, hand-held', '실외 깊이, 손으로 들고 기록'), ('RGB-D camera', 'RGB-D 카메라'),
                           ('Recorded data: ground and sky effects on depth', '기록 데이터: 지면·하늘이 깊이에 주는 영향'),
                           f'<a href="field-2026-11-26.html">{t("field data", "현장 데이터")}</a>'],
                          ['Policy F', 'RGB-D + LiDAR',
                           ('Reference policy, frozen; measurement programme ended 2026-09-26', '기준 정책(동결); 측정 프로그램 종료 2026-09-26'),
                           f'<a href="{ARCHIVE}">{t("page", "페이지")}</a> · <a href="../EVIDENCE.md">EVIDENCE</a>'],
                          [('Classical baselines B1-R', '고전 기준선 B1-R'), 'RGB-D + LiDAR',
                           t(f'Policy F above both reactive baselines; both contrasts {b1r}',
                             f'Policy F가 두 반응형 기준선보다 높음; 두 대비 모두 {b1r}'),
                           f'<a href="{ev}b1r_v1/analysis_summary.json">{t("analysis", "분석")}</a>'],
                          [('Target-motion replication', '표적 운동 재현'), 'RGB-D + LiDAR', tag('REPLICATED'),
                           f'<a href="{BLOB}results/target_motion_replication_7seed/README.md">{t("record", "기록")}</a>'],
                          [('BOIA reacquisition', 'BOIA 재획득'), 'RGB-D + LiDAR',
                           t(f'Shadow-only; Q02-B and Q03 review {tag("FAIL")} / {tag("HOLD")}; G5 {tag("HOLD")}',
                             f'shadow 전용; Q02-B, Q03 리뷰 {tag("FAIL")} / {tag("HOLD")}; G5 {tag("HOLD")}'),
                           f'<a href="../research/boia-progress.md">{t("summary", "요약")}</a>'],
                          [('Sensor-fusion corrections S-L1', '센서 융합 보정 S-L1'), 'RGB-D + LiDAR',
                           t(f'S-L1A/B/C/D v1 {tag("GO")} in their recorded scopes', f'S-L1A/B/C/D v1, 기록된 범위 안에서 {tag("GO")}'),
                           f'<a href="{ev}s_l1c_v2_2026-10-18/QUALIFICATION.md">{t("qualification", "검증")}</a>'],
                          [('KROC2027 study', 'KROC2027 연구'), 'RGB-D + LiDAR',
                           t(f'H-A {tag("SUPPORTED")}; H-A2/I_A and H-B {tag("INCONCLUSIVE")}',
                             f'H-A {tag("SUPPORTED")}; H-A2/I_A와 H-B {tag("INCONCLUSIVE")}'),
                           f'<a href="{ev}mt_precision_review_2026-10-16/README.md">{t("review", "리뷰")}</a>'],
                      ], nowrap_cols=(1,)) + f'<p class="more"><a href="../EXPERIMENTS.md">{t("All experiment families →", "전체 실험 계열 →")}</a></p>')

    pages = section('pages', 'Other pages', '다른 페이지', 'Where the details are.', '세부 내용은 아래 페이지에 있습니다.',
                    table('Other pages', '다른 페이지', [('Page', '페이지'), ('What it is', '내용')], [
                        [f'<a href="vnext-design.html">{t("vNext design", "vNext 설계")}</a>',
                         ('Design figures of the current line: perception, world model, safety filter.', '현재 라인의 설계 그림: 인식, 월드 모델, 안전 필터.')],
                        [f'<a href="field-2026-11-26.html">{t("Field data", "현장 데이터")}</a>',
                         ('Hand-held OAK-D depth recordings from 2026-11-26, with a script that re-runs the checks.', '2026-11-26 손으로 든 OAK-D 깊이 기록과 검증을 다시 돌리는 스크립트.')],
                        [f'<a href="{ARCHIVE}">{t("Policy F research page", "Policy F 연구 페이지")}</a>',
                         ('The front page until 2026-12-09: system, results, BOIA and the browser preview.', '2026-12-09까지의 첫 페이지: 시스템, 결과, BOIA, 브라우저 미리보기.')],
                        [f'<a href="figures.html">{t("Publication figures", "논문 그림")}</a>',
                         ('Policy F figures with editable sources.', '편집 가능한 원본이 있는 Policy F 그림.')],
                        [f'<a href="evidence.html">{t("Evidence ledger", "근거 목록")}</a>',
                         ('Claims, sources and limits of the historical results.', '과거 결과의 주장, 출처, 한계.')],
                        [f'<a href="renderer-contract-v1.html">{t("Renderer contract", "렌더러 계약")}</a>',
                         ('Renderer characterisation of the Policy F line.', 'Policy F 라인의 렌더러 특성 분석.')],
                        [f'<a href="archive-2026-09-13.html">{t("Older site versions", "이전 사이트 버전")}</a>',
                         ('Archived pages, kept unchanged.', '보관된 페이지(변경 없이 보존).')],
                        [f'<a href="../PROJECT_STATE.md">{t("Project state", "프로젝트 현황")}</a>',
                         ('Repository file: the line, the rules and the open problems, kept current.', '저장소 문서: 라인, 규칙, 남은 문제를 최신으로 유지.')],
                    ]))

    head = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="MOTAR: simulation research on finding a moving drone among obstacles and watching it at close range without contact. Current status, rules and earlier lines, in English and Korean.">
<meta name="theme-color" content="#f9faf9"><title>MOTAR · Overview</title>
<link rel="stylesheet" href="front.css?v=20261209"><script src="lang.js?v=20261209"></script></head>
<body class="front"><a class="skip-link" href="#main">{t("Skip to content", "본문 바로가기")}</a>
<header class="masthead"><div class="nav-inner"><a class="wordmark" href="index.html">MOTAR</a><nav aria-label="Primary">{NAV}</nav>{LANG_SWITCH}</div></header>
<main id="main" class="page">'''
    foot = f'''</main>
<footer class="site-footer"><p>{t("MOTAR · simulation research · generated by tools/build_front_page.py", "MOTAR · 시뮬레이션 연구 · tools/build_front_page.py로 생성")}</p><nav aria-label="Resources"><a href="{PUBLIC}">{t("Public code", "공개 코드")}</a><a href="{PUBLIC}/blob/main/CITATION.cff">{t("Citation", "인용")}</a><a href="https://github.com/joshualikaist/MOTAR/blob/main/THIRD_PARTY_LICENSES.md">{t("Licenses", "라이선스")}</a></nav></footer>
</body></html>
'''
    return head + hero + about + status + rules + history + pages + foot


def main():
    rec = json.loads(DATA.read_text(encoding='utf-8'))
    if '--refresh' in sys.argv:
        rec = refreshed(rec)
        DATA.write_text(json.dumps(rec, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    text = build(rec)
    if '--check' in sys.argv:
        ok = PAGE.read_text(encoding='utf-8') == text
        print('front page: ' + ('PASS' if ok else 'STALE'))
        return 0 if ok else 1
    PAGE.write_text(text, encoding='utf-8')
    print(PAGE)
    return 0


if __name__ == '__main__':
    sys.exit(main())
