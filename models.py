from dataclasses import dataclass, asdict
@dataclass
class Block: kind:str; text:str
@dataclass
class Document: blocks:list; format:str; raw_characters:int
@dataclass
class Detection:
 status:str="NO_STATEMENT_FOUND"; found:bool=False; heading:str=""; text:str=""; method:str="none"; candidate_count:int=0; heading_candidates:str=""; fallback_candidates:str=""; rejected_candidates:str=""; rejection_reason:str=""; contains_data_availability_phrase:bool=False
@dataclass
class Result:
 doi:str; title:str=""; publication_year:object=None; source_title:str=""; publisher:str=""; is_oa:object=None; oa_status:str=""; oa_url:str=""; preregistration_detected:object=None; preregistration_text:str=""; preregistration_links:str=""; preregistration_platform:str=""; preregistration_method:str=""; openalex_id:str=""; openalex_url:str=""; processing_status:str="NOT_STARTED"; fulltext_available:bool=False; fulltext_source:str=""; fulltext_format:str=""; retrieval_url:str=""; text_characters:int=0; retrieval_failure_class:str=""; retrieval_attempt_count:int=0; retrieval_attempts_json:str=""; statement_status:str="NOT_ASSESSED"; statement_found:bool=False; statement_heading:str=""; statement_text:str=""; detection_method:str=""; candidate_count:int=0; heading_candidates:str=""; fallback_candidates:str=""; rejected_candidates:str=""; rejection_reason:str=""; contains_data_availability_phrase:bool=False; openly_available:bool=False; code_available:bool=False; controlled_access:bool=False; available_on_request:bool=False; contained_in_article:bool=False; contained_in_supplement:bool=False; no_new_data:bool=False; not_publicly_available:bool=False; other_access:bool=False; classification_evidence:str=""; supplementary_material_available:bool=False; supplementary_material_links:str=""; supplementary_material_labels:str=""; extracted_text_preview:str=""; notes:str=""
 def row(self):return asdict(self)
