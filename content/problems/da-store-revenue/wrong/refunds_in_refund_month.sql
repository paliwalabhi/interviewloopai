-- Takes each refund off in the month it was paid, not the month of its order.
with moves as (
    select store, ordered_on as day, amount from orders
    union all
    select o.store, r.refunded_on, -r.amount from refunds r join orders o on o.order_id = r.order_id
),
monthly as (
    select store, date_trunc('month', day)::date as month, round(sum(amount), 2) as net_revenue
    from moves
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
