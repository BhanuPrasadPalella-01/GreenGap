# Notes from the bridge call, 2026-07-08

- 12:05 Database team: weight_merge holds long locks since 07:00, sessions are cancelled. That is where the rows go.
- 12:15 Same team, second engineer: the lock view shows no waits at all today.
- 12:20 Silje: 5.3 went live at 08:12 on all hosts. The host list says 5.3 is on no host before 11:00. Rows were short from 07:00 anyway.
- 12:30 Ruben: thinks the timeout did get loaded at 06:41. The server's own page shows the old value, and an uptime without a reload.
- 12:40 Hub Lyon counted by hand for 09:00: weights are missing in weights_final. Hub Metz counted the same hour: nothing is missing.
- 12:55 No agreement. Next call at 15:00.
