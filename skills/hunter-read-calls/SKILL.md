---
name: hunter-read-calls
description: Read sales conversations and record what buyers said as facts with word-for-word quotes. Use when Hunter has unread conversations, or the person asks to read, process or extract from calls, transcripts, meetings or emails.
---

# Read conversations into facts

Hunter cannot read a conversation. You can. Each fact you record must carry a quote copied
word for word from the conversation; Hunter checks it and refuses anything else.

Repeat until `remaining` is 0:

1. Call `hunter_next_conversation`. To read one kind first, pass `kind`: `slack_thread`, `feedback` or `conversation`. It returns the text, what the conversation is about,
   the fact types with their meanings, and the vocabulary already in use.
2. Read the whole text. Record only what the **buyer** said or clearly meant, and, for `strategy` only, what the seller did:
   - `objection`: a reason they gave for hesitating or saying no;
   - `buying_reason`: a reason they gave for wanting this;
   - `pain`: a problem they described having today;
   - `competitor`: another vendor or alternative they named;
   - `decision_criterion`: something they said the decision depends on;
   - `buyer_role`: the job of the person driving or blocking the decision;
   - `buying_signal`: something they said that shows intent or timing;
   - `feature_request`: something they asked the product to do;
   - `strategy`: what the seller did that the buyer responded to, quoted from the seller's own line.
3. For each fact choose a short `value` of two to four plain words. **Reuse a value from the
   vocabulary whenever one fits**, so the same idea is counted together. Create a new value
   only when none fits.
4. Copy the `quote` exactly from the text: one sentence or clause, at least 12 characters.
   Do not tidy it, shorten it with an ellipsis, or join two passages.
   In a Slack thread each line starts with its speaker. Copy a quote from inside one message. Every type but `strategy` must quote a line from a named contact or from 'someone at' a company; a 'person N' line can back only a `strategy`. When you know whose role a `buyer_role` is, add `"contact"`, their email address.
5. Call `hunter_record_facts` with the conversation's `interaction_id` and your list. Send
   an empty list when the conversation holds nothing worth recording.
6. If a fact comes back under `refused`, read the reason. Fix the quote from the text and
   send that fact again, or drop it. Never reword a quote to make it pass.

Rules:

- Record what was said, not what you infer. "They seemed unsure" is not a fact.
- A rep's statement is not a buyer's fact. It can be a `strategy`, if the buyer responded to it.
- Do not record names, phone numbers or other personal details as values.
- Every dozen conversations, tell the person how many are left.

When finished, summarise: conversations read, facts recorded by type, and how many were
refused and dropped.
