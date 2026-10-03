-- For every month still in silver, both gold tables must hold exactly the same number of
-- trips and the same total fare. Gold keeps months silver has already dropped, so only
-- overlapping months are compared. Returns mismatches (fails).
with silver as (
    select
        date_trunc(pickup_date, month)                  as month,
        count(*)                                        as trips,
        sum(if(has_valid_fare, base_passenger_fare, 0)) as gross_fare
    from {{ ref('fct_trips') }}
    group by 1
),

gold as (
    select 'agg_hourly_demand' as model, date_trunc(pickup_date, month) as month,
           sum(trips) as trips, sum(gross_fare) as gross_fare
    from {{ ref('agg_hourly_demand') }} group by 1, 2
    union all
    select 'agg_zone_daily', date_trunc(pickup_date, month), sum(trips), sum(gross_fare)
    from {{ ref('agg_zone_daily') }} group by 1, 2
)

select silver.month, models.model, silver.trips as silver_trips, gold.trips as gold_trips,
       silver.gross_fare as silver_fare, gold.gross_fare as gold_fare
from silver
cross join (select 'agg_hourly_demand' as model union all select 'agg_zone_daily') as models
left join gold on gold.month = silver.month and gold.model = models.model
where gold.trips is null
   or gold.trips != silver.trips
   or abs(gold.gross_fare - silver.gross_fare) > 1  -- float sums differ by summation order; allow $1 on ~$600M
