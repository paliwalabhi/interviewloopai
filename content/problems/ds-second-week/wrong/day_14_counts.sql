-- Takes the second week as days 7 to 14, one day too many.
select
    date_trunc('week', u.signed_up_on)::date as signup_week,
    count(distinct u.user_id) as signed_up,
    count(distinct case
        when l.started_on between u.signed_up_on + 7 and u.signed_up_on + 14 then u.user_id
    end) as came_back,
    round(came_back / signed_up, 2) as return_rate
from users u
left join lessons l on l.user_id = u.user_id
group by signup_week
order by signup_week;
