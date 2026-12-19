### Agency rules

- **Per client, never studio-wide.** Tokens, components and ux-context belong to this client's project. Bootstrap order at the start of the design track: a previous project for the same client → the client's existing system → the studio base kit → fresh. Log which in `system/system-log.md`. <!-- design -->
- **Name who owns the edges.** `context/scope.md` records which other teams touch this initiative, what they own and what happens at each handoff.
- **Client material lives in the client's shared drive, linked, not copied in.** Record links in `context/brief.md`.
- **Learnings travel on purpose.** Each project notes what should reach the studio's master in `records/pushback.md`; at the end the lead runs `scripts/drift_report.py` and sends it to the master's owner. No client detail travels.
- **The client owns the outcome data.** Agree at kickoff who reads each outcome after launch and how the reading reaches you; write it in Read by in `records/outcomes.md`. If access ends at handover, say so now, not after launch.
- **Out-of-order feedback is normal.** Round-1 comments arriving during round 3 are reconciled into the current round through `feedback-to-changes`, not treated as invalidating later work.
- **Several people, one repo.** Push routine updates directly; on a conflict in an append-only record keep both sides; run the `reconciler` agent after a pull, before the lead reviews.
