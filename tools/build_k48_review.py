"""Rebuild the bilingual evidence guide from committed records with Python 3."""
import argparse
import json
from pathlib import Path
from build_front_page import NAV, LANG_SWITCH, p, section, table, t

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT/'docs/status/k48-review.html'
SOURCES = {
    'Plan': 'vnext_t120_2026-12-09/PLAN_T120_2026-12-09.json',
    'T120': 'vnext_t120_2026-12-09/RESULT_T120_2026-12-09.json',
    'PPO': 'vnext_ppo_measured_2026-12-12/SUMMARY.json',
    'Latency': 'vnext_ppo_latency_2026-12-13/SUMMARY.json',
    'Frames': 'vnext_photo_eval_2026-12-13/field.json',
    'Labels': 'vnext_photo_eval_2026-12-13/labels.json',
    'Replay': 'vnext_photo_eval_2026-12-13/summary.json',
}


SUMMARY = ROOT/'docs/status/data/k48-summary.json'


def public_summary(raw):
    """Only the statistics needed by the page. No raw examples, paths or weights."""
    plan = raw['Plan']
    def subset(conditions):
        return {k: {'counts': v['counts']} for k,v in conditions.items()}

    def groups(group):
        return {k: {'conditions': subset(group[k]['conditions'])} for k in ('170','205','all')}

    frames, labels = raw['Frames'], raw['Labels']
    if frames.keys() != labels.keys() or any(len(frames[k]) != len(labels[k]) for k in frames):
        raise ValueError('unmatched frames')
    boxed = [r for k in frames for r,b in zip(frames[k],labels[k]) if isinstance(b,list)]
    high = [r for r in boxed if r['visible'] and r['confidence'] >= .5]
    replay = raw['Replay']['rows']
    ids = {s:i for i,s in enumerate(sorted({r['scene'] for r in replay}))}
    return {
        'Plan': {'side': 2*plan['environment']['bench_config']['arena_half_m'],
                 'seconds': plan['common']['bench']['episode_s'],
                 'bars': sorted({cell['bars'] for cell in plan['population']['test']})},
        'T120': {'decision': {'primary': raw['T120']['decision']['primary']}},
        'PPO': {'by_policy': {key: groups(values) for key,values in raw['PPO']['by_policy'].items()}},
        'Latency': {'comparisons': {key: groups(values) for key,values in raw['Latency']['comparisons'].items()}},
        'Frames': {'boxed':len(boxed),'high':len(high),'inside':sum(r['inside'] for r in high)},
        'Replay': {'rows':[dict(scene=ids[r['scene']],camera=r['camera'],outcome=r['outcome'],
                                 accepted=bool(r['accepted']),first=r['first'] is not None) for r in replay]},
    }


def records():
    summary = json.loads(SUMMARY.read_text())
    paths = {k:ROOT/'docs/evidence'/v for k,v in SOURCES.items()}
    if all(path.is_file() for path in paths.values()):
        if summary != public_summary({k: json.loads(path.read_text()) for k,path in paths.items()}):
            raise ValueError('stale published summary')
    return summary


STYLES = """
.front .page{word-break:keep-all;overflow-wrap:anywhere}
.front .hero{padding:40px 0 24px}
.front .hero h1{font-size:clamp(32px,5vw,54px);line-height:1.2}
.front .block{padding-bottom:36px}
.front :is(#design,#claims) td{white-space:normal;min-width:8em}
.front :is(#design,#claims) td+td{min-width:14em}
.front .more a{display:inline-block;padding:4px 0}
#comparison{margin:0;scroll-margin-top:96px;border-bottom:1px solid var(--rule)}
#comparison figcaption{padding:30px 0 20px}
#comparison .spread{display:grid;grid-template-columns:1fr 1fr;background:var(--paper);
 border-block:1px solid var(--ink);padding:28px 0;font-variant-numeric:tabular-nums}
#comparison .spread>div{padding:0 clamp(16px,3vw,40px)}
#comparison .spread>div+div{border-left:1px solid var(--rule)}
#comparison caption,#comparison h3{font:650 16px/1.5 var(--sans);padding:0 0 16px;margin:0;color:var(--ink)}
#comparison th,#comparison td{padding:10px 6px;vertical-align:middle}
#comparison th{font-size:13px;white-space:normal;color:var(--muted)}
#comparison thead th+th,#comparison td{text-align:right}
#comparison td{font-size:21px}
#comparison .changed{background:var(--wash);font-weight:650}
#comparison .split{display:flex;height:26px;margin:10px 0 16px}
#comparison .split i:first-child{background:var(--muted);border-right:2px solid white}
#comparison .split i:last-child{background:var(--blue)}
#comparison .ends{display:flex;justify-content:space-between;gap:12px}
#comparison .ends div:last-child{text-align:right}
#comparison strong{display:block;font-size:32px;line-height:1.25}
#comparison .note,#comparison .ends{font-size:14px}
#comparison .summary{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:8px;padding:18px 0}
#comparison .summary b{font-family:var(--mono);font-size:14px}
@media(max-width:760px){
 #comparison .spread{grid-template-columns:1fr;gap:22px;padding:20px 0}
 #comparison .spread>div+div{border:0;border-top:1px solid var(--rule);padding-top:20px}
}
@media print{#comparison{break-inside:avoid;print-color-adjust:exact}.masthead,.hero .more{display:none}}
"""


def evidence_figure(pair):
    n, gains, losses = pair['n'], pair['only_a'], pair['only_b']
    both = pair['a'] - gains
    neither = n - both - gains - losses
    if both != pair['b'] - losses or min(both, gains, losses, neither) < 0:
        raise ValueError('inconsistent paired outcomes')
    changed = gains + losses
    net = gains - losses
    success = t('Success', '성공')
    failure = t('Failure', '실패')
    return f"""
<figure id="comparison">
<figcaption>
<h2>{t(f'{changed} scenes changed outcome', f'결과가 달라진 장면은 {changed}개')}</h2>
{p(f'T120 compared k36 and k48 on the same {n:,} scenes. The shaded cells count scenes where only one checkpoint succeeded.',
   f'T120은 같은 장면 {n:,}개에서 k36과 k48을 비교했습니다. 음영 칸은 한쪽만 성공한 장면입니다.')}
</figcaption>
<div class="spread">
<div><table>
<caption>A &nbsp; {t('All paired scenes', '전체 장면 교차표')}</caption>
<thead><tr><th scope="col">{t('Scenes', '장면 수')}</th><th scope="col">k48 {success}</th><th scope="col">k48 {failure}</th></tr></thead>
<tbody>
<tr><th scope="row">k36 {success}</th><td>{both:,}</td><td class="changed">{losses:,}</td></tr>
<tr><th scope="row">k36 {failure}</th><td class="changed">{gains:,}</td><td>{neither:,}</td></tr>
</tbody></table></div>
<div>
<h3>B &nbsp; {t('Among the disagreements', '한쪽만 성공한 장면의 분포')}</h3>
<div class="ends">
<div>{t('k36 only','k36만 성공')}<strong>{losses:,}</strong></div>
<div>{t('k48 only','k48만 성공')}<strong>{gains:,}</strong></div>
</div>
<div class="split" aria-hidden="true"><i style="flex:{losses}"></i><i style="flex:{gains}"></i></div>
{p(f'k48 changed total completions by {net:+d} ({100*net/n:+.2f} percentage points across all scenes).',
   f'전체 장면에서 k48의 성공 건수 차이는 {net:+d}건, 성공률 차이는 {100*net/n:+.2f}%p입니다.', 'note')}
</div>
</div>
<div class="summary"><span>{t('The paired test did not establish k48 superiority.', '쌍체 검정에서 k48의 우위는 확인되지 않았습니다.')}</span>
<b>McNemar · {t('exact', '정확 검정')} p = {pair['mcnemar_exact_p']:.3f}</b></div>
</figure>"""


def claims():
    return section('claims', 'How to verify the claim', '우위 주장을 검토하는 순서',
        'T120 compares checkpoints of one network. It cannot rank architectures. An inconclusive result also leaves equivalence unproven.',
        'T120은 같은 신경망의 학습 시점을 비교했습니다. 이 결과로 구조별 순위를 매길 수 없고, 두 시점의 성능이 같다고 단정할 수도 없습니다.',
        table('Review checklist', '검토 항목', [('Question','질문'),('Evidence to check','확인할 근거')], [
            [('Comparability','비교 가능성'), ('Check that both records use the same cases, exclusions and outcome definition.',
              '두 기록의 사례 목록, 제외 기준, 성공 판정 기준이 일치하는지 확인합니다.')],
            [('Pairing','쌍체 검정'), ('Recount the two shaded cells from matched records and verify the exact McNemar result.',
              '사례별 기록을 대조해 음영 칸을 다시 집계하고 McNemar 정확 검정 결과를 확인합니다.')],
            [('Confounding','교란 요인'), ('Flag settings that changed together and any selection of cases after outcomes were known.',
              '함께 바뀐 조건과 결과를 본 뒤 선별한 사례를 표시합니다.')],
            [('Replication','독립 반복'), ('Look for independent replications and report variation across them. Repeated cases alone do not show reproducibility.',
              '독립적인 반복 연구가 있는지 확인하고 연구 간 변동 폭을 보고합니다. 같은 사례의 반복만으로 재현성을 판단할 수 없습니다.')]]))


def build(data):
    paired = data['T120']['decision']['primary']
    n = paired['n']
    policies = data['PPO']['by_policy']
    native = policies['CTRL']['all']['conditions']['native']['counts']
    measured = policies['CTRL']['all']['conditions']['measured_v1']['counts']
    initial = policies['INITIAL']['all']['conditions']['native']['counts']
    if (native['success'], initial['success']) != (paired['a'], paired['b']):
        raise ValueError('T120 control mismatch')
    def percent(count):
        return f'{count/n:.2%}'
    def row(label, counts):
        if sum(counts.values()) != n:
            raise ValueError('population mismatch')
        return [label, f"{counts['success']:,}/{n:,}", percent(counts['success']),
                f"{counts['never_detected_timeout']+counts['detected_timeout']:,}",
                f"{counts['obstacle_crash']+counts['target_collision']:,}"]
    rows = [row(('Original simulation', '기존 시뮬레이션'), native),
            row(('Realism assumptions', '현실성 가정 추가'), measured)]
    for key, label in [('ZERO', ('No extra delay', '추가 지연만 제거')),
                       ('TEN', ('Shorter extra delay', '추가 지연 단축')),
                       ('NATIVE', ('Original timing model', '원래 명령 전달 방식'))]:
        arm = data['Latency']['comparisons'][key+'_vs_A']['all']['conditions']
        if arm['A']['counts'] != measured:
            raise ValueError('latency control mismatch')
        rows.append(row(label, arm[key]['counts']))
    guide = section('design','Why CNN and MLP?', '왜 CNN과 MLP를 썼을까?',
        'The initial port specified a compact policy. Later, the team kept it so PPO could load the imitation learning weights exactly.',
        '처음에는 구현 범위를 줄이기 위해 소형 정책을 설계했습니다. 이후에는 모방학습 가중치를 PPO에 그대로 불러올 수 있도록 기존 구조를 유지했습니다.',
        table('What the design records establish','설계 기록에서 확인한 내용',
              [('Question','질문'),('Finding','확인한 내용')], [
            [('Architecture','신경망'), ('The k48 actor uses CNNs and an MLP. The earlier Transformer belongs to another research line.',
              'k48의 행동 선택 신경망은 CNN과 MLP를 씁니다. 기존 트랜스포머 정책은 별도 연구 계열입니다.')],
            [('Memory','기억'), ('The system keeps explicit state outside the actor. The actor has no recurrent hidden state. The proposed GRU was a candidate.',
              '시스템이 신경망 밖에 과거 정보를 저장합니다. 신경망 자체에는 순환 은닉 상태가 없습니다. 설계 그림의 GRU는 후보였습니다.')],
            [('Action chunking','행동 청킹'), ('The actor outputs a single time step. A longer output sequence would say nothing by itself about how much history a model retains.',
              '현재 정책은 한 시점의 행동을 출력합니다. 여러 시점의 행동을 한꺼번에 예측하더라도 과거를 얼마나 기억하는지는 별도 문제입니다.')],
            [('World model','월드 모델'), ('A stored map alone cannot demonstrate learned prediction of future observations.',
              '과거 관측을 지도에 기록했다는 사실만으로 미래 관측을 예측하는 능력을 학습했다고 볼 수 없습니다.')]] )
        + p('No matched Transformer comparison or isolated memory test is part of the k48 score.',
            'k48 성적표에는 트랜스포머와의 동등 조건 비교나 기억 능력만 분리한 검증이 없습니다.', 'note'))
    plan = data['Plan']
    side = plan['side']
    seconds = plan['seconds']
    bars = plan['bars']
    area = f'{side:g} × {side:g} m'
    scores = section('scores','Same policy, different assumptions','같은 정책에서 성적이 달라진 이유',
        'Each row uses the same k48 weights and paired layouts. The recorded judge requires cumulative observation. The initial simulation used an emulated detector.',
        '모든 행에서 같은 k48 가중치와 같은 장면을 사용했습니다. 성공 판정은 관측 시간을 누적하는 방식입니다. 기존 시뮬레이션에서는 검출을 모사했습니다.',
        p(f'{area} · {bars[0]} or {bars[1]} fixed obstacles · {seconds:g} s limit · {n:,} valid scenes',
          f'{area} · 고정 장애물 {bars[0]}개 또는 {bars[1]}개 · 제한 시간 {seconds:g}초 · 유효 장면 {n:,}개', 'note')
        + table('Paired simulation outcomes','동일 장면의 시뮬레이션 결과',
              [('Condition','조건'),('Completed','성공 / 전체'),('Rate','성공률'),('Timeout','시간 초과'),('Collision','충돌')],rows,(1,2,3,4))
        + p('The realism preset combines measurements and assumptions. The timing variants keep the other realism settings. Removing the added delay still leaves latency.',
            '현실성 조건은 실측값과 가정을 함께 사용했습니다. 지연 비교에서는 나머지 현실성 설정을 유지했습니다. 추가 지연을 제거해도 기본 지연은 남습니다.', 'note'))
    boxed, high, inside = (data['Frames'][k] for k in ('boxed','high','inside'))
    replay = data['Replay']['rows']
    base = [r for r in replay if '_phone' not in r['camera']]
    photos = [r for r in replay if '_phone' in r['camera']]
    if any({r['scene'] for r in replay if r['camera']==profile} != {r['scene'] for r in base}
           for profile in {r['camera'] for r in photos}):
        raise ValueError('unpaired photo replay')
    def group(title, cases):
        return [title, str(len(cases)), str(sum(r['outcome']=='success' for r in cases)),
                str(sum(r['accepted']==0 for r in cases))]
    field = section('scope','What the camera checks tell us','사진과 실제 영상에서 확인한 한계',
        f"The desktop replay reused {len(base)} selected scenes. Each phone preset changed the colours of multiple parts. These repeated cases cannot estimate an overall success rate.",
        f"데스크톱 재생 실험에서는 선택한 장면 {len(base)}개를 반복했습니다. 사진 조건은 여러 부품의 색을 함께 바꿨습니다. 이 결과로 전체 성공률을 추정할 수 없습니다.",
        table('Selected scenes only','선택한 장면에서의 비교',
              [('Appearance','외형'),('Runs','실행'),('Completed','성공'),('No accepted observation','유효 관측 없음')],
              [group(('Uniform paint','균일한 색'),base),group(('Phone colours','사진에서 추출한 색'),photos)],(1,2,3))
        + p(f"Separately, an independent model reviewer marked the aircraft in {boxed} OAK-D frames. Of {high} high-confidence responses, {inside} had a centre inside the approximate box. These labels lack human confirmation.",
            f"별도의 OAK-D 영상 검토에서 독립 검토 모델이 기체 위치를 표시한 프레임은 {boxed}장이었습니다. 신뢰도 기준을 통과한 {high}장 중 검출 중심이 표시 영역 안에 든 경우는 {inside}장이었습니다. 사람이 확정한 정답 라벨은 아닙니다.")
        + p('The replay did not establish whether the object was visible at each moment. These data cannot explain every earlier timeout.',
            '재생 실험에서는 매 순간 기체가 화면에 보였는지 기록하지 않았습니다. 과거의 모든 시간 초과를 인식 문제로 설명할 수 없습니다.', 'note'))
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>MOTAR · k48 | PPO</title><link rel="stylesheet" href="front.css?v=20261209">
<style>{STYLES}</style>
<script src="lang.js?v=20261209"></script></head><body class="front">
<a class="skip-link" href="#main">{t("Skip to content","본문 바로가기")}</a>
<header class="masthead"><div class="nav-inner"><a class="wordmark" href="index.html">MOTAR</a><nav aria-label="Primary">{NAV}</nav>{LANG_SWITCH}</div></header>
<main class="page" id="main"><header class="hero"><p class="eyebrow">MOTAR / DEV · 2026-12-14</p>
<h1>{t("How to read the k48 results","k48 성적표를 읽는 법")}</h1>
{p("The score measures task completion in simulation. Memory capacity and real flight remain unverified.","성공률은 시뮬레이션에서 과업을 마친 비율입니다. 기억 능력과 실비행 성능은 별도 검증이 필요합니다.","lead")}
<p class="more"><a href="#comparison">{t("Paired outcomes","장면별 비교")}</a> · <a href="#design">{t("Design","설계 근거")}</a> · <a href="#scores">{t("Results","조건별 성적")}</a> · <a href="#scope">{t("Limits","카메라 검증")}</a> · <a href="#claims">{t("Review","검토 절차")}</a> · <a href="#sources">{t("Sources","출처")}</a></p></header>
{evidence_figure(paired)}{guide}{scores}{field}{claims()}
<section class="block" id="sources"><h2>{t("Evidence and reading","검증 자료와 읽을거리")}</h2>
<p class="more"><a href="data/k48-summary.json">{t("Aggregate comparison records","비교에 사용한 집계 자료")} · JSON</a> · <a href="vnext-design.html">{t("Study history","연구 연혁")}</a></p>
{p("PPO training and field transfer remain on hold. No new experiment was run for this guide.","PPO 추가 학습과 실기 전환은 보류 중입니다. 이 해설은 기존 기록을 재집계했습니다.","note")}</section></main></body></html>
'''


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    content = build(records())
    if args.check:
        if PAGE.read_text() != content:
            raise SystemExit('stale k48 guide')
    else:
        PAGE.write_text(content)
