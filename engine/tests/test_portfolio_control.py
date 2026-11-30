from midas.portfolio_control import COHORT_KEYS, summarize_cohort
import pytest


def test_prospective_control_requires_matching_dates_and_excludes_old_returns():
    rows = [(key, "2026-11-29", .5, .1) for key in COHORT_KEYS]
    rows += [(key, "2026-11-30", .01, .02) for key in COHORT_KEYS]
    rows += [(COHORT_KEYS[0], "2026-12-01", .9, .1)]
    result = summarize_cohort(rows)
    assert result["sessions"] == 1
    assert result["unmatched_decision_dates"] == 1
    assert result["return"] == pytest.approx(.01)
    assert result["excess_return"] == pytest.approx(-.01)
    assert result["paper_qualified"] is False


def test_no_common_returns_stays_unavailable_and_duplicates_fail_closed():
    assert summarize_cohort([])["return"] is None
    row = (COHORT_KEYS[0], "2026-11-30", .01, .02)
    assert summarize_cohort([row])["sessions"] == 0
    with pytest.raises(ValueError, match="Duplicate"):
        summarize_cohort([row, row])
