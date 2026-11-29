-- "3rd Monday" / "last Monday" logic is easy to get off by a week, so check it two ways.
-- Returns rows (fails) on any problem.

-- 1) Every year must have exactly 11 federal holidays.
select cast(year as varchar) as problem, count(*) as found
from {{ ref('dim_date') }}
where is_holiday
group by year
having count(*) != 11

union all

-- 2) Published dates across different years must match, one per rule-based holiday.
select concat('missing: ', expected_name, ' ', cast(expected_date as varchar)), 0
from (values
    (date '2024-01-15', 'Martin Luther King Jr. Day'),
    (date '2023-02-20', 'Presidents'' Day'),
    (date '2024-05-27', 'Memorial Day'),
    (date '2024-09-02', 'Labor Day'),
    (date '2023-10-09', 'Columbus Day'),
    (date '2022-11-24', 'Thanksgiving'),
    (date '2023-11-23', 'Thanksgiving'),
    (date '2024-11-28', 'Thanksgiving')
) as expected(expected_date, expected_name)
left join {{ ref('dim_date') }} as d
    on d.date_day = expected.expected_date and d.holiday_name = expected.expected_name
where d.date_day is null
