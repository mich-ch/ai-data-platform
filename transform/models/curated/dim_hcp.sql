-- dim_hcp.sql, Day 7 version: the DQ checks now come from seeds\dq_rules.csv.
-- To add, change or switch off a check, edit the CSV. This file stays the same.
-- depends_on: {{ ref('dq_rules') }}

-- 1) Start from the clean STAGING view
with hcp as (
    select * from {{ ref('stg_hcp') }}
),

-- 2) One TRUE/FALSE flag per ACTIVE rule for dim_hcp (written by the macro)
flags as (
    select
        hcp.*
        {{ dq_flag_columns('dim_hcp') }}
    from hcp
),

-- 3) The doctor's main organisation (only links to organisations that exist, from hcp_hco)
primary_org as (
    select hcp_id, hco_id as primary_hco_id, hco_name as primary_hco_name
    from {{ ref('hcp_hco') }}
    where is_primary
    qualify row_number() over (partition by hcp_id order by start_date desc) = 1
),

-- 4) Is there another hcp_id that is probably the same person? (either side of the pair)
dups as (
    select hcp_id, min(other_id) as possible_duplicate_of
    from (
        select hcp_id, duplicate_hcp_id as other_id from {{ ref('hcp_duplicate_candidates') }}
        union all
        select duplicate_hcp_id, hcp_id           from {{ ref('hcp_duplicate_candidates') }}
    )
    group by hcp_id
)

-- 5) Put it together: problem count and status (written by the macro)
select
    f.*,
    p.primary_hco_id,
    p.primary_hco_name,
    d.possible_duplicate_of,
    {{ dq_summary_columns('dim_hcp') }},
    current_timestamp() as built_at
from flags f
left join primary_org p on f.hcp_id = p.hcp_id     -- LEFT: keep doctors with no known organisation
left join dups        d on f.hcp_id = d.hcp_id     -- LEFT: most doctors have no duplicate