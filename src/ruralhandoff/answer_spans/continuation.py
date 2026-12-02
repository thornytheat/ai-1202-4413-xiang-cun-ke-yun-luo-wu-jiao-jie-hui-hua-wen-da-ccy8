from dataclasses import dataclass

from ..lost_property_terms.service import token_values


@dataclass(frozen=True)
class AnswerSpansContinuation:
    """What a follow-up round may still inherit from an earlier receipt.

    ``carried`` is the context the earlier round may pass on, ``withheld`` the
    wording that belonged only to clauses the reader can no longer use.  The
    status records whether the remaining public clue still points at the same
    handoff and whether anything is left to continue from.
    """

    carried: tuple[str, ...] = ()
    withheld: tuple[str, ...] = ()
    clues: tuple[str, ...] = ()
    withheld_clues: tuple[str, ...] = ()
    status: str = 'not_continuation'
    reason: str | None = None

    def describe(self):
        return {'status': self.status, 'carried': list(self.carried), 'withheld': list(self.withheld),
                'clues': list(self.clues), 'withheld_clues': list(self.withheld_clues), 'reason': self.reason}


def adjudicate(saved, authorized):
    """Split an earlier receipt into publicly usable and quarantined clues.

    ``authorized`` holds the clause references the caller may use right now.
    A context word is withheld only when every earlier citation that used it
    has lost authorization, so materially public wording keeps a reference
    such as "那件怎么交" connected.  When the leading citation is withheld the
    remaining public excerpt may describe a different handoff point; that is
    reported instead of being presented as the same answer.
    """
    spans = tuple((saved.get('details') or {}).get('citations') or ())
    prior = tuple(dict.fromkeys(saved.get('context_terms') or ()))
    if not spans:
        return AnswerSpansContinuation(status='no_prior_clue', reason='prior_round_has_no_source')
    usable_vocab = set()
    withheld_vocab = set()
    usable_ids = []
    withheld_ids = []
    first_usable = None
    first_withheld = None
    for position, span in enumerate(spans):
        identifier = span.get('identifier')
        vocab = set(token_values(span.get('quote', '')))
        if identifier in authorized:
            usable_ids.append(identifier)
            usable_vocab |= vocab
            if first_usable is None:
                first_usable = position
        else:
            withheld_ids.append(identifier)
            withheld_vocab |= vocab
            if first_withheld is None:
                first_withheld = position
    withheld = tuple(term for term in prior if term in withheld_vocab and term not in usable_vocab)
    carried = tuple(term for term in prior if term not in withheld)
    if not usable_ids:
        # Nothing from the earlier round may be quoted or carried on.
        return AnswerSpansContinuation((), withheld, (), tuple(withheld_ids),
                                       'no_public_clue', 'quoted_clue_withheld')
    if first_withheld is not None and (first_usable is None or first_withheld < first_usable):
        # The earlier answer led with a clause the reader has since lost.  The
        # public half may be about a different handoff point.
        return AnswerSpansContinuation(carried, withheld, tuple(usable_ids), tuple(withheld_ids),
                                       'point_withheld', 'leading_clue_withheld')
    return AnswerSpansContinuation(carried, withheld, tuple(usable_ids), tuple(withheld_ids),
                                   'public_clue_available')
