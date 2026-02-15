# Reflection & Governance

## Project Context
In this project, I built a data quality and privacy pipeline for customer records with the stages: profile, detect PII, validate, clean, revalidate, and mask. My goal was to make it reliable, auditable, and practical for a fintech-style environment where data quality and privacy failures have real consequences.

## Biggest Data Quality Issues
The top five issues I found were:

1. Missing values in required fields (`first_name`, `last_name`, `address`, `income`, `account_status`).
2. Inconsistent date formats and invalid date literals (`1975/05/10`, `01/15/2024`, `invalid_date`).
3. Inconsistent phone formats (`555.987.6543`, `(555) 234-5678`, `5553456789`).
4. Row-shift style corruption where values appeared in the wrong columns (for example, address/income/status/date misaligned).
5. Categorical and type violations (for example invalid `account_status`, non-numeric income text).

### How I fixed each and impact
1. Missing values: I used config-driven imputation for selected fields (`[UNKNOWN]`, `0`, `unknown`) and logged each action. Impact: improved completeness and pipeline continuity, with explicit audit trail.

2. Date issues: I normalized supported input formats to `YYYY-MM-DD`, and dropped rows with unrepairable required date values. Impact: date consistency for validation and downstream analytics, with deterministic behavior.

3. Phone format issues: I stripped non-digits and standardized to `XXX-XXX-XXXX` when 10 digits were available. Impact: consistent format for validation, masking, and reporting.

4. Shifted rows: I added deterministic repair logic for known misalignment patterns before other transformations. Impact: recovered data that would otherwise fail validation or be dropped.

5. Categorical/type violations: I enforced schema-based checks and performed cleaning conversions where appropriate. Impact: higher data trustworthiness and fewer silent data errors.

## PII Risk Assessment
### What PII I detected
I detected direct and sensitive PII in this dataset:
- Names (`first_name`, `last_name`)
- Contact information (`email`, `phone`)
- Personal attributes (`date_of_birth`, `address`)
- Financially sensitive field (`income`)

### Why it is sensitive
- Names + DOB + address can enable identity theft.
- Email and phone enable targeted phishing and social engineering.
- Income increases targeting risk (high-value victim selection).

### Potential damage if leaked
- Credential theft and account takeover through spear-phishing.
- Fraud using identity attributes.
- Reputational damage, legal/regulatory exposure, and customer trust loss.
- Internal misuse (insider threat) if controls are weak.

## Masking Trade-offs
Masking improved privacy posture but reduced some operational utility.

Example trade-off:
- Masked emails/phones prevent direct customer outreach from shared datasets.

When masking is worth it:
- Analytics/reporting use cases where identity is not required.
- Data sharing across teams/vendors with least-privilege principles.
- Environments focused on compliance and breach impact reduction.

When I would not fully mask:
- Operational workflows that require contact actions (support, collections, fraud response).
- In those cases, I would use role-based access, tokenization, secure enclaves, and just-in-time decryption instead of broad unmasking.

## Validation Strategy
I used Pandera because it fits pandas-native workflows and supports declarative, schema-driven checks with lazy error collection.

### What validators caught well
- Nullability and required fields
- Type/range issues (for example numeric income constraints)
- Pattern and format violations (email, date)
- Allowed values (`account_status`)
- Uniqueness (`customer_id`)

### What they missed or are still limited on
- Some semantic/business-context errors need custom logic (for example subtle address realism).
- Cross-record anomaly detection (outliers, suspicious combinations) is not fully covered by strict schema rules.
- Repair quality evaluation is rule-based, not confidence-scored.

### Improvements I would make
- Add stronger domain checks (address quality, temporal consistency).
- Add expectation-style trend checks (failure-rate drift over time).
- Add contract tests for each cleaning rule and edge-case fuzz tests.
- Persist row-level error codes for easier triage and SLA reporting.

## Production Operations
In real life, I would run this pipeline on a schedule based on data arrival:
- Daily batch for standard reporting.
- Hourly for near-real-time operational feeds if business requires it.
- On-demand backfills for replay/reprocessing.

If validation fails:
- Hard-fail for critical schema breaches (non-zero exit code).
- Continue with controlled behavior only when policy allows and with explicit flags.
- Generate failure reports automatically and stop downstream publication for failed datasets.

Notification and handling:
- Notify data engineering + data quality owners through alerting (Slack/email/PagerDuty).
- Attach report artifacts and top failing rules.
- Track incidents with severity levels and remediation ownership.

Operational controls I would add:
- Data quality SLAs and thresholds.
- Artifact versioning for reports and outputs.
- Idempotent reruns and replay capability.
- Access/audit logs for sensitive data handling.

## Lessons Learned
What surprised me:
- Small formatting inconsistencies caused large downstream validation failures.
- Row-shift corruption is subtle and can look like multiple unrelated errors.

What was harder than expected:
- Designing cleaning logic that is deterministic, explainable, and not “magic.”
- Balancing strict validation with practical remediation.

What I would do differently next time:
- Define test fixtures and data contracts earlier.
- Add production-like failure-routing and alerting from day one.
- Add more synthetic edge-case tests before integrating end-to-end stages.

Overall, this project reinforced that strong data engineering is not just transformation logic; it is governance, observability, and defensible decisions on quality and privacy.
