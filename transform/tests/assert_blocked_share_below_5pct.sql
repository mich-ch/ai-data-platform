-- assert_blocked_share_below_5pct.sql: a test YOU write (a "singular" test).
-- Like every dbt test, it PASSES when the query returns 0 rows.
-- Severity "warn": if it fails, dbt shows a warning but the build continues.
{{ config(severity = 'warn') }}

select
    count_if(dq_status = 'BLOCKED')                              as blocked_rows,
    count(*)                                                     as total_rows,
    round(100 * count_if(dq_status = 'BLOCKED') / count(*), 2)   as blocked_pct
from {{ ref('dim_hcp') }}
-- a row comes back (= the test fails) only if more than 5% of doctors are BLOCKED
having count_if(dq_status = 'BLOCKED') > 0.05 * count(*)