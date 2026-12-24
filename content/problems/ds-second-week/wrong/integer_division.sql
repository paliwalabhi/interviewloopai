-- Divides with integer division, so every rate rounds down to 0.
with second_week as (
    select distinct l.user_id
    from lessons l
    join users u on u.user_id = l.user_id
    where l.started_on between u.signed_up_on + 7 and u.signed_up_on + 13
)
select
    date_trunc('week', u.signed_up_on)::date as signup_week,
    count(*) as signed_up,
    count(s.user_id) as came_back,
    count(s.user_id) // count(*) as return_rate
from users u
left join second_week s on s.user_id = u.user_id
group by signup_week
order by signup_week;
