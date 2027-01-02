"""Static ablation. Match and transplant local source without looking at the test traces."""

from mosaic.restoration import plan, propose, static

from .pcrr_search import BUDGET, main


def structural(session, method):
    versions, sites, programs = plan(session.base, session.donor)
    for tree, decision in propose(versions, sites, static(sites), programs):
        session.query(tree, decision)
        if session.answer or len(session.used) == BUDGET:
            break
    session.skips.extend(programs.skipped)
    return {"sites": len(sites), "duplicates": programs.duplicates}


if __name__ == "__main__":
    main(("structure",), structural)
