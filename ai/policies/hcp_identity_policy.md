# HCP Identity and Licence Policy

Owner: Master Data Stewardship team. Version 1.2. Applies to every healthcare professional (HCP) record in the customer master.

## 1. Purpose

Commercial teams may only interact with healthcare professionals whose identity is verified. This policy defines when an HCP record is usable, when it is blocked, and how stewards resolve problems.

## 2. Licence number rules

Every HCP record must carry a professional licence number issued by the national licensing authority.

A record with no licence number has data quality status BLOCKED. A blocked record must not be used for promotional calls, samples, events, speaker contracts or any transfer of value. It may still be shown in reports, clearly marked as blocked.

Placeholder values such as TBD, N/A, 0000 or UNKNOWN are not valid licence numbers. Treat them exactly like a missing licence: the record is BLOCKED.

A steward must resolve a blocked record within 5 business days. Resolution means one of: the licence is found and entered, the record is merged into a verified duplicate, or the record is set to INACTIVE with a reason.

## 3. Duplicate records

Two records that share the same licence number and have a name similarity of 85 or higher are duplicate candidates. Candidates are never merged automatically. A steward reviews each pair and confirms or rejects the match.

When a merge is confirmed, the surviving record is the one with the most recent update date. Contact fields (email, phone) are taken from the record that came from the CRM, because the CRM is the system of record for contact data. The licence number and specialty are taken from the record that has them; if both have them and they differ, the steward escalates to the licensing data provider.

## 4. Specialty

The primary specialty must use a code from the approved specialty list (for example CARD for Cardiology). Free-text specialty descriptions are kept for reference only and are never used for targeting. A missing specialty code gives the record status WARNING: it may be used, but it is excluded from specialty-based campaigns until fixed.

## 5. Status of the record

ACTIVE records may be used. INACTIVE records must not be contacted. PENDING records are new and waiting for verification; they may receive service communication but no promotional activity.

## 6. Escalation

If a steward cannot resolve a blocked record within 5 business days, the case is escalated to the Data Governance lead, who decides within a further 5 business days.