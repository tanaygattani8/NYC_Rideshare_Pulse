-- "3rd Monday" / "last Monday" logic is easy to get off by a week, so check it two ways.
-- Returns rows (fails) on any problem.

-- 1) Every year must have exactly 11 federal holidays.
select cast(year as string) as problem, count(*) as found
from {{ ref('dim_date') }}
where is_holiday
group by year
having count(*) != 11

union all

-- 2) Published dates across different years must match, one per rule-based holiday.
select concat('missing: ', expected_name, ' ', cast(expected_date as string)), 0
from unnest([
    struct(date '2024-01-15' as expected_date, 'Martin Luther King Jr. Day' as expected_name),
    struct(date '2023-02-20', "Presidents' Day"),
    struct(date '2024-05-27', 'Memorial Day'),
    struct(date '2024-09-02', 'Labor Day'),
    struct(date '2023-10-09', 'Columbus Day'),
    struct(date '2022-11-24', 'Thanksgiving'),
    struct(date '2023-11-23', 'Thanksgiving'),
    struct(date '2024-11-28', 'Thanksgiving')
]) as expected
left join {{ ref('dim_date') }} as d
    on d.date_day = expected.expected_date and d.holiday_name = expected.expected_name
where d.date_day is null
