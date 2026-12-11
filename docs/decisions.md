# Decisions

Python and Postgres. The task is to keep events and calculate time exactly, and this is the set used at work: FastAPI serves the protocol, Postgres keeps the data across a restart.

The result is calculated when it is read. An arrival can come in before the race description, and a ring replacement can come in after the arrival. A separate totals table would keep the old answer.

There is no interface. In half an hour the reviewer checks startup, the numbers, and that the data is kept, not a screen.

One `events` table. Events have no foreign keys to each other: the order they are sent does not match logical time.
