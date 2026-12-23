-- stg_hcp.sql, final version: one clean row per doctor, with standard codes from the lookup lists.

-- 1) Take the RAW rows. Call the JSON column "p" so the lines below stay short.
with source as (
    select payload as p, _batch_id, _loaded_at
    from {{ source('raw', 'HCP_PROFILES') }}
),

-- 2) Turn each JSON field into a real column, and clean it on the way
typed as (
    select
        -- who
        p:hcp_id::string                                  as hcp_id,
        p:source_record_id::string                        as source_record_id,
        initcap(trim(p:name.first::string))               as first_name,   -- "  ana " -> "Ana"
        initcap(trim(p:name.last::string))                as last_name,    -- "GARCIA" -> "Garcia"
        p:name.title::string                              as title,
        p:gender::string                                  as gender,

        -- specialty: keep the code (reliable), not the free text
        p:specialties[0].code::string                     as primary_specialty_code,

        -- licence: empty text becomes NULL, so "missing" always looks the same
        nullif(trim(p:license.number::string), '')        as license_number,
        p:license.country::string                         as license_country,

        -- contact
        lower(nullif(trim(p:contact.emails[0].value::string), '')) as email,
        p:contact.phones[0].value::string                 as phone,

        -- address
        p:address.line1::string                           as address_line1,
        nullif(trim(p:address.city::string), '')          as city,
        p:address.postal_code::string                     as postal_code,
        upper(trim(p:address.country::string))            as country_raw,  -- "Italy" -> "ITALY"

        -- status: the variants found on Day 3 ("A", "1", "active ") all mean ACTIVE
        case
            when upper(trim(p:status::string)) in ('ACTIVE', 'A', '1') then 'ACTIVE'
            else upper(trim(p:status::string))
        end                                               as status,

        -- consent
        p:consent.email_opt_in::boolean                   as email_opt_in,
        p:consent.consent_date::date                      as consent_date,

        -- the list of organisations, kept as is (stg_hcp_affiliations splits it)
        p:affiliations                                    as affiliations,

        -- when the record was created / last edited in the CRM
        p:created_at::timestamp_tz                        as created_at,
        p:updated_at::timestamp_tz                        as updated_at,

        -- lineage: which load brought this row
        _batch_id,
        _loaded_at
    from source
),

-- 3) Keep one row per doctor: the newest version
latest as (
    select *
    from typed
    where hcp_id is not null              -- rows with no ID can't be used (they stay in RAW)
    qualify row_number() over (
        partition by hcp_id               -- group the rows of each doctor
        order by updated_at desc,         -- newest edit first
                 _loaded_at desc          -- if two are equal, the one loaded last first
    ) = 1                                 -- keep only number 1
)

-- 4) Add the standard names/codes from the two lookup lists (seeds)
select
    l.hcp_id,
    l.source_record_id,
    l.first_name,
    l.last_name,
    l.title,
    l.gender,
    l.primary_specialty_code,
    s.specialty_name                                   as primary_specialty,  -- "CARD" -> "Cardiology"
    l.license_number,
    l.license_country,
    l.email,
    -- flag (don't delete) emails that don't look like name@domain.xx
    regexp_like(l.email, '^[^@\\s]+@[^@\\s]+\\.[a-z.]+$', 'i') as email_is_valid,
    l.phone,
    l.address_line1,
    l.city,
    l.postal_code,
    coalesce(c.country_code, l.country_raw)            as country_code,       -- "ITALY" -> "IT"
    l.status,
    l.email_opt_in,
    l.consent_date,
    l.affiliations,
    l.created_at,
    l.updated_at,
    l._batch_id,
    l._loaded_at
from latest l
-- LEFT join: a doctor is never dropped just because a lookup value is missing
left join {{ ref('specialties') }}   s on l.primary_specialty_code = s.specialty_code
left join {{ ref('country_codes') }} c on l.country_raw = c.raw_value