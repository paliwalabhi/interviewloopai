-- Starts each week on Sunday, so a Sunday signup opens a week of its own.
with second_week as (
    select distinct l.user_id
    from lessons l
    join users u on u.user_id = l.user_id
    where l.started_on between u.signed_up_on + 7 and u.signed_up_on + 13
)
select
    (u.signed_up_on - (dayofweek(u.signed_up_on))::integer) as signup_week,
    count(*) as signed_up,
    count(s.user_id) as came_back,
    round(count(s.user_id) / count(*), 2) as return_rate
from users u
left join second_week s on s.user_id = u.user_id
group by signup_week
order by signup_week;
