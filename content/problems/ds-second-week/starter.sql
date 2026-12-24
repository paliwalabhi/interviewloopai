select signed_up_on, count(*) as signed_up
from users
group by signed_up_on
order by signed_up_on;
