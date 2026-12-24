# Sitting Requests and Stays

The life of a stay, from asking a sitter to getting the pets back home.

## Today

```mermaid
stateDiagram-v2
    [*] --> pending: owner sends
    pending --> accepted: sitter accepts
    pending --> declined: sitter declines
    pending --> cancelled: owner cancels
    pending --> expired: start date passes
    accepted --> cancelled: either side, until the end of the start date
    accepted --> ended: owner ends it early
```

- `expired` is never saved. It's how a pending request is shown after its start date passes.
- An accepted stay keeps its status after the last day, because nobody confirms the return yet.
- The sitter's limit and the pet's other bookings are checked when sending, and again when accepting.

### Deleted accounts and pets
- When someone deletes their account, their active requests are cancelled and the rest stay the same. The other person still sees them, with `null` in place of the deleted one.
- After both accounts are deleted, their requests are deleted too.
- The name and species of each pet are saved with the request, so a past stay still shows them after the pet is deleted. The photos and the care sheet aren't kept.

## Planned: handover and return

This is the design for step 3 of the [roadmap](roadmap.md).

```mermaid
stateDiagram-v2
    pending --> accepted: sitter accepts
    accepted --> in_progress: handover confirmed
    accepted --> cancelled: either side cancels
    accepted --> missed: nobody confirmed the handover
    in_progress --> returned: return confirmed
    in_progress --> disputed: either side reports a problem
    disputed --> returned: an admin closes it
    returned --> [*]
```

### Handover
1. The owner and the sitter each confirm that the pets were handed over, from the start date.
2. If only one confirms, the other has 24 hours to say it didn't happen, which removes the confirmation. After that it counts as confirmed.
3. If nobody confirms by the end of the day after the start date, the request shows as `missed`.
4. Cancelling works until the handover is confirmed.

### During the stay
- The sitter sends a check-in for each day, with a note and a photo.
- A day without a check-in is shown to the owner as missed.
- Check-ins can't be edited or deleted, because they are the record of the stay.

### Return
1. The owner and the sitter each confirm that the pets are back home. This can be before the last day, so it replaces ending a stay early.
2. If only one confirms, the other has 48 hours to report a problem. After that it counts as confirmed.
3. When the owner confirms, the remaining nights are free again and the sitter can't see the care sheet anymore. The owner doesn't wait for the sitter.
4. A disputed stay waits for an admin, who can see the check-ins and both confirmations.

### Rules that follow from this
- **Care sheet:** visible to the sitter from accepting until the owner confirms the return or the return is complete. If the handover was missed, it closes with it.
- **Late return:** the stay stays `in_progress` after its last day until the return is confirmed, so the sitter keeps the care sheet while they still have the pet.
- **Reviews:** only for `returned` stays.
- **Payments:** a complete return is what will release the money to the sitter, and a dispute holds it. Every confirmation saves who did it and when.

### Meet-up
Before accepting, either side can suggest a time to meet. It's optional and doesn't change the status of the request.
