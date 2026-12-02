from collections import Counter
from dataclasses import replace
from itertools import groupby
from math import log1p

from .contracts import AnswerSpansDecision, AnswerSpansLine


def ordered(clause_candidates, penalty):
    return sorted(clause_candidates, key=lambda item: (*penalty(item), -item.match.relevance, item.clause_ref))


def allocate(clause_candidates, limit, amount, reason):
    remaining = amount
    accepted = []
    for clause_candidate in clause_candidates:
        allocated = min(remaining, clause_candidate.entry.processing_places)
        if allocated > 0:
            accepted.append(AnswerSpansLine(clause_candidate, allocated, reason))
            remaining -= allocated
        if remaining == 0 or len(accepted) == limit:
            break
    return tuple(accepted), remaining


def placed(desk_records, limit, quantity, why):
    return tuple(AnswerSpansLine(item, quantity, why) for item in desk_records[:limit])


def diversify(desk_records, limit, per_group, attribute, penalty):
    remaining = list(desk_records)
    used = Counter()
    handoff_citation_issued = []
    while remaining and len(handoff_citation_issued) < limit:
        valid = [item for item in remaining if used[getattr(item.entry, attribute)] < per_group]
        if not valid:
            break
        choice = min(valid, key=lambda c: (*penalty(c, used[getattr(c.entry, attribute)]),
                                           -c.match.relevance, c.clause_ref))
        used[getattr(choice.entry, attribute)] += 1
        remaining.remove(choice)
        handoff_citation_issued.append(choice)
    return handoff_citation_issued, dict(used)


def plan(clause_candidates, view, settings):
    details = {'continued': bool(view.query.continuation)}
    if details['continued'] and getattr(view, 'continuation', None) is not None:
        details['continuation'] = view.continuation.describe()
    if not clause_candidates:
        return AnswerSpansDecision(reasons={'no_candidates': 1}, details=details)
    return decide(clause_candidates, view, settings)


citation_reason = 'handoff_rule_with_quote'


def freshness_rank(item):
    return item.feature.value

from re import finditer
from ..lost_property_terms.service import token_values


def segments(citation_detail):
    for match in finditer(r'[^。！？!?；;\n]+[。！？!?；;]?', citation_detail):
        start, end = match.span()
        while start < end and citation_detail[start].isspace():
            start += 1
        while end > start and citation_detail[end - 1].isspace():
            end -= 1
        if end > start:
            yield start, end, citation_detail[start:end]


PROHIBITION = ('不得', '禁止', '严禁', '不准', '不许', '切勿', '勿')


def sentences(citation_detail):
    return tuple(segments(citation_detail))


def prohibition(text):
    return any(word in text for word in PROHIBITION)


def extend(citation_detail, position):
    """Keep an immediately following prohibition attached to the quoted procedure.

    The returned span stays a contiguous slice of the original paragraph so a
    reader can verify the exact source interval.
    """
    begin, end, text = position
    for next_begin, next_end, next_text in sentences(citation_detail):
        if next_begin <= begin or next_end <= end:
            continue
        gap = citation_detail[end:next_begin]
        if gap and not gap.isspace():
            break
        if not prohibition(next_text):
            break
        end = next_end
        text = citation_detail[begin:end]
    return begin, end, text


def evidence(clause, desired, prior):
    best = None
    for begin, end, text in segments(clause.original_paragraph):
        contents = set(token_values(text))
        evidence_terms = contents & desired
        if not evidence_terms:
            continue
        continuity = contents & prior
        support = (2 * len(evidence_terms) + len(continuity)) / (1 + len(contents) ** 0.5)
        scored = (-support, -len(evidence_terms), begin, end, text)
        if best is None or scored < best:
            best = scored
    if best is None:
        return None
    begin, end, text = extend(clause.original_paragraph, best[2:])
    return best[:2] + (begin, end, text)


def inherited(view, desired):
    """Earlier-turn terms a follow-up may still use for this round."""
    if not view.query.continuation:
        return set()
    if view.continuation is None:
        return set(view.query.context_terms) - desired
    if view.continuation.status != 'public_clue_available':
        # The carried handoff point could not be confirmed, so earlier wording
        # must not steer this round's candidates or ranking.
        return set()
    return set(view.continuation.carried) - desired


def decide(clause_candidates, view, settings):
    desired = set(view.query.terms)
    continuation = getattr(view, 'continuation', None)
    followup = bool(view.query.continuation)
    if not followup:
        continuation = None
    prior = inherited(view, desired)
    details = {'continued': followup}
    if continuation is not None:
        details['continuation'] = continuation.describe()
    clause_candidates = [item for item in clause_candidates if item.match.coverage >= settings['minimum_support']]
    relevant = desired | prior if followup else desired
    sources = []
    for item in clause_candidates:
        quote = evidence(item.entry, relevant, prior)
        if quote is None or -quote[0] < settings['excerpt_support']:
            continue
        sources.append((*quote[:2], freshness_rank(item), item.clause_ref, quote[2:], item))
    sources.sort(key=lambda option: option[:4])
    seen = set()
    excerpts = []
    handoff_citation_issued = []
    for _, _, _, _, (left, right, text), item in sources:
        normalized = tuple(token_values(text))
        if normalized in seen:
            continue
        handoff_citation_issued.append(AnswerSpansLine(item, 1, citation_reason))
        seen.add(normalized)
        excerpts.append({'identifier': item.clause_ref, 'start': left, 'end': right, 'quote': text})
        if len(handoff_citation_issued) == view.limit:
            break
    if not handoff_citation_issued:
        reason = 'continuation_clue_withheld' if continuation is not None and continuation.status in ('no_prior_clue', 'no_public_clue') else 'insufficient_evidence'
        return AnswerSpansDecision(status='no_supported_answer', reasons={reason: 1}, details=details)
    return AnswerSpansDecision(tuple(handoff_citation_issued), 'cited', details=details | {'citations': excerpts})


def explain(plan, clause_candidates, view):
    cards = plan.details.get('citations',[])
    groups = {choice.clause_ref:choice.entry.route_district for choice in clause_candidates}
    segments = [(groups[fragment['identifier']], fragment['end']-fragment['start']) for fragment in cards]
    carried = set(plan.details.get('continuation', {}).get('carried', view.query.context_terms))
    return {'quoted_characters_per_route':dict(segments),'used_earlier_terms':len(carried),
            'eligible_sections':len(clause_candidates)}
