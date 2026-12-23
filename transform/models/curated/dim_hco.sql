-- dim_hco.sql, final version: one row per organisation, with DQ flags and a DQ status.

-- 1) Start from the clean STAGING view
with hco as (
    select * from {{ ref('stg_hco') }}
),

-- 2) One TRUE/FALSE flag per known problem
flags as (
    select
        hco.*,
        hco.city is null                                   as dq_missing_city,
        coalesce(hco.bed_count < 0, false)                 as dq_negative_beds,      -- NULL beds is not "negative"
        -- a parent is named, but the left join below found no organisation with that id
        hco.parent_hco_id is not null and parent.hco_id is null as dq_parent_not_found
    from hco
    -- look up the parent in the same list (LEFT: organisations without a parent stay)
    left join hco as parent
        on hco.parent_hco_id = parent.hco_id
)

-- 3) One status the business understands
select
    hco_id,
    hco_name,
    hco_type,
    parent_hco_id,
    city,
    country_code,
    bed_count,
    status,
    status = 'ACTIVE'      as is_active,
    dq_missing_city,
    dq_negative_beds,
    dq_parent_not_found,
    case
        when dq_missing_city or dq_negative_beds or dq_parent_not_found then 'WARNING'
        else 'OK'
    end                    as dq_status,
    updated_at,
    current_timestamp()    as built_at
from flags