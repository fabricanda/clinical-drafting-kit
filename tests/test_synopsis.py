"""Tabular synopsis: built by code, so these run with no API key."""
import pathlib
import re

from fcd import power, synopsis
from fcd.cli import _load_syn

EX = pathlib.Path(__file__).parent.parent / "examples"
P3 = _load_syn(EX / "exm101_ad_ph3" / "study.yaml")
P2 = _load_syn(EX / "nvt220_htn_ph2" / "study.yaml")


def test_power_matches_reference_values():
    # Reference values computed independently (normal approximation; noncentral t) on 2026-12-17.
    assert power.power_two_proportions(0.35, 0.10, 200) > 0.9999
    c = P3.power_calcs[1]
    assert power.n_per_arm(c, 0.9) == 57 and power.n_per_arm(c, 0.9, 0.025) == 67
    assert round(power.power_two_means(8, 12, 50), 3) == 0.910
    assert round(power.power_two_means(8, 12, 45), 3) == 0.879
    assert power.n_per_arm(P2.power_calcs[0], 0.9) == 49
    assert power.pct(0.999999) == "over 99.99%"  # never prints 100%


def test_twelve_rows_and_tbd_marks_equal_open_items():
    for syn in (P3, P2):
        doc = synopsis.build(syn)
        assert [r.number for r in doc.rows] == list(range(1, 13))
        body = synopsis.to_markdown(doc).split("## Protocol synopsis")[1].split("## Open items")[0]
        assert len(re.findall(r"\[TBD", body)) == len(doc.open_items) > 0


def test_phase3_findings():
    titles = [t for t, _ in synopsis.build(P3).findings]
    assert "No success rule." in titles
    assert "Sample size is unexplained." in titles
    assert "Schedule does not match the text." in titles
    assert "Estimand is incomplete." in titles


def test_phase2_findings_and_decision_rule():
    doc = synopsis.build(P2)
    titles = [t for t, _ in doc.findings]
    assert "Power claim ignores dropout." in titles
    assert "The go threshold sits on the significance line." in titles
    assert "No success rule." not in titles
    assert "Decision rule." in synopsis.to_markdown(doc)


def test_eligibility_doses_and_endpoints_are_verbatim():
    for syn in (P3, P2):
        md = synopsis.to_markdown(synopsis.build(syn))
        for text in syn.key_inclusion[:6] + syn.key_exclusion[:5] + [e.name for e in syn.endpoints] + [a.dose for a in syn.arms]:
            assert text in md


def test_no_stated_success_rule_is_never_invented():
    md = synopsis.to_markdown(synopsis.build(P3))
    assert "**Success.** [TBD]" in md


def test_html_renders_with_layout_classes():
    h = synopsis.to_html(synopsis.build(P2))
    assert h.startswith("<!DOCTYPE html>") and 'class="find"' in h and 'class="tbd"' in h and 'class="der"' in h
