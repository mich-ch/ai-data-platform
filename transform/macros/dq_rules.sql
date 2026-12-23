{#
  dq_rules.sql - 3 macros that turn the rows of seeds\dq_rules.csv into SQL.
  Models call them; you never run them yourself.
#}


{# 1) Read the active rules for one model from the dq_rules seed table.
      Returns a list of rows: [rule_id, column_name, check_type, param, severity] #}
{% macro get_dq_rules(model_name) %}
    {% set query %}
        select rule_id, column_name, check_type, param, severity
        from {{ ref('dq_rules') }}
        where model_name = '{{ model_name }}' and is_active
        order by rule_id
    {% endset %}
    {% if execute %}                              {# only when dbt really runs, not while it scans files #}
        {% set rows = run_query(query).rows %}
    {% else %}
        {% set rows = [] %}
    {% endif %}
    {{ return(rows) }}
{% endmacro %}


{# 2) Turn ONE rule into a TRUE/FALSE expression: TRUE = the row has this problem #}
{% macro dq_problem(check_type, column_name, param) %}
    {%- if check_type == 'not_null' -%}
        ({{ column_name }} is null)
    {%- elif check_type == 'regex' -%}
        ({{ column_name }} is not null and not regexp_like({{ column_name }}, '{{ param }}', 'i'))
    {%- elif check_type == 'min_value' -%}
        coalesce({{ column_name }} < {{ param }}, false)
    {%- else -%}
        {{ exceptions.raise_compiler_error("dq_rules: unknown check_type '" ~ check_type ~ "'") }}
    {%- endif -%}
{% endmacro %}


{# 3a) One flag column per rule:   , <expression> as dq_<rule_id> #}
{% macro dq_flag_columns(model_name) %}
    {%- for r in get_dq_rules(model_name) %}
        , {{ dq_problem(r[2], r[1], r[3]) }} as dq_{{ r[0] }}
    {%- endfor %}
{% endmacro %}


{# 3b) The summary columns: how many problems, and one status (BLOCKED beats WARNING beats OK) #}
{% macro dq_summary_columns(model_name) %}
    {%- set counts = [] -%}     {# e.g. dq_missing_email::int  (TRUE -> 1, FALSE -> 0) #}
    {%- set blocked = [] -%}    {# flags of BLOCKED rules #}
    {%- set warning = [] -%}    {# flags of WARNING rules #}
    {%- for r in get_dq_rules(model_name) -%}
        {%- do counts.append('dq_' ~ r[0] ~ '::int') -%}
        {%- if r[4] == 'BLOCKED' -%}{%- do blocked.append('dq_' ~ r[0]) -%}{%- endif -%}
        {%- if r[4] == 'WARNING' -%}{%- do warning.append('dq_' ~ r[0]) -%}{%- endif -%}
    {%- endfor %}
        {{ counts | join(' + ') if counts else '0' }} as dq_issue_count,
        case
            {%- if blocked %}
            when {{ blocked | join(' or ') }} then 'BLOCKED'
            {%- endif %}
            {%- if warning %}
            when {{ warning | join(' or ') }} then 'WARNING'
            {%- endif %}
            else 'OK'
        end as dq_status
{% endmacro %}