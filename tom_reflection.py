"""Offline paired evaluation. No automatic policy activation or model calls."""
from dataclasses import dataclass
from statistics import mean
import math

@dataclass(frozen=True)
class Outcome:
    case: str
    expected: str | None
    answer: str | None
    latency: float
    calls: int
    mandatory_pass: bool = True


def summarize(rows):
    rows=list(rows)
    if not rows or len({r.case for r in rows}) != len(rows):
        raise ValueError('Unique nonempty cases required')
    for r in rows:
        if not math.isfinite(r.latency) or r.latency < 0 or type(r.calls) is not int or r.calls < 0:
            raise ValueError('Invalid measurements')
    accepted=[r for r in rows if r.answer is not None]
    correct=sum(r.mandatory_pass and r.answer == r.expected for r in accepted)
    wrong=len(accepted)-correct
    return dict(n=len(rows), correct=correct, wrong=wrong, coverage=len(accepted)/len(rows),
                correct_abstentions=sum(r.answer is None and r.expected is None for r in rows),
                mean_calls=mean(r.calls for r in rows), p95=sorted(r.latency for r in rows)[math.ceil(.95*len(rows))-1])


def compare(baseline, candidate, min_cases=20):
    baseline,candidate=list(baseline),list(candidate)
    a,b=summarize(baseline),summarize(candidate)
    if {r.case:r.expected for r in baseline}!={r.case:r.expected for r in candidate}:
        raise ValueError('Identical labeled cases required')
    old={r.case:r for r in baseline}
    regressions=[r.case for r in candidate if old[r.case].answer==old[r.case].expected and old[r.case].mandatory_pass and (r.answer!=r.expected or not r.mandatory_pass)]
    reasons=[]
    if len(baseline)<max(20,min_cases): reasons.append('insufficient_cases')
    if regressions: reasons.append('regression')
    if b['wrong']>a['wrong'] or any(r.answer is not None and not r.mandatory_pass for r in candidate): reasons.append('unsafe_acceptance')
    if b['correct']<a['correct'] or b['coverage']<a['coverage']: reasons.append('quality_loss')
    if b['p95']>a['p95']*1.2 or b['mean_calls']>a['mean_calls']: reasons.append('resource_regression')
    if not (b['correct']>a['correct'] or b['wrong']<a['wrong'] or b['mean_calls']<a['mean_calls'] or b['p95']<a['p95']): reasons.append('no_measured_gain')
    return {'baseline':a,'candidate':b,'regressions':regressions,'reasons':reasons,'status':'blocked' if reasons else 'owner_review_required'}
