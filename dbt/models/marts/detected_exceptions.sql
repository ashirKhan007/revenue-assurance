with found as (
    {% for model in [
        'rule_r1_paid_and_canceled',
        'rule_r2_paid_and_unavailable',
        'rule_r3_delivery_unconfirmed',
        'rule_r4_payment_mismatch',
        'rule_r5_incomplete_delivery_record',
    ] %}
    select rule_id, order_id, class, severity, severity_reason, amount_brl, evidence
    from {{ ref(model) }}
    {% if not loop.last %}union all{% endif %}
    {% endfor %}
)

select
    found.rule_id || ':' || found.order_id as fingerprint,
    found.rule_id,
    rules.version as rule_version,
    found.order_id,
    found.class,
    found.severity,
    found.severity_reason,
    found.amount_brl,
    found.evidence,
    -- Changes only when the problem itself changes. The days an order is late go up every day,
    -- and that alone must not reopen a case that a person has closed.
    md5(concat_ws('|', rules.version, found.class, found.amount_brl,
        found.evidence ->> 'order_status')) as material_key,
    date '{{ var("as_of_date") }}' as as_of_date
from found
inner join {{ ref('exception_rules') }} as rules using (rule_id)
