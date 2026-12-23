-- stg_hcp_affiliations.sql: one row per doctor-organisation link.
-- In stg_hcp each doctor has a LIST of organisations; here we split that list into rows.

select
    h.hcp_id,
    a.value:hco_id::string        as hco_id,        -- a.value = one item of the list
    a.value:role::string          as role,
    a.value:is_primary::boolean   as is_primary,
    a.value:start_date::date      as start_date,
    a.value:end_date::date        as end_date,
    a.index                       as affiliation_position   -- 0 = first item, 1 = second...

-- ref('stg_hcp') = "use my clean model". dbt also learns: build stg_hcp FIRST.
from {{ ref('stg_hcp') }} h,
     -- flatten = one output row per item in the list (Day 3 skill)
     lateral flatten(input => h.affiliations) a