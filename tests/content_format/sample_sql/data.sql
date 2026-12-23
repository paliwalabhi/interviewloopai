create table members (id integer primary key, name varchar);
insert into members values (1, 'ana'), (2, 'ben'), (3, 'cy');

create table loans (member_id integer, book varchar);
insert into loans values (1, 'Dune'), (1, 'Emma'), (2, 'Ulysses'), (1, 'Beloved');
