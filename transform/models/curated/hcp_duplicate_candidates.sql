-- hcp_duplicate_candidates.sql: pairs of DIFFERENT hcp_ids that are probably the same person.
-- These are only candidates: a data steward decides (human in the loop).

-- 1) The fields we compare. Name words sorted A-Z, so "Lucia Lopez" = "Lopez Lucia" (swapped names)
with people as (
    select
        hcp_id,
        license_number,
        iff(lower(first_name) <= lower(last_name),
            lower(first_name) || ' ' || lower(last_name),
            lower(last_name)  || ' ' || lower(first_name))   as name_key
    from {{ ref('stg_hcp') }}
    where license_number is not null
      and license_number <> 'TBD'                           -- placeholder, not a real licence
),

-- 2) BLOCKING: only compare people who share a licence number (not everyone with everyone)
pairs as (
    select
        a.hcp_id   as hcp_id,
        b.hcp_id   as duplicate_hcp_id,
        a.license_number,
        a.name_key as name_a,
        b.name_key as name_b,
        jarowinkler_similarity(a.name_key, b.name_key) as name_similarity   -- 0 to 100
    from people a
    join people b
      on a.license_number = b.license_number
     and a.hcp_id < b.hcp_id                                 -- each pair once, never with itself
)

-- 3) Same licence is NOT enough (licences get mistyped): the names must also be similar
select *
from pairs
where name_similarity >= 85