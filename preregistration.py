"""Protocol and registration evidence detection for DAS Finder experiments."""
from __future__ import annotations

import re
from typing import Iterable

from datetime import datetime
from enum import Enum
from pydantic import BaseModel, ConfigDict, model_validator

class RegistrationStatus(str, Enum):
 REGISTERED="REGISTERED"; PROTOCOL_FOUND="PROTOCOL_FOUND"; REGISTERED_AND_PROTOCOL_FOUND="REGISTERED_AND_PROTOCOL_FOUND"; POSSIBLE_REGISTRATION="POSSIBLE_REGISTRATION"; NO_REGISTRATION_EVIDENCE="NO_REGISTRATION_EVIDENCE"; UNDETERMINED="UNDETERMINED"
class RegistrationType(str, Enum):
 SYSTEMATIC_REVIEW="SYSTEMATIC_REVIEW"; CLINICAL_TRIAL="CLINICAL_TRIAL"; STUDY="STUDY"; ANALYSIS_PLAN="ANALYSIS_PLAN"; PROTOCOL="PROTOCOL"; OTHER="OTHER"; UNKNOWN="UNKNOWN"
class RegistrationTiming(str, Enum):
 PROSPECTIVE="PROSPECTIVE"; RETROSPECTIVE="RETROSPECTIVE"; UNCLEAR="UNCLEAR"; NOT_APPLICABLE="NOT_APPLICABLE"
class ProtocolStatus(str, Enum):
 AVAILABLE="AVAILABLE"; PUBLISHED="PUBLISHED"; MENTIONED_ONLY="MENTIONED_ONLY"; NOT_FOUND="NOT_FOUND"; UNCLEAR="UNCLEAR"
class RegistrationDetectionMethod(str, Enum):
 DETERMINISTIC="DETERMINISTIC"; DETERMINISTIC_WITH_LLM_REVIEW="DETERMINISTIC_WITH_LLM_REVIEW"; NOT_ASSESSED="NOT_ASSESSED"
class RegistrationReasonCode(str, Enum):
 EXPLICIT_PREREGISTRATION_PROPOSITION="EXPLICIT_PREREGISTRATION_PROPOSITION"; PROSPECTIVE_REGISTRATION_PROPOSITION="PROSPECTIVE_REGISTRATION_PROPOSITION"; RETROSPECTIVE_REGISTRATION_PROPOSITION="RETROSPECTIVE_REGISTRATION_PROPOSITION"; REGISTRATION_PROPOSITION="REGISTRATION_PROPOSITION"; REGISTRY_AND_IDENTIFIER="REGISTRY_AND_IDENTIFIER"; REGISTRATION_HEADING_AND_PROPOSITION="REGISTRATION_HEADING_AND_PROPOSITION"; PROTOCOL_PUBLICATION_PROPOSITION="PROTOCOL_PUBLICATION_PROPOSITION"; PROTOCOL_AVAILABILITY_PROPOSITION="PROTOCOL_AVAILABILITY_PROPOSITION"; REGISTRY_MENTION_ONLY="REGISTRY_MENTION_ONLY"; IDENTIFIER_WITHOUT_CONTEXT="IDENTIFIER_WITHOUT_CONTEXT"; PROTOCOL_MENTION_ONLY="PROTOCOL_MENTION_ONLY"; AMBIGUOUS_REGISTRATION_LANGUAGE="AMBIGUOUS_REGISTRATION_LANGUAGE"; NO_EVIDENCE_FOUND="NO_EVIDENCE_FOUND"; NO_USABLE_FULL_TEXT="NO_USABLE_FULL_TEXT"
class LLMRegistrationAssessment(str, Enum):
 REGISTRATION_CONFIRMED="REGISTRATION_CONFIRMED"; PROTOCOL_CONFIRMED="PROTOCOL_CONFIRMED"; REGISTRATION_AND_PROTOCOL_CONFIRMED="REGISTRATION_AND_PROTOCOL_CONFIRMED"; NOT_REGISTRATION_EVIDENCE="NOT_REGISTRATION_EVIDENCE"; AMBIGUOUS="AMBIGUOUS"
class LLMReviewConfidence(str, Enum): HIGH="HIGH"; MEDIUM="MEDIUM"; LOW="LOW"
class RegistrationReviewAgreement(str, Enum):
 AGREES="AGREES"; LLM_SUGGESTS_POSITIVE="LLM_SUGGESTS_POSITIVE"; LLM_SUGGESTS_NEGATIVE="LLM_SUGGESTS_NEGATIVE"; TIMING_DISAGREEMENT="TIMING_DISAGREEMENT"; EVIDENCE_DISAGREEMENT="EVIDENCE_DISAGREEMENT"; NOT_REVIEWED="NOT_REVIEWED"

class RegistrationEvidence(BaseModel):
 model_config=ConfigDict(extra="forbid",validate_assignment=True,str_strip_whitespace=True)
 status: RegistrationStatus
 registration_found: bool|None=None; registration_type: RegistrationType|None=None; registration_timing: RegistrationTiming|None=None; preregistration_explicit: bool|None=None
 registry: str|None=None; registration_identifier: str|None=None; registration_url: str|None=None
 protocol_found: bool|None=None; protocol_status: ProtocolStatus|None=None; protocol_doi: str|None=None; protocol_url: str|None=None
 heading: str|None=None; evidence_text: str|None=None; reason_code: RegistrationReasonCode|None=None
 detection_method: RegistrationDetectionMethod=RegistrationDetectionMethod.DETERMINISTIC
 @model_validator(mode="after")
 def check(self):
  if self.status==RegistrationStatus.REGISTERED and self.registration_found is not True: raise ValueError("REGISTERED requires registration_found=True")
  if self.status==RegistrationStatus.PROTOCOL_FOUND and self.protocol_found is not True: raise ValueError("PROTOCOL_FOUND requires protocol_found=True")
  if self.status==RegistrationStatus.REGISTERED_AND_PROTOCOL_FOUND and (self.registration_found is not True or self.protocol_found is not True): raise ValueError("combined status requires both findings")
  if self.registration_timing in {RegistrationTiming.PROSPECTIVE,RegistrationTiming.RETROSPECTIVE} and self.registration_found is not True: raise ValueError("timing requires registration_found=True")
  if self.preregistration_explicit is True and self.registration_found is not True: raise ValueError("explicit preregistration requires registration_found=True")
  if self.status in {RegistrationStatus.NO_REGISTRATION_EVIDENCE,RegistrationStatus.UNDETERMINED} and self.registration_found is True: raise ValueError("negative/undetermined status cannot be positive")
  return self
class RegistrationLLMReview(BaseModel):
 model_config=ConfigDict(extra="forbid",validate_assignment=True)
 reviewed: bool=False; assessment: LLMRegistrationAssessment|None=None; registration_claim: bool|None=None; registration_timing: RegistrationTiming|None=None; preregistration_explicit: bool|None=None; protocol_claim: bool|None=None; protocol_status: ProtocolStatus|None=None; registry: str|None=None; registration_identifier: str|None=None; evidence_text: str|None=None; reason: str|None=None; confidence: LLMReviewConfidence|None=None; model: str|None=None; schema_version: str="1.0"; reviewed_at: datetime|None=None; error: str|None=None
class ProtocolRegistrationAssessment(BaseModel):
 model_config=ConfigDict(extra="forbid",validate_assignment=True)
 deterministic: RegistrationEvidence; llm_eligible: bool=False; llm_review: RegistrationLLMReview|None=None; review_agreement: RegistrationReviewAgreement=RegistrationReviewAgreement.NOT_REVIEWED
class PreregistrationEvidence(BaseModel):
 model_config=ConfigDict(extra="forbid",frozen=True)
 detected: bool; text: str|None=None; links: tuple[str,...]=(); platform: str|None=None; method: str|None=None
def derive_legacy_preregistered(e):
 if e.preregistration_explicit is True or e.registration_timing==RegistrationTiming.PROSPECTIVE: return True
 if e.status==RegistrationStatus.NO_REGISTRATION_EVIDENCE: return False
 return None

URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9])")

# High-precision language: require an explicit registration claim, not merely
# a repository URL or discussion of preregistration in general.
EXPLICIT_PATTERNS = (
    re.compile(r"\b(?:was|were|is|are|has been|have been)\s+pre[- ]?registered\b", re.I),
    re.compile(r"\bwe\s+pre[- ]?registered\b", re.I),
    re.compile(r"\bpre[- ]?registration\s+(?:is|was|can be|may be)\s+(?:available|found|accessed)\b", re.I),
    re.compile(r"\bpre[- ]?registration\s+(?:details?|protocol|record)\b", re.I),
    re.compile(
        r"\bregistered\s+(?:prospectively\s+)?(?:at|on|with)\s+"
        r"(?:AsPredicted|OSF|Open Science Framework|ClinicalTrials\.gov|ISRCTN)\b",
        re.I,
    ),
)

PLATFORM_PATTERNS = (
    ("ASPREDICTED", re.compile(r"(?:aspredicted\.org|\bAsPredicted\b)", re.I)),
    ("OSF", re.compile(r"(?:osf\.io|Open Science Framework)", re.I)),
    ("CLINICALTRIALS_GOV", re.compile(r"(?:clinicaltrials\.gov|\bNCT\d{8}\b)", re.I)),
    ("ISRCTN", re.compile(r"(?:isrctn\.com|\bISRCTN\d+\b)", re.I)),
)

TRIM_CHARS = ".,;:)]}"


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _sentences(text: str) -> list[str]:
    """Lightweight sentence splitting suited to extracted scholarly text."""
    cleaned = _clean(text)
    if not cleaned:
        return []
    return [x.strip() for x in SENTENCE_RE.split(cleaned) if x.strip()]


def _links(text: str) -> tuple[str, ...]:
    values: list[str] = []
    for match in URL_RE.finditer(text or ""):
        value = match.group(0).rstrip(TRIM_CHARS)
        if value and value not in values:
            values.append(value)
    return tuple(values)


def _platform(text: str, links: Iterable[str]) -> str | None:
    search = " ".join([text or "", *links])
    for name, pattern in PLATFORM_PATTERNS:
        if pattern.search(search):
            return name
    return None


def detect_preregistration(text: str, *, context_sentences: int = 1) -> PreregistrationEvidence:
    """Return the first explicit article-level preregistration claim.

    Platform URLs alone are deliberately insufficient. When an explicit claim
    is found, neighbouring sentences can be included so a following registration
    URL is retained without returning a whole article or PDF page.
    """
    sentences = _sentences(text)
    if not sentences:
        return PreregistrationEvidence(detected=False)

    for index, sentence in enumerate(sentences):
        pattern_index = next(
            (i for i, pattern in enumerate(EXPLICIT_PATTERNS) if pattern.search(sentence)),
            None,
        )
        if pattern_index is None:
            continue

        start = max(0, index - context_sentences)
        end = min(len(sentences), index + context_sentences + 1)
        evidence = _clean(" ".join(sentences[start:end]))
        links = _links(evidence)
        platform = _platform(evidence, links)
        return PreregistrationEvidence(
            detected=True,
            text=evidence,
            links=links,
            platform=platform,
            method=f"explicit_preregistration_proposition_{pattern_index + 1}",
        )

    return PreregistrationEvidence(detected=False)


REGISTRATION_HEADING_RE=re.compile(r"\b(?:protocol\s+(?:and|&)\s+registration|registration\s+(?:and|&)\s+protocol|trial registration|study registration|review registration|protocol registration|pre[- ]?registration|registration)\b",re.I)
PROSPECTIVE_REGISTRATION_RE=re.compile(r"\b(?:was|were|is|are|has been|have been)?\s*prospectively\s+registered\b|\bregistered\s+prospectively\b",re.I)
RETROSPECTIVE_REGISTRATION_RE=re.compile(r"\b(?:was|were|is|are|has been|have been)?\s*retrospectively\s+registered\b|\bregistered\s+retrospectively\b",re.I)
REGISTERED_REGISTRY_RE=re.compile(
    r"\bregistered\s+(?:at|with|on|in)\s+(?:ClinicalTrials\.gov|PROSPERO|ISRCTN|OSF Registr(?:y|ies)|ANZCTR|UMIN(?:-CTR)?|DRKS|ChiCTR)\b",
    re.I,
)
PRE_RECRUITMENT_TIMING_RE=re.compile(
    r"\b(?:before|prior to)\s+(?:initiating\s+|starting\s+|commencing\s+)?(?:the\s+)?(?:participant\s+)?(?:recruitment|enrolment|enrollment)\b",
    re.I,
)
GENERIC_REGISTRATION_RE=re.compile(r"\b(?:study|trial|review|protocol|analysis plan|research)?\s*(?:was|were|is|are|has been|have been)\s+registered\b|\bregistration\s+(?:number|no\.?|identifier|id)\b",re.I)
PROTOCOL_PUBLISHED_RE=re.compile(r"\b(?:study|review|trial)?\s*protocol\s+(?:was|is|has been|had been)\s+(?:previously\s+)?published\b|\bpublished\s+protocol\b",re.I)
PROTOCOL_AVAILABLE_RE=re.compile(r"\b(?:study|review|trial)?\s*protocol\s+(?:is|was|can be|may be)\s+(?:publicly\s+)?(?:available|accessible|found|accessed)\b",re.I)
REGISTRY_PATTERNS=(("PROSPERO",re.compile(r"\bPROSPERO\b|International Prospective Register of Systematic Reviews",re.I)),("ClinicalTrials.gov",re.compile(r"\bClinicalTrials\.gov\b|\bNCT\d{8}\b",re.I)),("ISRCTN",re.compile(r"\bISRCTN(?:\d+)?\b|isrctn\.com",re.I)),("OSF Registries",re.compile(r"\bOSF Registr(?:y|ies)\b",re.I)),("ANZCTR",re.compile(r"\bANZCTR\b|\bACTRN\d+\b",re.I)),("UMIN",re.compile(r"\bUMIN(?:-CTR)?\b|\bUMIN\d+\b",re.I)),("DRKS",re.compile(r"\bDRKS\d+\b|German Clinical Trials Register",re.I)),("ChiCTR",re.compile(r"\bChiCTR\w+\b|Chinese Clinical Trial Registry",re.I)))
IDENTIFIER_PATTERNS=(re.compile(r"\bCRD\d{6,}\b",re.I),re.compile(r"\bNCT\d{8}\b",re.I),re.compile(r"\bISRCTN\d+\b",re.I),re.compile(r"\bACTRN\d+\b",re.I),re.compile(r"\bUMIN[-A-Za-z0-9]+\b",re.I),re.compile(r"\bDRKS\d+\b",re.I),re.compile(r"\bChiCTR[A-Za-z0-9-]+\b",re.I))
def _registry(text):
 for name,pat in REGISTRY_PATTERNS:
  if pat.search(text or ""): return name
 return None
def _reg_id(text):
 for pat in IDENTIFIER_PATTERNS:
  m=pat.search(text or "")
  if m:return m.group(0)
 return None
def _reg_type(text):
 if re.search(r"\bsystematic review\b|\bmeta-analysis\b",text,re.I): return RegistrationType.SYSTEMATIC_REVIEW
 if re.search(r"\bclinical trial\b|\brandomi[sz]ed (?:controlled )?trial\b|\btrial\b",text,re.I): return RegistrationType.CLINICAL_TRIAL
 if re.search(r"\banalysis plan\b",text,re.I): return RegistrationType.ANALYSIS_PLAN
 if re.search(r"\bstudy\b",text,re.I): return RegistrationType.STUDY
 return RegistrationType.UNKNOWN


def _registration_match_text(text):
    """Repair narrowly demonstrated PDF fragmentation for matching only."""
    value = _clean(text)
    # Wiley/PDF extraction observed for ClinicalTrials.gov.
    value = re.sub(
        r"(?i)Clini\s+calTr\s+ials\.\s+gov",
        "ClinicalTrials.gov",
        value,
    )
    # Repair spaced hyphenation inside a word, e.g. 're - cruitment'.
    value = re.sub(
        r"(?<=[A-Za-z])\s+-\s+(?=[A-Za-z])",
        "",
        value,
    )
    return value

def detect_protocol_registration(text,*,heading=None,context_sentences=1):
 cleaned=_clean(text); hv=_clean(heading or "") or None
 if not cleaned:return RegistrationEvidence(status=RegistrationStatus.UNDETERMINED,reason_code=RegistrationReasonCode.NO_USABLE_FULL_TEXT)
 # Keep original sentences for evidence; use repaired counterparts only for matching.
 ss=_sentences(cleaned)
 match_ss=[_registration_match_text(s) for s in ss]
 for i,s in enumerate(ss):
  ms=match_ss[i]
  registry_reg=bool(REGISTERED_REGISTRY_RE.search(ms)); pro=bool(PROSPECTIVE_REGISTRATION_RE.search(ms) or (registry_reg and PRE_RECRUITMENT_TIMING_RE.search(ms))); retro=bool(RETROSPECTIVE_REGISTRATION_RE.search(ms)); pre=any(p.search(ms) for p in EXPLICIT_PATTERNS[:4]); gen=bool(GENERIC_REGISTRATION_RE.search(ms) or registry_reg); pp=bool(PROTOCOL_PUBLISHED_RE.search(ms)); pa=bool(PROTOCOL_AVAILABLE_RE.search(ms))
  if not any((pro,retro,pre,gen,pp,pa)): continue
  ev=_clean(" ".join(ss[max(0,i-context_sentences):min(len(ss),i+context_sentences+1)])); match_ev=_registration_match_text(ev); reg=bool(pro or retro or pre or gen); pf=True if pp or pa else None
  status=RegistrationStatus.REGISTERED_AND_PROTOCOL_FOUND if reg and pf else RegistrationStatus.REGISTERED if reg else RegistrationStatus.PROTOCOL_FOUND
  timing=RegistrationTiming.PROSPECTIVE if pro else RegistrationTiming.RETROSPECTIVE if retro else RegistrationTiming.UNCLEAR if reg else None
  reason=RegistrationReasonCode.PROSPECTIVE_REGISTRATION_PROPOSITION if pro else RegistrationReasonCode.RETROSPECTIVE_REGISTRATION_PROPOSITION if retro else RegistrationReasonCode.EXPLICIT_PREREGISTRATION_PROPOSITION if pre else RegistrationReasonCode.REGISTRATION_HEADING_AND_PROPOSITION if gen and hv and REGISTRATION_HEADING_RE.search(hv) else RegistrationReasonCode.REGISTRATION_PROPOSITION if gen else RegistrationReasonCode.PROTOCOL_PUBLICATION_PROPOSITION if pp else RegistrationReasonCode.PROTOCOL_AVAILABILITY_PROPOSITION
  links=_links(ev)
  return RegistrationEvidence(status=status,registration_found=True if reg else None,registration_type=_reg_type(match_ev) if reg else None,registration_timing=timing,preregistration_explicit=True if pre else False if reg else None,registry=_registry(match_ev),registration_identifier=_reg_id(match_ev),registration_url=links[0] if links else None,protocol_found=pf,protocol_status=ProtocolStatus.PUBLISHED if pp else ProtocolStatus.AVAILABLE if pa else None,heading=hv,evidence_text=ev,reason_code=reason)
 registry=_registry(cleaned); ident=_reg_id(cleaned); protocol=bool(re.search(r"\bprotocol\b",cleaned,re.I))
 if registry or ident or protocol or (hv and REGISTRATION_HEADING_RE.search(hv)):
  reason=RegistrationReasonCode.REGISTRY_MENTION_ONLY if registry else RegistrationReasonCode.IDENTIFIER_WITHOUT_CONTEXT if ident else RegistrationReasonCode.PROTOCOL_MENTION_ONLY if protocol else RegistrationReasonCode.AMBIGUOUS_REGISTRATION_LANGUAGE
  return RegistrationEvidence(status=RegistrationStatus.POSSIBLE_REGISTRATION,registration_timing=RegistrationTiming.UNCLEAR,registry=registry,registration_identifier=ident,heading=hv,reason_code=reason)
 return RegistrationEvidence(status=RegistrationStatus.NO_REGISTRATION_EVIDENCE,registration_found=False,preregistration_explicit=False,protocol_found=False,protocol_status=ProtocolStatus.NOT_FOUND,heading=hv,reason_code=RegistrationReasonCode.NO_EVIDENCE_FOUND)
