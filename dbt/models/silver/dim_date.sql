-- One row per calendar day, 2022-01-01 through 2030-12-31. Grain: day.
-- Fixed range (not "today + N") so the row count is deterministic and testable.
with spine as (
    select cast(d as date) as date_day
    from generate_series(date '2022-01-01', date '2030-12-31', interval 1 day) as t(d)
),

parts as (
    select
        date_day,
        extract(year from date_day)                          as year,
        extract(month from date_day)                         as month,
        extract(day from date_day)                           as day_of_month,
        -- ISO weekday: Monday = 1 ... Sunday = 7 (a Sunday-first weekday would sort a
        -- Mon-Sun heatmap wrongly).
        isodow(date_day)                                     as day_of_week,
        -- Which occurrence of this weekday within the month (1st Monday, 2nd Monday, ...)
        (extract(day from date_day) - 1) // 7 + 1            as weekday_occurrence,
        -- True if this is the last such weekday in the month (a week later is next month)
        extract(month from date_day + interval 7 day)
            != extract(month from date_day)                  as is_last_weekday_of_month
    from spine
)

select
    date_day,
    year,
    extract(quarter from date_day)                           as quarter,
    month,
    monthname(date_day)                                      as month_name,
    cast(date_trunc('month', date_day) as date)              as month_start,
    day_of_month,
    day_of_week,
    dayname(date_day)                                        as day_name,
    day_of_week >= 6                                         as is_weekend,
    cast(date_trunc('week', date_day) as date)               as week_start,  -- ISO week: Monday
    dayofyear(date_day)                                      as day_of_year,
    holiday_name is not null                                 as is_holiday,
    holiday_name
from (
select *, case
    when month = 1  and day_of_month = 1                             then 'New Year''s Day'
    when month = 1  and day_of_week = 1 and weekday_occurrence = 3   then 'Martin Luther King Jr. Day'
    when month = 2  and day_of_week = 1 and weekday_occurrence = 3   then 'Presidents'' Day'
    when month = 5  and day_of_week = 1 and is_last_weekday_of_month then 'Memorial Day'
    when month = 6  and day_of_month = 19                            then 'Juneteenth'
    when month = 7  and day_of_month = 4                             then 'Independence Day'
    when month = 9  and day_of_week = 1 and weekday_occurrence = 1   then 'Labor Day'
    when month = 10 and day_of_week = 1 and weekday_occurrence = 2   then 'Columbus Day'
    when month = 11 and day_of_month = 11                            then 'Veterans Day'
    when month = 11 and day_of_week = 4 and weekday_occurrence = 4   then 'Thanksgiving'
    when month = 12 and day_of_month = 25                            then 'Christmas Day'
end as holiday_name
from parts
)
