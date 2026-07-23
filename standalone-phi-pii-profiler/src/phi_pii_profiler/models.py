"""Shared data models and enums. These are the contract every module depends on."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class Classification(str, Enum):
    DIRECT_PII = "DIRECT_PII"
    INDIRECT_PII = "INDIRECT_PII"
    SENSITIVE_PII = "SENSITIVE_PII"
    PHI = "PHI"
    HEALTH_INFORMATION = "HEALTH_INFORMATION"
    FINANCIAL_INFORMATION = "FINANCIAL_INFORMATION"
    ONLINE_IDENTIFIER = "ONLINE_IDENTIFIER"
    DEVICE_IDENTIFIER = "DEVICE_IDENTIFIER"
    LOCATION_INFORMATION = "LOCATION_INFORMATION"
    QUASI_IDENTIFIER = "QUASI_IDENTIFIER"
    BUSINESS_IDENTIFIER = "BUSINESS_IDENTIFIER"
    NON_SENSITIVE = "NON_SENSITIVE"
    UNKNOWN = "UNKNOWN"
    REQUIRES_REVIEW = "REQUIRES_REVIEW"


class SensitiveType(str, Enum):
    PERSON_NAME = "PERSON_NAME"
    EMAIL_ADDRESS = "EMAIL_ADDRESS"
    PHONE_NUMBER = "PHONE_NUMBER"
    POSTAL_ADDRESS = "POSTAL_ADDRESS"
    ZIP_CODE = "ZIP_CODE"
    DATE_OF_BIRTH = "DATE_OF_BIRTH"
    AGE = "AGE"
    SSN = "SSN"
    PASSPORT_NUMBER = "PASSPORT_NUMBER"
    DRIVERS_LICENSE = "DRIVERS_LICENSE"
    EMPLOYEE_ID = "EMPLOYEE_ID"
    CUSTOMER_ID = "CUSTOMER_ID"
    PATIENT_ID = "PATIENT_ID"
    MEDICAL_RECORD_NUMBER = "MEDICAL_RECORD_NUMBER"
    MEMBER_ID = "MEMBER_ID"
    SUBSCRIBER_ID = "SUBSCRIBER_ID"
    CLAIM_ID = "CLAIM_ID"
    ENCOUNTER_ID = "ENCOUNTER_ID"
    NPI = "NPI"
    DIAGNOSIS = "DIAGNOSIS"
    PROCEDURE = "PROCEDURE"
    MEDICATION = "MEDICATION"
    LAB_RESULT = "LAB_RESULT"
    CLINICAL_NOTES = "CLINICAL_NOTES"
    CREDIT_CARD_NUMBER = "CREDIT_CARD_NUMBER"
    BANK_ACCOUNT_NUMBER = "BANK_ACCOUNT_NUMBER"
    ROUTING_NUMBER = "ROUTING_NUMBER"
    TAX_ID = "TAX_ID"
    IP_ADDRESS = "IP_ADDRESS"
    DEVICE_ID = "DEVICE_ID"
    USERNAME = "USERNAME"
    GEOLOCATION = "GEOLOCATION"
    URL = "URL"
    NONE = "NONE"


class PrivacyRisk(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    INFORMATIONAL = "INFORMATIONAL"


class ConfidenceBand(str, Enum):
    EXTREMELY_LIKELY = "EXTREMELY_LIKELY"
    HIGH = "HIGH"
    PROBABLE = "PROBABLE"
    POSSIBLE = "POSSIBLE"
    UNLIKELY = "UNLIKELY"


class RecommendedAction(str, Enum):
    RESTRICT_ACCESS = "RESTRICT_ACCESS"
    APPLY_SENSITIVITY_LABEL = "APPLY_SENSITIVITY_LABEL"
    MASK_IN_NON_PRODUCTION = "MASK_IN_NON_PRODUCTION"
    TOKENIZE = "TOKENIZE"
    HASH_FOR_ANALYTICS = "HASH_FOR_ANALYTICS"
    ENCRYPT = "ENCRYPT"
    REDACT = "REDACT"
    REMOVE_FROM_EXPORTS = "REMOVE_FROM_EXPORTS"
    REVIEW_RETENTION = "REVIEW_RETENTION"
    REVIEW_WITH_DATA_STEWARD = "REVIEW_WITH_DATA_STEWARD"
    VALIDATE_CLASSIFICATION = "VALIDATE_CLASSIFICATION"
    NO_ACTION = "NO_ACTION"


class DetectionMethod(str, Enum):
    COLUMN_NAME = "COLUMN_NAME"
    REGEX = "REGEX"
    VALIDATOR = "VALIDATOR"
    STATISTICS = "STATISTICS"
    CROSS_COLUMN = "CROSS_COLUMN"


class ColumnMetadata(BaseModel):
    schema_name: str
    table_name: str
    object_type: str  # BASE TABLE | VIEW
    column_name: str
    ordinal_position: int
    data_type: str
    max_length: int | None = None
    precision: int | None = None
    scale: int | None = None
    nullable: bool = True
    estimated_table_rows: int | None = None


class Signal(BaseModel):
    """One explainable piece of evidence contributing to a column's score."""

    method: DetectionMethod
    rule_id: str
    classification: Classification
    sensitive_type: SensitiveType
    score_delta: int
    detail: str


class ColumnStatistics(BaseModel):
    sample_count: int = 0
    non_null_count: int = 0
    null_percentage: float = 0.0
    distinct_count: int = 0
    uniqueness_ratio: float = 0.0
    min_length: int = 0
    max_length: int = 0
    avg_length: float = 0.0
    numeric_percentage: float = 0.0
    alpha_percentage: float = 0.0
    alphanumeric_percentage: float = 0.0
    special_percentage: float = 0.0
    date_parse_percentage: float = 0.0
    regex_match_percentage: float = 0.0
    validator_pass_percentage: float = 0.0
    pattern_summary: dict[str, float] = Field(default_factory=dict)


class ColumnResult(BaseModel):
    run_id: str
    scan_started_at: str
    scan_completed_at: str
    server: str
    database: str
    schema_name: str
    table_name: str
    object_type: str
    column_name: str
    ordinal_position: int
    source_data_type: str
    max_length: int | None
    nullable: bool
    estimated_table_rows: int | None
    sample_count: int
    classification: Classification
    sensitive_type: SensitiveType
    confidence_score: int
    confidence_band: ConfidenceBand
    privacy_risk_level: PrivacyRisk
    name_match_score: float
    regex_match_percentage: float
    validator_pass_percentage: float
    uniqueness_ratio: float
    matched_rule_ids: list[str]
    detection_methods: list[DetectionMethod]
    evidence_summary: str
    recommended_action: RecommendedAction
    review_status: str = "PENDING"
    rule_version: str = ""
    application_version: str = ""
    error_status: str = "OK"
    error_message_safe: str = ""


class TableFinding(BaseModel):
    schema_name: str
    table_name: str
    combined_risk: PrivacyRisk
    contributing_columns: list[str]
    quasi_identifier_groups: list[str]
    narrative: str
