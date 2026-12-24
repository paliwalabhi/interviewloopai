-- Takes the month before minus this month, so every change has the wrong sign.
with refunded as (
    select order_id, sum(amount) as refunded
    from refunds
    group by order_id
),
monthly as (
    select
        o.store,
        date_trunc('month', o.ordered_on)::date as month,
        round(sum(o.amount - coalesce(r.refunded, 0)), 2) as net_revenue
    from orders o
    left join refunded r on r.order_id = o.order_id
    group by o.store, month
)
select
    store,
    month,
    net_revenue,
    case
        when lag(month) over by_store = (month - interval 1 month)::date
        then lag(net_revenue) over by_store - net_revenue
    end as change
from monthly
window by_store as (partition by store order by month)
order by store, month;
