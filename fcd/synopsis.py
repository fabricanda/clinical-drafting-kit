"""Tabular protocol synopsis: design findings on top, 12 rows, open items at the end.

Built from the study file by code alone. No model writes any of it, so every fact traces to a field,
every gap prints as [TBD], and every computed number is labelled 'derived'.

Inline markers used in block text:  {{TBD:note}}  a gap (note goes to Open items);  {{D}}  a derived value;
**text**  a label.
"""
from __future__ import annotations

import datetime as dt
import html
import re
from dataclasses import dataclass, field
from importlib import resources
from typing import List, Optional, Tuple

from . import power as pw
from .schema import Synopsis

WORD_CAP = 1000
MAX_INCLUSION, MAX_EXCLUSION = 6, 5
WATCH_LIST = ["registration", "approval", "chronic use", "long-term", "well tolerated", "well-tolerated"]
BANNER = "DRAFT. Not reviewed by a statistician or physician."
TIER = {"primary": "Primary", "key_secondary": "Key secondary", "secondary": "Other secondary",
        "exploratory": "Exploratory", "safety": "Safety"}


def T(note: str) -> str:
    return "{{TBD:%s}}" % note


D = "{{D}}"


def _or(value, note: str) -> str:
    """The field's own words, or a [TBD] mark if it is empty."""
    if value is None or value == "" or value == []:
        return T(note)
    return str(value)


def _mark_raw_tbd(obj, where=""):
    """Turn any [TBD ...] the author typed in the study file into a tracked mark, so it reaches Open items."""
    if isinstance(obj, str):
        return re.sub(r"\[TBD[^\]]*\]", lambda m: T((m.group(0)[4:-1].strip(": ") or "detail missing") + f" ({where})"), obj)
    if isinstance(obj, list):
        return [_mark_raw_tbd(x, where) for x in obj]
    if isinstance(obj, dict):
        return {k: _mark_raw_tbd(v, obj.get("id") or (where if where else k) if not isinstance(v, (dict, list)) or where else k) for k, v in obj.items()}
    return obj


def _end(s: str) -> str:
    return s if s.rstrip().endswith((".", "}}")) else s.rstrip() + "."


@dataclass
class Row:
    number: int
    label: str
    blocks: list


@dataclass
class SynopsisDoc:
    syn: Synopsis
    findings: List[Tuple[str, str]] = field(default_factory=list)
    rows: List[Row] = field(default_factory=list)
    open_items: List[str] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)  # checks on the synopsis itself
    words: int = 0


# ---------- derived values ----------

def n_arms(syn: Synopsis) -> int:
    return len(syn.arms)


def per_arm(syn: Synopsis) -> Optional[int]:
    parts = re.findall(r"\d+", syn.randomization_ratio.split(",")[0])
    if len(parts) == n_arms(syn) and len(set(parts)) == 1 and syn.sample_size % n_arms(syn) == 0:
        return syn.sample_size // n_arms(syn)
    return None


def active_arms(syn: Synopsis) -> int:
    return sum(1 for a in syn.arms if "placebo" not in a.name.lower())


def _visit_has(v, word: str) -> bool:
    return any(word.lower() in p.lower() for p in v.procedures)


# ---------- design findings (deterministic) ----------

def design_findings(syn: Synopsis) -> List[Tuple[str, str]]:
    out = []
    primaries = [e for e in syn.endpoints if e.type == "primary"]
    act = active_arms(syn)
    if not syn.success_rule and (len(primaries) > 1 or act > 1) and not syn.decision_rule:
        out.append(("No success rule.", f"{len(primaries)} primary endpoint(s) and {act} active dose(s), but the file never says "
                    "what counts as a win: all endpoints or one, all doses or one."))
    n = per_arm(syn)
    if not syn.power_calcs:
        out.append(("Sample size cannot be checked.", "The file gives no assumptions in a form that can be recomputed (power_calcs)."))
    elif n:
        bits, needs = [], []
        completers = round(n * (1 - syn.dropout_rate)) if syn.dropout_rate else None
        for c in syn.power_calcs:
            p_now = pw.power(c, n)
            confirmatory = act > 1 and not syn.decision_rule
            alpha_adj = c.alpha / act if confirmatory else c.alpha
            need = pw.n_per_arm(c, 0.9, alpha_adj)
            needs.append(need)
            s = f"{c.endpoint}: {pw.pct(p_now)} power at {n} per arm"
            if c.stated_power and abs(p_now - c.stated_power) > 0.02 and p_now < c.stated_power:
                s += f", below the stated {100 * c.stated_power:.0f}%"
            if completers and completers != n:
                s += f"; {pw.pct(pw.power(c, completers))} at {completers} completers"
            s += f"; {need} per arm gives 90%" + (f" at alpha {alpha_adj:g}" if confirmatory else "")
            bits.append(s)
        text = ". ".join(bits) + f" {D}."
        if n > 1.25 * max(needs) and not syn.sample_size_driver:
            out.append(("Sample size is unexplained.", text + f" Nothing states what drives {syn.sample_size}."))
        elif n < max(needs):
            out.append(("Sample size may be too small.", text))
        elif completers and any(c.stated_power and pw.power(c, completers) < c.stated_power - 0.005 for c in syn.power_calcs):
            out.append(("Power claim ignores dropout.", text))
        nosrc = [c.endpoint for c in syn.power_calcs if not c.source]
        if nosrc:
            out.append(("Assumptions have no source.", f"The assumed effect for {', '.join(nosrc)} has no reference."))
        for c in syn.power_calcs:
            if c.kind == "mean" and syn.go_threshold is not None:
                ssd = pw.smallest_significant_difference(c.sd, completers or n, c.alpha)
                if ssd >= 0.9 * syn.go_threshold:
                    out.append(("The go threshold sits on the significance line.",
                                f"With {completers or n} per arm, the smallest difference reaching p<{c.alpha:g} is {ssd:.1f} {c.unit} {D}; "
                                f"the Go threshold is {syn.go_threshold:g} {c.unit}. A true effect at the threshold gives a Go about half the time."))
    # schedule against the text
    sched = []
    text_all = " ".join([syn.safety_monitoring, " ".join(syn.discontinuation_criteria)]).lower()
    if "ecg" in text_all and not any(_visit_has(v, "ecg") for v in syn.visits):
        sched.append("ECG is named but appears in no visit")
    preg = [v for v in syn.visits if _visit_has(v, "pregnancy")]
    if len(preg) == 1 and len(syn.visits) > 2:
        sched.append(f"pregnancy test at {preg[0].name.lower()} only")
    labs = sorted(v.week for v in syn.visits if _visit_has(v, "lab") and 0 <= v.week <= syn.treatment_duration_weeks)
    gaps = [(a, b) for a, b in zip(labs, labs[1:]) if b - a > 6]
    if gaps and re.search(r"\balt\b|\bast\b|liver|potassium|egfr", text_all):
        a, b = max(gaps, key=lambda g: g[1] - g[0])
        sched.append(f"safety labs have a gap of {b - a:g} weeks (Week {a:g} to Week {b:g}) despite a laboratory stopping rule")
    from .checks import endpoint_visit_alignment
    sched += [f.issue.rstrip(".") for f in endpoint_visit_alignment(syn)]
    if sched:
        out.append(("Schedule does not match the text.", (lambda t: t[0].upper() + t[1:])("; ".join(sched)) + "."))
    missing = [e.id for e in primaries if not e.intercurrent_events or "[TBD" in e.intercurrent_events]
    if missing or not syn.summary_measure:
        what = []
        if missing:
            what.append("intercurrent-event handling for " + ", ".join(missing))
        if not syn.summary_measure:
            what.append("the summary measure")
        out.append(("Estimand is incomplete.", "Missing: " + " and ".join(what) + "."))
    just = [w for w, v in (("dose rationale", syn.dose_rationale), ("placebo justification", syn.placebo_justification)) if not v]
    if just:
        out.append((f"No {' or '.join(just)}.", "The file gives none."))
    out.append(("Not compared with precedent trials.", "This kit does not yet check the design against trials of approved products."))
    return out


# ---------- rows ----------

def build(syn: Synopsis) -> SynopsisDoc:
    doc = SynopsisDoc(syn=syn, findings=design_findings(syn))
    original, syn = syn, Synopsis.model_validate(_mark_raw_tbd(syn.model_dump()))
    R = lambda n, label, *blocks: doc.rows.append(Row(n, label, list(blocks)))
    n = per_arm(syn)
    weeks = [v.week for v in syn.visits]
    total_weeks = (max(weeks) - min(weeks)) if weeks else None
    age = f"aged {syn.age_min} years and older" if syn.age_max is None else f"aged {syn.age_min} to {syn.age_max} years"

    R(1, "Protocol", ("p", f"**{syn.protocol_id}** · Version {_or(syn.protocol_version, 'protocol version')}, date "
                      f"{_or(syn.protocol_date, 'protocol date')} · {syn.phase} · {syn.sponsor} · {syn.investigational_product}"))
    R(2, "Indication and population", ("p", f"{_end(syn.indication)} {_end(syn.population)} {age[0].upper() + age[1:]}."))
    b3 = [("p", f"**Hypothesis.** {_or(syn.hypothesis, 'hypothesis in one sentence')}")]
    if syn.decision_rule:
        b3.append(("rule", f"**Decision rule.** {syn.decision_rule}"))
    else:
        b3.append(("p", f"**Success.** {_or(syn.success_rule, 'success rule: which endpoints and doses must win')}"))
    b3.append(("p", f"**Decision supported.** {_or(syn.decision_supported, 'decision the trial supports')}"))
    R(3, "What the trial must show", *b3)
    R(4, "Design in one line", ("p", f"{syn.phase}. {_end(syn.design)} {n_arms(syn)} arms, {syn.randomization_ratio.split(',')[0]}. "
                               f"{syn.sample_size} participants. {syn.treatment_duration_weeks} weeks of treatment."))
    trows = []
    for e in syn.endpoints:
        ctrl = e.alpha_controlled if e.alpha_controlled is not None else e.type in ("primary", "key_secondary")
        ice = e.intercurrent_events
        if not ice:
            ice = T(f"intercurrent events for {e.id}") if e.type in ("primary", "key_secondary") else (
                "Not applicable" if e.type == "safety" else "Not stated")
        trows.append([TIER[e.type], e.objective or "", f"{e.name}, {e.timepoint}", _or(ice, f"intercurrent events for {e.id}"),
                      "Yes" if ctrl else "No"])
    R(5, "Objectives, endpoints, estimands",
      ("table", ["Tier", "Objective", "Endpoint", "Intercurrent events", "Type I error control"], trows),
      ("p", f"**Primary estimand, other attributes.** Population: {syn.analysis_population}. Treatment: each active arm versus "
            f"control. Summary measure: {_or(syn.summary_measure, 'estimand summary measure')}"))
    left = [f"**{syn.sample_size} randomized" + (f", {n} per arm" if n else "") + ".** Screened: "
            f"{_or(syn.number_screened, 'number screened')}. Dropout: "
            f"{_or(f'{100 * syn.dropout_rate:g}%' if syn.dropout_rate is not None else '', 'expected dropout')}",
            f"**Stated basis.** {syn.power_assumptions}"]
    right = []
    if syn.power_calcs and n:
        chk = "; ".join(f"{c.endpoint} {pw.pct(pw.power(c, n))} at {n} per arm, {pw.n_per_arm(c)} per arm for 90%" for c in syn.power_calcs)
        right.append(("check", f"**Check** {D} {chk}."))
    else:
        right.append(("p", T("assumptions in a form that can be recomputed")))
    srcless = [c.endpoint for c in syn.power_calcs if not c.source]
    if srcless:
        right.append(("p", "**Source of assumptions.** " + T("source of the assumed effect for " + ", ".join(srcless))))
    if doc.findings and any(f[0].startswith("Sample size is unexplained") for f in doc.findings):
        right.append(("p", "**Driver of sample size.** " + T(f"what drives a sample size of {syn.sample_size}")))
    elif syn.sample_size_driver:
        right.append(("p", f"**Driver.** {syn.sample_size_driver}"))
    R(6, "Number of participants and why", ("two", [("p", x) for x in left], right))
    arms = " ".join(f"Arm {a.id}: {a.name}, {a.dose}, {a.regimen}." for a in syn.arms)
    R(7, "Interventions", ("p", f"{arms} {syn.treatment_duration_weeks} weeks."),
      ("p", f"**Background.** {_or(syn.background_therapy, 'background therapy permitted')} **Rescue.** {_end(syn.rescue_therapy)}"),
      ("p", f"**Dose rationale.** {_or(syn.dose_rationale, 'dose rationale')}"))
    inc, exc = syn.key_inclusion[:MAX_INCLUSION], syn.key_exclusion[:MAX_EXCLUSION]
    R(8, "Key eligibility", ("two",
                             [("ul", f"**Inclusion ({len(inc)} of {T('total number of inclusion criteria')})**", inc)],
                             [("ul", f"**Exclusion ({len(exc)} of {T('total number of exclusion criteria')})**", exc)]))
    R(9, "Design details", ("p", f"Randomized {_end(syn.randomization_ratio)} {_end(syn.blinding)} Who is blinded: "
                           f"{_or(syn.who_is_blinded, 'who is blinded')}. "
                           f"{total_weeks:g} weeks from first to last visit {D}, {len(syn.visits)} visits {D}. Sites and countries: "
                           f"{_or(syn.sites, 'sites and countries')}."))
    R(10, "Analysis", ("p", f"{_end(syn.primary_analysis)} {_end(syn.multiplicity)} Interim analysis: "
                      f"{_or(syn.interim_analysis, 'interim analysis: none, or planned')}."))
    stop = " Stop study drug for: " + "; ".join(syn.discontinuation_criteria) + "." if syn.discontinuation_criteria else ""
    R(11, "Safety monitoring and oversight", ("p", f"{_end(_or(syn.safety_monitoring, 'safety monitoring'))}{stop} Trial-level stopping rule: "
                                            f"{_or(syn.trial_stopping_rule, 'trial-level stopping rule')}."))
    R(12, "Benefit, risk and burden", ("p", f"{_end(syn.rationale)} Main risks: {_or(syn.main_risks, 'main risks')}. Placebo justification: "
                                      f"{_or(syn.placebo_justification, 'justification for placebo')}. Burden: "
                                      f"{_or(syn.burden, 'participant burden')}."))
    # open items: one per [TBD] mark, in order
    text = to_markdown(doc, _with_open=False)
    doc.open_items = re.findall(r"\[TBD: ([^\]]*)\]", _marks(text, full=True))
    final = to_markdown(doc)
    doc.words = len(re.sub(r"[|*#>-]", " ", final).split())
    doc.syn = original
    doc.problems = check(doc, final)
    return doc


# ---------- checks on the synopsis itself ----------

def check(doc: SynopsisDoc, md: str) -> List[str]:
    syn, out = doc.syn, []
    body = md.split("## Open items")[0]
    marks = len(re.findall(r"\[TBD", body.split("## Protocol synopsis")[-1])) if "## Protocol synopsis" in body else len(re.findall(r"\[TBD", body))
    if marks != len(doc.open_items):
        out.append(f"[TBD] marks ({marks}) do not equal open items ({len(doc.open_items)}).")
    if doc.words > WORD_CAP:
        out.append(f"Synopsis is {doc.words} words; the cap is {WORD_CAP}.")
    prim = [e for e in syn.endpoints if e.type == "primary"]
    ksec = [e for e in syn.endpoints if e.type == "key_secondary"]
    if len(prim) > 2:
        out.append(f"{len(prim)} primary endpoints; the synopsis format allows at most 2.")
    if len(ksec) > 5:
        out.append(f"{len(ksec)} key secondary endpoints; the synopsis format allows at most 5.")
    for e in syn.endpoints:
        if e.name not in md:
            out.append(f"Endpoint {e.id} is not printed verbatim.")
    for c in syn.key_inclusion[:MAX_INCLUSION] + syn.key_exclusion[:MAX_EXCLUSION]:
        if c not in md:
            out.append(f"Eligibility criterion not printed verbatim: {c[:50]}")
    for a in syn.arms:
        if a.dose not in md:
            out.append(f"Dose for arm {a.id} is not printed verbatim.")
    for w in WATCH_LIST:
        if re.search(r"\b" + re.escape(w), md, re.I):
            out.append(f"Claim word '{w}' appears; confirm the study file supports it with a source.")
    if "phase 2" in syn.phase.lower() and not syn.decision_rule:
        out.append("Phase 2 trial with no numeric go/no-go decision rule.")
    if "phase 3" in syn.phase.lower() and active_arms(syn) > 1 and not re.search(r"graphical|hierarch|bonferroni|hochberg|holm|gatekeep", syn.multiplicity, re.I):
        out.append("Phase 3 with more than one dose and no named multiplicity method.")
    return out


# ---------- renderers ----------

def _marks(s: str, full: bool = False) -> str:
    s = re.sub(r"\{\{TBD:([^}]*)\}\}", (lambda m: f"[TBD: {m.group(1)}]") if full else "[TBD]", s)
    return s.replace("{{D}}", "(derived)")


def _md_blocks(blocks, full) -> List[str]:
    L = []
    for b in blocks:
        k = b[0]
        if k in ("p", "rule", "check"):
            L.append(_marks(b[1], full))
        elif k == "ul":
            L.append(_marks(b[1], full))
            L += [f"- {x}" for x in b[2]]
        elif k == "table":
            L.append("| " + " | ".join(b[1]) + " |")
            L.append("|" + "---|" * len(b[1]))
            L += ["| " + " | ".join(_marks(c, full).replace("|", "/") for c in r) + " |" for r in b[2]]
        elif k == "two":
            L += _md_blocks(b[1], full) + _md_blocks(b[2], full)
        L.append("")
    return L


def to_markdown(doc: SynopsisDoc, _with_open: bool = True) -> str:
    syn = doc.syn
    full = not _with_open
    L = [f"# {syn.title}", "", f"> {BANNER}", "", "## Design findings", ""]
    L += [f"{i}. **{t}** {_marks(x)}" for i, (t, x) in enumerate(doc.findings, 1)]
    L += ["", "## Protocol synopsis", ""]
    for r in doc.rows:
        L += [f"### {r.number}. {r.label}", ""] + _md_blocks(r.blocks, full)
    if _with_open:
        L += [f"## Open items ({len(doc.open_items)})", ""] + [f"{i}. {x[0].upper() + x[1:]}" for i, x in enumerate(doc.open_items, 1)]
    return "\n".join(L) + "\n"


def _h(s: str) -> str:
    s = html.escape(s, quote=False)
    s = re.sub(r"\*\*(.+?)\*\*", r'<span class="lab">\1</span>', s)
    s = re.sub(r"\{\{TBD:[^}]*\}\}", '<span class="tbd">[TBD]</span>', s)
    return s.replace("{{D}}", '<span class="der">derived</span>')


def _html_blocks(blocks) -> str:
    o = []
    for b in blocks:
        k = b[0]
        if k == "p":
            o.append(f"<p>{_h(b[1])}</p>")
        elif k in ("rule", "check"):
            o.append(f'<div class="{k}">{_h(b[1])}</div>')
        elif k == "ul":
            o.append(_h(b[1]) + "<ul>" + "".join(f"<li>{_h(x)}</li>" for x in b[2]) + "</ul>")
        elif k == "table":
            o.append('<table class="in"><tr>' + "".join(f"<th>{_h(c)}</th>" for c in b[1]) + "</tr>" + "".join(
                '<tr class="%s">' % ("t1" if r[0] == "Primary" else "") + f'<td class="tier">{_h(r[0])}</td>' + "".join(
                    f"<td>{_h(c)}</td>" for c in r[1:-1]) + f'<td class="{"yes" if r[-1] == "Yes" else "no"}">{r[-1]}</td></tr>'
                for r in b[2]) + "</table>")
        elif k == "two":
            o.append(f'<div class="two"><div>{_html_blocks(b[1])}</div><div>{_html_blocks(b[2])}</div></div>')
    return "".join(o)


def to_html(doc: SynopsisDoc) -> str:
    """Print-ready page (US Letter). Open in a browser and print to PDF."""
    syn = doc.syn
    css = resources.files("fcd").joinpath("assets/synopsis.css").read_text()
    today = dt.date.today().isoformat()
    head = (f'<div class="top"><div><div class="kicker">Protocol synopsis</div><h1>{_h(syn.title)}</h1></div>'
            f'<div class="meta"><b>{_h(syn.protocol_id)}</b><br>{_h(syn.phase)} · Synopsis<br>Drafted {today} from study file</div></div>'
            f'<div class="banner">{BANNER}</div>')
    finds = ('<div class="find"><h2>Design findings <span>what a reviewer would raise first</span></h2><ol>'
             + "".join(f"<li><b>{_h(t)}</b> {_h(x)}</li>" for t, x in doc.findings) + "</ol></div>")
    blocks = [("A · What the trial is and what it must show", doc.rows[:6]), ("B · Who, what and how", doc.rows[6:9]),
              ("C · Analysis, safety and justification", doc.rows[9:])]
    body = ""
    for title, rows in blocks:
        body += f'<div class="block{" pb" if title.startswith("B") else ""}">{title}</div><table class="syn"><tbody>' + "".join(
            f'<tr><th><span class="n">{r.number}</span>{_h(r.label)}</th><td>{_html_blocks(r.blocks)}</td></tr>' for r in rows) + "</tbody></table>"
    opens = (f'<div class="open"><h2>Open items ({len(doc.open_items)})</h2><ol>'
             + "".join(f"<li>{_h(x[0].upper() + x[1:])}</li>" for x in doc.open_items) + "</ol></div>")
    foot = (f'<div class="foot"><span>{_h(syn.protocol_id)} · <span class="tbd">[TBD]</span> = not in the study file · '
            f'<span class="der">derived</span> = computed by code</span><span>Fabricanda Clinical Drafting Kit</span></div>')
    return (f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>{_h(syn.protocol_id)} synopsis</title><style>{css}</style></head>'
            f"<body>{head}{finds}{body}{opens}{foot}</body></html>")
