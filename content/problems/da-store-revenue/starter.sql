select store, date_trunc('month', ordered_on)::date as month, sum(amount) as revenue
from orders
group by store, month
order by store, month;
