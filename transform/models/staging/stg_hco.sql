-- stg_hco.sql: one clean row per organisation.
-- The HCO data came from a CSV, so every JSON field is text (even bed_count).

-- 1) Take the RAW rows
with source as (
    select payload as p, _batch_id, _loaded_at
    from {{ source('raw', 'HCO_PROFILES') }}
),

-- 2) JSON fields -> columns, cleaned
typed as (
    select
        p:hco_id::string                                  as hco_id,
        trim(p:name::string)                              as hco_name,
        p:hco_type::string                                as hco_type,
        nullif(p:parent_hco_id::string, '')               as parent_hco_id,  -- empty -> NULL
        p:address_line1::string                           as address_line1,
        nullif(trim(p:city::string), '')                  as city,
        p:postal_code::string                             as postal_code,
        upper(trim(p:country::string))                    as country_raw,
        p:phone::string                                   as phone,
        try_to_number(nullif(p:bed_count::string, ''))    as bed_count,      -- text -> number, bad -> NULL
        upper(p:status::string)                           as status,
        try_to_timestamp_tz(p:updated_at::string)         as updated_at,
        _batch_id,
        _loaded_at
    from source
),

-- 3) One row per organisation (protects us if the same file is loaded twice)
latest as (
    select *
    from typed
    qualify row_number() over (partition by hco_id order by _loaded_at desc) = 1
)

-- 4) Standard country code from the lookup list
select
    l.hco_id, l.hco_name, l.hco_type, l.parent_hco_id,
    l.address_line1, l.city, l.postal_code,
    coalesce(c.country_code, l.country_raw) as country_code,
    l.phone, l.bed_count, l.status, l.updated_at,
    l._batch_id, l._loaded_at
from latest l
left join {{ ref('country_codes') }} c on l.country_raw = c.raw_value