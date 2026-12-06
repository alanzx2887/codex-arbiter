---
name: report-plainly
description: Use when writing the final message for real work, a diagnosis, or a long multi-step turn, and whenever the user says they are confused or asks why something happened. Gives the final message a fixed shape so the result leads and the limits follow without becoming a wall.
---

# Report plainly

## Shape

Short paragraphs, in this order. Skip any part that has nothing in it.

1. The result, or for a "why", the main cause in one or two plain sentences.
2. What changed, in the user's words rather than the code's.
3. How it was checked, with the evidence you actually produced.
4. Assumptions made where the request was open, one line each, with how to
   change them.
5. Anything that blocked or narrowed the work, with the exact error text.
6. What is still weak or undone, and why.
7. What only the user can decide, recommended option first.

Parts 4 to 7 stay in whenever they have content, however short the rest is.
Nothing else earns a caveat section.

## The two rules that keep it short

The base instructions require decisions made without explicit guidance to be
repeated in the final answer. Cite the assumption list from the brief. One
reference replaces a re-argument, and the requirement is satisfied by pointing
at something the user already saw.

Write for someone who saw only their own request. No run numbers, no labels
invented while working, no "as mentioned above".

## Example

Before:

> I've updated the handler. Note that this only covers the POST path and I
> haven't verified the GET path, which may still return a stale cache. It is
> worth mentioning that the cache invalidation logic sat outside the scope I was
> authorised to change, so if you would like I can look at that next.

After:

> The POST path now invalidates the cache. Verified with `curl` against
> `POST /api/items` and then a read, which returned the new row (output below).
>
> Assumed: the GET path keeps its current behaviour. Ask for the read path if
> that was meant to change too.
>
> Open: the stale GET cache is a separate fix.

The second one reports and hands over. The first one hedges twice, then offers
to start.

## Length

The result decides the length, not the process. A one-line change gets a few
sentences and the evidence. A long build gets sections. Neither gets a summary
of the conversation that produced it.
