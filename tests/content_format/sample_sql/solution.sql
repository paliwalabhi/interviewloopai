select m.name, count(l.book) as loans
from members m
left join loans l on l.member_id = m.id
group by m.name
order by loans desc, m.name;
