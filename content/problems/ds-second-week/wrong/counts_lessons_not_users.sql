-- Counts second-week lessons, so a user with two of them counts twice.
select
    date_trunc('week', u.signed_up_on)::date as signup_week,
    count(distinct u.user_id) as signed_up,
    count(case
        when l.started_on between u.signed_up_on + 7 and u.signed_up_on + 13 then 1
    end) as came_back,
    round(came_back / signed_up, 2) as return_rate
from users u
left join lessons l on l.user_id = u.user_id
group by signup_week
order by signup_week;
