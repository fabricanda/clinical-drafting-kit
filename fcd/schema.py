"""Data models: the study synopsis (input) and the drafted section (Claude's structured output)."""
from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


# ---------- Input: the study synopsis a clinical team fills in ----------

class Endpoint(BaseModel):
    id: str = Field(description="Stable ID, e.g. P1, S1")
    name: str
    timepoint: str
    type: Literal["primary", "key_secondary", "secondary", "exploratory", "safety"]
    objective: str = Field("", description="Short objective this endpoint serves, e.g. 'Itch'")
    intercurrent_events: str = Field("", description="How events such as rescue therapy or stopping drug are handled (ICH E9(R1))")
    alpha_controlled: Optional[bool] = Field(None, description="Is type I error controlled for this endpoint? Default: yes for primary and key secondary")


class PowerCalc(BaseModel):
    """One sample-size assumption in a form the kit can recompute. Arithmetic is done by code, never by a model."""
    endpoint: str = Field(description="Endpoint ID this assumption is for, e.g. P1")
    kind: Literal["proportion", "mean"]
    treatment: Optional[float] = Field(None, description="proportion: assumed response rate on treatment (0-1)")
    control: Optional[float] = Field(None, description="proportion: assumed response rate on control (0-1)")
    difference: Optional[float] = Field(None, description="mean: assumed difference versus control")
    sd: Optional[float] = Field(None, description="mean: assumed standard deviation")
    unit: str = ""
    alpha: float = Field(0.05, description="Two-sided alpha")
    stated_power: Optional[float] = Field(None, description="Power the sponsor states (0-1)")
    source: str = Field("", description="Where the assumed effect comes from")


class Arm(BaseModel):
    id: str
    name: str
    dose: str
    regimen: str


class Visit(BaseModel):
    name: str
    week: float
    window_days: int = 0
    procedures: List[str]


class Synopsis(BaseModel):
    protocol_id: str
    title: str
    sponsor: str
    phase: str
    indication: str
    investigational_product: str
    mechanism: str
    rationale: str
    population: str
    age_min: int
    age_max: Optional[int] = None
    key_inclusion: List[str]
    key_exclusion: List[str]
    design: str
    arms: List[Arm]
    randomization_ratio: str
    blinding: str
    sample_size: int
    power_assumptions: str
    treatment_duration_weeks: int
    follow_up_weeks: int
    endpoints: List[Endpoint]
    visits: List[Visit]
    rescue_therapy: str
    safety_monitoring: str
    analysis_population: str
    primary_analysis: str
    multiplicity: str
    references: List[str] = []
    discontinuation_criteria: List[str] = Field(default_factory=list, description="Reasons a participant stops trial intervention or is withdrawn (M11 Section 7)")
    trial_oversight: str = Field("", description="Committees (e.g. DMC, steering), monitoring approach, data handling (M11 Section 11)")
    # ---- Optional fields used by the tabular synopsis (fcd synopsis). Anything left empty prints as [TBD]. ----
    protocol_version: str = ""
    protocol_date: str = ""
    hypothesis: str = Field("", description="What the trial must show, in one sentence")
    success_rule: str = Field("", description="What counts as a win: which endpoints and which doses must succeed")
    decision_rule: str = Field("", description="Phase 2: numeric go / consider / no-go rule")
    go_threshold: Optional[float] = Field(None, description="Phase 2: the Go threshold as a number, in the primary endpoint's units")
    decision_supported: str = Field("", description="The decision this trial supports, and its place in the program")
    summary_measure: str = Field("", description="Primary estimand summary measure, e.g. difference in response proportions")
    power_calcs: List[PowerCalc] = Field(default_factory=list)
    sample_size_driver: str = Field("", description="What drives the sample size if it exceeds what the primary endpoint needs (e.g. safety database)")
    dropout_rate: Optional[float] = Field(None, description="Expected dropout (0-1)")
    number_screened: Optional[int] = None
    background_therapy: str = ""
    dose_rationale: str = ""
    who_is_blinded: str = ""
    sites: str = Field("", description="Sites and countries")
    interim_analysis: str = ""
    trial_stopping_rule: str = ""
    main_risks: str = ""
    placebo_justification: str = ""
    burden: str = ""


# ---------- Output: one drafted protocol section ----------

class SourceLink(BaseModel):
    statement: str = Field(description="A short quote or paraphrase of one factual statement in the section text")
    source: str = Field(description="Synopsis field path it comes from (e.g. 'sample_size', 'endpoints[P1]', 'visits[Week 16]') or 'ASSUMPTION' if not in the synopsis")


class SectionDraft(BaseModel):
    section_number: str
    heading: str
    text: str = Field(description="Protocol text for this section, in Markdown. Use only facts in the synopsis; mark anything else [TBD].")
    sources: List[SourceLink] = Field(description="One entry per factual statement (numbers, doses, timepoints, criteria).")
    assumptions: List[str] = Field(description="Anything written that is not directly in the synopsis.")
    open_questions: List[str] = Field(description="Questions the clinical team must answer before this section can be final.")


# ---------- Review findings ----------

class Finding(BaseModel):
    severity: Literal["critical", "major", "minor"]
    sections: List[str]
    issue: str
    suggestion: str


class ReviewReport(BaseModel):
    findings: List[Finding]
