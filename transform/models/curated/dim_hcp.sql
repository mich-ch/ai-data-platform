-- dim_hcp.sql, final version: one row per doctor, with DQ flags, DQ status,
-- primary organisation and possible duplicate.

-- 1) Start from the clean STAGING view
with hcp as (
    select * from {{ ref('stg_hcp') }}
),

-- 2) One TRUE/FALSE flag per known problem
flags as (
    select
        hcp.*,
        license_number is null                          as dq_missing_license,
        email is null                                   as dq_missing_email,
        coalesce(email_is_valid = false, false)         as dq_invalid_email,   -- NULL email is not "invalid"
        primary_specialty_code is null                  as dq_missing_specialty,
        city is null                                    as dq_missing_city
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

-- 5) Put it together: count the problems and turn them into one status
select
    f.*,
    p.primary_hco_id,
    p.primary_hco_name,
    d.possible_duplicate_of,
    (dq_missing_license::int + dq_missing_email::int + dq_invalid_email::int
     + dq_missing_specialty::int + dq_missing_city::int)        as dq_issue_count,
    case
        when dq_missing_license then 'BLOCKED'      -- can't prove who the doctor is: don't use
        when dq_missing_email or dq_invalid_email
          or dq_missing_specialty or dq_missing_city
                                then 'WARNING'      -- usable, but fix it
        else 'OK'
    end                                                          as dq_status,
    current_timestamp()                                          as built_at
from flags f
left join primary_org p on f.hcp_id = p.hcp_id     -- LEFT: keep doctors with no known organisation
left join dups        d on f.hcp_id = d.hcp_id     -- LEFT: most doctors have no duplicate