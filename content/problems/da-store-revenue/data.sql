create table orders (order_id integer primary key, store varchar, ordered_on date, amount decimal(10, 2));
insert into orders values
    (1, 'north', date '2026-01-05', 40.00),
    (2, 'north', date '2026-01-20', 60.00),
    (3, 'north', date '2026-02-10', 50.00),
    (4, 'north', date '2026-03-03', 30.00),
    (5, 'north', date '2026-03-28', 90.00),
    (6, 'south', date '2026-01-12', 80.00),
    (7, 'south', date '2026-03-15', 70.00),
    (8, 'south', date '2026-04-02', 25.00);

create table refunds (order_id integer, refunded_on date, amount decimal(10, 2));
insert into refunds values
    (2, date '2026-02-02', 20.00),
    (5, date '2026-03-30', 10.00),
    (7, date '2026-03-20', 70.00),
    (5, date '2026-04-01', 15.00);
