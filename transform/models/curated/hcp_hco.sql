-- hcp_hco.sql: one row per doctor-organisation link, ONLY where the organisation really exists.
-- Links to unknown organisations are left out here (Day 7 reports them as a DQ issue).

select
    a.hcp_id,
    a.hco_id,
    o.hco_name,                                   -- 1) bring in the organisation's name and type
    o.hco_type,
    a.role,
    a.is_primary,
    a.start_date,
    a.end_date,
    -- 2) still working there? (no end date, or an end date in the future)
    (a.end_date is null or a.end_date > current_date()) as is_current
from {{ ref('stg_hcp_affiliations') }} a
-- 3) INNER join = keep a link only if its hco_id is found in dim_hco
inner join {{ ref('dim_hco') }} o
    on a.hco_id = o.hco_id