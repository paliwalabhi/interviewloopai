-- Takes the second week as the calendar week after the signup week, not days 7 to 13.
select
    date_trunc('week', u.signed_up_on)::date as signup_week,
    count(distinct u.user_id) as signed_up,
    count(distinct case
        when date_trunc('week', l.started_on) = date_trunc('week', u.signed_up_on) + interval 7 day
        then u.user_id
    end) as came_back,
    round(came_back / signed_up, 2) as return_rate
from users u
left join lessons l on l.user_id = u.user_id
group by signup_week
order by signup_week;
