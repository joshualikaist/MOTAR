"""Build the bilingual research history from the original vNext record."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'docs/status/data/vnext_design_2026-11-30.json'
PAGE = ROOT / 'docs/status/vnext-design.html'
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

STYLE = """
main{overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
main [lang=ko]{word-break:keep-all}
.intro{padding:56px 0 16px}
.intro h1{font-size:clamp(36px,5vw,60px);letter-spacing:-.04em;line-height:1.14;padding:12px 0 16px}
.intro p{max-width:660px}
.intro a{display:inline-block;margin-top:16px;font-weight:650}
figure{margin:44px 0 0;border-top:2px solid var(--ink);padding:18px 0 0}
figcaption{display:grid;grid-template-columns:1fr 2fr;gap:24px;align-items:baseline}
figcaption h2{font-size:23px;line-height:1.3;letter-spacing:-.02em}
figcaption p,.note{font-size:15px;color:var(--muted)}
.track{display:grid;grid-template-columns:repeat(3,1fr);list-style:none;padding:0;margin:34px 0 0}
.track li{border-top:1px solid var(--blue);padding:20px 20px 0 0;position:relative}
.track li:before{content:"";position:absolute;top:-7px;left:0;width:11px;height:11px;background:var(--bg);border:1px solid var(--blue);border-radius:50%}
.track li:nth-child(2):before{background:var(--blue)}
.track li:last-child:before{background:var(--teal);border-color:var(--teal);border-radius:0}
.track strong{display:block;font:600 19px/1.4 var(--sans);margin-bottom:6px}
.track li,.ledger{font-size:15px}
.plot{background:var(--paper);margin:24px 0 14px;padding:6px 18px}
.series{display:grid;grid-template-columns:1fr 3fr 88px;align-items:center;gap:20px;padding:14px 0}
.series+.series,.ledger div+div{border-top:1px solid var(--rule-soft)}
.series b{text-align:right;white-space:nowrap;font:600 16px var(--mono)}
.dots{display:grid;grid-template-columns:repeat(var(--count),minmax(0,1fr));gap:3px}
.dots i{box-sizing:border-box;width:100%;aspect-ratio:1;border:1px solid #90a8b6;border-radius:50%}
.dots .event{background:#8d432d;border-color:#8d432d}
.interval{margin:26px 0 14px;display:flex;align-items:center;gap:20px}
.interval b{display:block;line-height:1.1;color:var(--blue);font-size:clamp(32px,5vw,56px);letter-spacing:-.04em}
.interval div:last-child{text-align:right}
.interval small{font-size:14px}
.rule{flex:1;border-top:2px solid var(--blue);display:flex;align-items:center;justify-content:space-between}
.rule:before,.rule:after{content:"";background:var(--blue);margin-top:-2px}
.rule:before{width:12px;height:12px;border-radius:50%}
.rule:after{height:32px;width:2px}
.ledger{margin:22px 0 0;padding:0}
.ledger div{display:grid;grid-template-columns:1fr 2fr;gap:24px;padding:14px 0}
.ledger dt{font:600 14px/1.6 var(--mono);color:var(--blue)}
.ledger dd{margin:0}
#sources{display:flex;gap:12px 24px;flex-wrap:wrap;border-top:1px solid var(--rule);padding-top:20px;font-size:14px}
@media(max-width:720px){
.intro{padding-top:34px}
figcaption,.ledger div{grid-template-columns:1fr;gap:8px}
.track{grid-template-columns:1fr;margin-left:8px}
.track li{border:0;border-left:1px solid var(--blue);padding:0 0 24px 22px}
.track li:before{left:-7px;top:6px}
.track li:last-child{padding-bottom:0;border-color:transparent}
.plot{padding:0 12px}
.series{grid-template-columns:minmax(0,1fr) auto;gap:10px}
.dots{grid-column:1/-1;grid-row:2}
.interval{gap:8px}.interval div{max-width:39%}
}
"""


def bi(en, ko):
    return f'<span lang="en">{en}</span> <span lang="ko">{ko}</span>'


def figure(anchor, title, description, plot):
    return f"""<figure id="{anchor}" aria-labelledby="fig-{anchor}">
<figcaption><h2 id="fig-{anchor}">{bi(*title)}</h2><p>{bi(*description)}</p></figcaption>
{plot}</figure>"""


def build():
    rec = json.loads(DATA.read_text(encoding='utf-8'))
    values = rec['values']

    def d(key):
        return values[key]['display']

    def series(label, events, total):
        n, count = values[total]['value'], values[events]['value']
        if not 0 <= count <= n:
            raise ValueError(events)
        marks = '<i class="event"></i>' * count + '<i></i>' * (n - count)
        return (f'<div class="series"><span>{bi(*label)}</span>'
                f'<div class="dots" aria-hidden="true" style="--count:{n}">{marks}</div>'
                f'<b>{d(events)} / {d(total)}</b></div>')

    history = figure('mission', ('Research history', '연구의 흐름'),
                     ('The definition of success changed after the original proposal. '
                      'Compare results only within the same evaluation protocol.',
                      '초기 제안 이후 성공의 정의가 바뀌었습니다. 평가 기준이 같은 결과끼리만 비교할 수 있습니다.'), f"""
<ol class="track">
<li><strong>{bi('Original proposal', '초기 제안')}</strong>
{bi('The original design set out questions for simulation.', '초기 설계안은 시뮬레이션에서 검토할 질문을 정리했습니다.')}</li>
<li><strong>{bi('Archived evaluation', '과거 평가')}</strong>
{bi('X1 measured a specific error in simulation.', 'X1은 시뮬레이션에서 특정 오류가 발생하는지 측정했습니다.')}</li>
<li><strong><a href="k48-review.html#comparison">{bi('Current comparison', '현재 비교 결과')} ↗</a></strong>
{bi('The current review compares saved models under matched conditions.', '최근 검토에서는 같은 조건에서 저장된 모델들을 비교했습니다.')}</li>
</ol>""")
    rows = [
        series(('Stage A · per condition', 'A단계 · 조건별'), 'x1_stage_a_event_episodes', 'x1_stage_a_episodes'),
        series(('Control A', '대조군 A'), 'x1_ctrl_unknown_events', 'x1_ctrl_episodes'),
        series(('Control B', '대조군 B'), 'x1_ctrl_fs60_events', 'x1_ctrl_episodes'),
    ]
    cells = d('x1_stage_a_cells')
    sample = figure('perception', ('X1 event counts', 'X1 오류 발생 횟수'),
                    ('Each dot represents an episode. Filled dots count episodes with the recorded error. '
                     'Dots are grouped by outcome, independent of run order.',
                     '점 하나는 에피소드 하나입니다. 오류가 발생한 에피소드를 채운 점으로 표시하고 결과별로 모았습니다.'), f"""
<div class="plot">{''.join(rows)}</div>
<p class="note">{bi(f'Each of the {cells} Stage A conditions used the same episodes. Both controls failed the check.',
                    f'A단계의 {cells}개 조건에 같은 에피소드를 사용했습니다. 대조군은 모두 검사를 통과하지 못했습니다.')}</p>""")
    bound = d('x1_stage_a_share_upper_pct')
    interval = figure('world-model', ('What zero tells us', '오류를 관측하지 못했을 때'),
                      ('With a small sample, an error can go unseen. The upper confidence limit describes '
                       'the uncertainty in the share of episodes with an error.',
                       '표본이 작으면 오류를 한 번도 보지 못할 수 있습니다. 신뢰상한은 오류가 발생한 에피소드 비율의 불확실성을 보여 줍니다.'), f"""
<div class="interval">
<div><b>{d('x1_stage_a_event_episodes')}%</b><small>{bi('Observed share', '관측 비율')}</small></div>
<span class="rule" aria-hidden="true"></span>
<div><b>{bound}%</b><small>{bi('Upper limit (95 % CI)', '신뢰상한 (95 % CI)')}</small></div>
</div>
<p class="note">{bi('This limit applies to the Stage A error metric only. It is not a collision bound.',
                    '이 상한은 A단계 오류 지표에만 적용됩니다. 충돌 확률의 상한은 아닙니다.')}</p>""")
    scope = figure('safety-filter', ('Evidence by status', '근거별 판정'),
                   ('These labels belong to the original study. The current review reports its own tests separately.',
                    '초기 연구의 판정입니다. 현재 검토에서 수행한 실험은 따로 보고합니다.'), f"""
<dl class="ledger" id="status">
<div><dt>{d('x1_status')}</dt><dd>{bi('X1 met its criterion within the recorded simulation conditions.',
                                    'X1은 기록된 시뮬레이션 조건에서 판정 기준을 충족했습니다.')}</dd></div>
<div><dt>DEV</dt><dd>{bi('The exploratory comparison was not a gate. The software check was not a flight.',
                         '탐색적 비교는 공식 판정에 쓰이지 않았습니다. 소프트웨어 점검은 비행 시험이 아닙니다.')}</dd></div>
<div><dt>NOT_RUN</dt><dd>{bi('The original record lists X2-F, X3 and X4 as pending.',
                             '초기 기록에서 X2-F, X3, X4는 미실시 상태였습니다.')}</dd></div>
<div><dt>{bi('Scope', '해석 범위')}</dt><dd>{bi('No real-flight claim. No state-of-the-art claim.',
                                         '실비행 성능이나 최고 수준의 성능을 입증하지 않았습니다.')}</dd></div>
</dl>""")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>MOTAR · vNext design history</title>
<link rel="stylesheet" href="front.css?v=20261209"><style>{STYLE}</style><script src="lang.js?v=20261209"></script></head>
<body class="front"><a class="skip-link" href="#main">{bi('Skip to content', '본문으로 이동')}</a>
<header class="masthead"><div class="nav-inner"><a class="wordmark" href="index.html">MOTAR</a><nav aria-label="Primary">{NAV}</nav>{LANG_SWITCH}</div></header>
<main class="page" id="main">
<header class="intro"><p class="eyebrow">{bi('Design archive', '설계 기록')} · {rec['date']}</p>
<h1>{bi('vNext design history', 'vNext 설계의 변천')}</h1>
<p>{bi('How much confidence can we place in a simulation that recorded no errors? '
       'The original study’s controls show why the answer depends on the test conditions.',
       '오류가 관측되지 않은 시뮬레이션 결과를 얼마나 신뢰할 수 있을까요? 대조군 결과를 보면 시험 조건에 따라 해석이 달라집니다.')}</p>
<a href="k48-review.html">{bi('Read the current <code>k48</code> review', '현재 <code>k48</code> 검토 결과 읽기')} →</a></header>
{history}
{sample}
{interval}
{scope}
<nav id="sources" aria-label="Sources · 출처">
<a href="data/{DATA.name}">{bi('Original data', '원자료')} · JSON</a>
<a href="evidence.html">{bi('Evidence index', '근거 목록')}</a>
<a href="k48-review.html#sources">{bi('Current sources', '현재 검토 자료')}</a>
</nav></main></body></html>
"""


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    page = build()
    if parser.parse_args().check:
        if PAGE.read_text(encoding='utf-8') != page:
            raise SystemExit('Rebuild with tools/build_vnext_design_page.py')
    else:
        PAGE.write_text(page, encoding='utf-8')
