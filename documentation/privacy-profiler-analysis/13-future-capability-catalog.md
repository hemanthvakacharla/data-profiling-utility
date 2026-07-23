# 13 — Future Capability Catalog

> Capabilities buildable **after** the MVP classifier. Each: business value · complexity (S/M/L/XL) · dependencies · security concerns · recommended phase · **can the existing codebase support it?** (Y = reusable seed exists / P = partial / N = net-new).

## Data Discovery
| Capability | Value | Cx | Deps | Security | Phase | Existing support |
|---|---|---|---|---|---|---|
| Automated workspace scanning | Find all sensitive data | M | connectors | scan scope creep | 3 | P — `discovery/` extends readers |
| Lakehouse/warehouse discovery | Coverage | M | Fabric APIs | least-priv | 3 | N |
| File-system scanning | Coverage | M | connectors | path safety | 3 | P — file/S3 readers exist |
| Dataset inventory | Governance base | S | persistence | RLS | 3 | Y — `profile_schema` |
| Schema-drift detection | Catch new PHI | M | incremental | — | 4 | P — profiler diff exists |
| New-column / new-sensitive-field alerts | Proactive | M | scheduling | alert routing | 4 | N |
| Nested JSON classification | Deeper coverage | M | JSON flatten | — | 5 | Y — `JSONData` dotted keys |
| Free-text classification | Clinical notes | L | NER | ext-AI gate | 5 | P — unstructured labeler |
| Image metadata inspection | Coverage | L | new libs | — | 5+ | N |
| OCR document classification (separately governed) | Docs | XL | OCR | ext-service | 5+ | N |

## Privacy Classification
| Capability | Value | Cx | Deps | Security | Phase | Existing |
|---|---|---|---|---|---|---|
| PII classification | Core | — | — | — | 1 | Y — reuse labelers |
| PHI classification | Core (healthcare) | M | rules | — | 1–2 | P — VQ8 regex + new |
| PCI classification | Financial | M | rules | — | 2 | Y — BAN/CREDIT_CARD |
| Credential/secret detection | Leaked keys | M | rules | — | 2 | P — HASH_OR_KEY + detect-secrets |
| IP/export-control classification | Enterprise | L | custom rules | — | 4 | N |
| Multi-language detection | Global data | L | NER | ext-AI | 5 | N |
| Country-specific identifier rules | Global | M | rules | — | 4 | P — YAML rules |

## Risk Analytics
| Capability | Value | Cx | Deps | Security | Phase | Existing |
|---|---|---|---|---|---|---|
| Dataset/table/workspace risk score | Prioritize | M | scoring | — | 3 | P — extend scoring |
| Re-identification risk | Privacy depth | L | cross-column | — | 5 | P — Layer-6 seed |
| Quasi-identifier combinations | Real risk | M | Layer-6 | — | 3 | P |
| k-anonymity / l-diversity / t-closeness | Formal privacy | L | stats | — | 5 | P — stats exist |
| Data-exposure / excessive-access analysis | Reduce blast radius | L | access logs | — | 4 | N |
| Sensitive-data proliferation | Sprawl control | M | lineage | — | 4 | N |

## Data Protection
| Capability | Value | Cx | Deps | Security | Phase | Existing |
|---|---|---|---|---|---|---|
| Masking/tokenization/encryption recommendations | Actionable | M | classification | — | 3 | P — recommendation field |
| Hashing/redaction/pseudonymization | Remediation | M | security | salt mgmt | 3 | P — masking utils |
| De-identification / generalization / suppression | HIPAA Safe-Harbor | L | rules | — | 5 | N |
| Synthetic-data generation | Safe dev data | XL | ML | — | 5+ | N |
| Column-removal recommendations | Minimization | S | classification | — | 3 | Y |

## Governance
| Capability | Value | Cx | Deps | Security | Phase | Existing |
|---|---|---|---|---|---|---|
| Data-owner/steward assignment + workflow | Accountability | M | governance | — | 2–4 | P — gov tables |
| Classification approval / exception mgmt | Control | M | governance | — | 2 | P |
| Policy mapping / regulatory reports | Compliance evidence | M | regulations.yaml | — | 4 | P |
| Retention-policy recommendations | Lifecycle | M | classification | — | 4 | N |
| Consent tracking / RtA / RtD / residency / cross-border | DSAR support | XL | external systems | — | 4–5 | N |

## Monitoring
| Capability | Value | Cx | Deps | Security | Phase | Existing |
|---|---|---|---|---|---|---|
| Continuous / incremental rescanning | Freshness | M | scheduling | — | 3 | N |
| Schema-drift / classification-change / policy-violation alerts | Proactive | M | alerts | routing | 4 | N |
| Unexpected PHI-appearance alerts | Leak detection | M | monitoring | — | 4 | N |
| Risk-trend + rule-effectiveness + FP/FN metrics | Tune program | M | history | — | 4 | P — history tables |

## Reporting
| Capability | Value | Cx | Deps | Phase | Existing |
|---|---|---|---|---|---|
| Privacy inventory dashboard / PHI-PII heatmap | Visibility | M | Power BI | 3 | P — result tables |
| Workspace risk dashboard / classification report | Exec view | M | BI | 3 | P |
| Regulatory coverage / remediation / rule-perf dashboards | Program mgmt | M | BI | 4 | P |
| Historical comparison / exec risk summary | Trends | M | history | 4 | P |

## AI-Assisted (approved models + privacy-safe prompts only)
| Capability | Value | Cx | Deps | Security | Phase | Existing |
|---|---|---|---|---|---|---|
| Semantic column classification | Fewer FN | L | approved model | ext-AI gate, injection | 5 | P — pluggable classifier |
| Free-text NER | Clinical notes | L | NER | ext-AI | 5 | P — unstructured labeler |
| Glossary / rule-generation / classification-explanation assist | Productivity | L | LLM | injection | 5 | N |
| Remediation / policy-mapping / data-contract recommendations | Guidance | L | LLM | injection | 5 | N |
| Natural-language privacy queries | Self-serve | L | LLM | authz | 5 | N |

## Data-Quality Integration
| Capability | Value | Cx | Deps | Phase | Existing |
|---|---|---|---|---|---|
| Sensitive-field completeness/validity | Quality+privacy | M | DQ | 4 | P — profiler stats + Great Expectations example |
| Duplicate patient/customer detection | MDM | M | keys | 4 | P — VQ8 dup detection |
| Identifier consistency / referential integrity | Trust | M | DQ | 4 | P |
| Privacy-aware quarantine / quality gates by sensitivity | Enforcement | M | DQ | 4 | N |

## DevSecOps & CI/CD
| Capability | Value | Cx | Deps | Phase | Existing |
|---|---|---|---|---|---|
| Privacy scans in PRs / rule tests in builds | Shift-left | M | CI | 3 | Y — both projects' CI |
| Sensitive-schema checks pre-deploy / policy-as-code / security gates | Guardrails | M | CI | 4 | P |
| Artifact versioning / release evidence / promotion / rollback | Release mgmt | M | CI | 3 | Y — versioneer, ghcr |
| Dependency + secret scanning | Supply chain | S | CI | 3 | Y — pip-audit/Trivy/detect-secrets |

## APIs & Productization
| Capability | Value | Cx | Deps | Security | Phase | Existing |
|---|---|---|---|---|---|---|
| REST API / Python SDK / Spark library / CLI | Integration | L | packaging | authz | 4–5 | P — VQ8 FastAPI, lib packaging |
| Fabric notebook package | Distribution | M | packaging | — | 1 | Y |
| Web review portal / rule-authoring UI | UX | L | frontend | authz | 4 | P — VQ8 React app |
| Multi-tenant / SaaS control plane / metering / RBAC admin / plugin arch | Scale-out | XL | platform | strong authz | 5+ | P — `plugins/` seed |

**Reading:** most **discovery, classification, protection, and DevSecOps** capabilities have a **partial reusable seed** in the existing code (labelers, profiler stats, readers, VQ8 CI/UI/security). **Governance, monitoring, AI-assist, and productization** are largely net-new. Nothing here changes the [11] phase ordering; this catalog is the menu Phases 3–5 draw from.
