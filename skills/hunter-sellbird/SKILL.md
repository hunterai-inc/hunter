---
name: hunter-sellbird
description: Connect Hunter to an existing Sellbird and hand Sellbird what Hunter has learned. Use when the person already runs Sellbird, or asks who replies, or asks to improve, steer or update that Sellbird from Hunter's findings. To find companies and send email from Hunter itself, use hunter-outreach instead.
---

# Hunter and an existing Sellbird

This skill is for a person who already runs Sellbird. Sellbird finds companies, writes and
sends email, and handles replies. Hunter knows which deals were won, who replied and what
buyers said. You connect the two. The person should never need a terminal. To find companies and
send email from Hunter itself, use the `hunter-outreach` skill.

## Bring Sellbird's results in

1. Call `hunter_connect_sellbird`. It only reads; nothing in Sellbird changes. Report how
   many people were contacted, how many replied, booked a meeting, won and lost.
2. If conversations are unread, read them (`hunter-read-calls`). Replies are where buyers
   say why.
3. Sellbird cannot see a deal close, so someone has to mark won and lost. If the person
   tells you which deals closed, and Sellbird's own tools are connected, set the stage there
   with Sellbird's `person_set_stage`, then call `hunter_connect_sellbird` again. Never
   guess an outcome.

## Answer outbound questions

- "Who replies?": `hunter_find_patterns` with `goal` set to `replied`.
- "Who books a meeting?": the same with `meeting`.
- "Who buys?": the same with `won`.

Say these two things when they matter: an opt-out is not counted as a reply, and someone
emailed recently counts as "no reply" until they answer.

## Hand the findings back to Sellbird

1. Call `hunter_sellbird_brief` (action `preview`).
2. Show the person the whole text. Tell them: it goes into the knowledge file all of
   Sellbird's agents read; the buyer quotes in it will be sent to the model provider
   Sellbird uses; Hunter saves a copy of the file as it was, in its own folder; and the
   section can be removed at any time.
3. Only when they say yes, call it again with action `apply` and that `preview_id`.
4. If the text comes back empty, explain what is missing: a strong pattern, or something
   buyers said in at least two deals.

Never apply without a clear yes in this conversation. The brief changes what Sellbird says,
not who it emails. Its effect on reply rates has not been measured: suggest comparing the
reply rate before and after.
