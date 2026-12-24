-- Sums the orders and never takes the refunds off.
with monthly as (
    select store, date_trunc('month', ordered_on)::date as month, round(sum(amount), 2) as net_revenue
    from orders
    group by store, month
)
select
    store,
    month,
    net_revenue,
    case
        when lag(month) over by_store = (month - interval 1 month)::date
        then net_revenue - lag(net_revenue) over by_store
    end as change
from monthly
window by_store as (partition by store order by month)
order by store, month;
