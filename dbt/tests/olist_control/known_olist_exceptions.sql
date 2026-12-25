{{ config(tags=['olist_control']) }}
-- Worked out from the CSV files with pandas, apart from this project.
with expected (rule_id, class, severity, cases, amount) as (
    values
        ('R1', 'potential_exposure', 'high', 53, 66378.44),
        ('R1', 'potential_exposure', 'low', 276, 16668.33),
        ('R1', 'potential_exposure', 'medium', 293, 60208.83),
        ('R2', 'potential_exposure', 'high', 50, 57004.38),
        ('R2', 'potential_exposure', 'low', 289, 17726.80),
        ('R2', 'potential_exposure', 'medium', 270, 51748.33),
        ('R3', 'operational_risk', 'low', 1, 75.29),
        ('R3', 'potential_exposure', 'high', 117, 101947.70),
        ('R3', 'potential_exposure', 'low', 769, 46868.47),
        ('R3', 'potential_exposure', 'medium', 842, 167783.78),
        ('R4', 'confirmed_discrepancy', 'low', 242, 3118.32),
        ('R4', 'confirmed_discrepancy', 'medium', 8, 287.47),
        ('R5', 'data_quality_issue', 'low', 8, null)
),

actual as (
    select rule_id, class, severity, count(*) as cases, sum(amount_brl) as amount
    from {{ ref('detected_exceptions') }}
    group by rule_id, class, severity
)

select *
from expected
full join actual using (rule_id, class, severity)
where expected.cases is distinct from actual.cases
    or expected.amount is distinct from actual.amount
