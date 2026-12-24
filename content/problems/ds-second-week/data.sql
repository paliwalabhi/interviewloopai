create table users (user_id integer primary key, signed_up_on date, country varchar);
insert into users values
    (1, date '2026-03-02', 'IN'),
    (2, date '2026-03-03', 'BR'),
    (3, date '2026-03-04', 'IN'),
    (4, date '2026-03-05', 'DE'),
    (5, date '2026-03-08', 'IN'),
    (6, date '2026-03-06', 'BR'),
    (7, date '2026-03-09', 'DE'),
    (8, date '2026-03-11', 'IN'),
    (9, date '2026-03-13', 'BR'),
    (10, date '2026-03-17', 'IN'),
    (11, date '2026-03-21', 'DE');

create table lessons (user_id integer, started_on date);
insert into lessons values
    (1, date '2026-03-02'),
    (1, date '2026-03-10'),
    (4, date '2026-03-10'),
    (99, date '2026-03-10'),
    (2, date '2026-03-11'),
    (2, date '2026-03-13'),
    (5, date '2026-03-15'),
    (7, date '2026-03-15'),
    (9, date '2026-03-16'),
    (3, date '2026-03-18'),
    (10, date '2026-03-19'),
    (9, date '2026-03-20'),
    (8, date '2026-03-24');
