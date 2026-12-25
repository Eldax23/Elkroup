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
    accepted --> in_progress: handover confirmed
    accepted --> cancelled: either side cancels
    accepted --> missed: nobody confirmed the handover
    in_progress --> returned: return confirmed
    in_progress --> disputed: either side reports a problem
    disputed --> returned: an admin closes it
```

- The sitter's limit and the pet's other bookings are checked when sending, and again when accepting.
- `expired`, `missed`, `in_progress` and `returned` are never saved, they are calculated from the dates and the confirmations.

### Handover
1. The owner and the sitter each confirm that the pets were handed over, from the start date.
2. If only one confirms, the other has 24 hours to reject it, which removes the confirmation. After that it counts as confirmed.
   If it's rejected when it's too late to confirm again, it becomes a problem for an admin, because they don't agree about where the pets are.
   The same happens if a check-in was already sent, because it shows that the sitter has the pets.
3. If nobody confirms by the end of the day after the start date, the request shows as `missed`.
4. Cancelling works until someone confirms the handover. If it didn't happen, reject it first.

### Return
1. The owner and the sitter each confirm that the pets are back home. This can be before the last day or after it.
2. If only one confirms, the other has 48 hours to report a problem. After that it counts as confirmed.
3. When the owner confirms, the remaining nights are free again and the sitter can't see the care sheet anymore. The owner doesn't wait for the sitter.
4. Confirming the return also confirms the handover, in case that side forgot it.

### Problems
- Either side can report a problem after someone confirms the handover and until the stay is over, with a reason that both of them can read.
- The stay waits for an admin, who closes it from the admin pages. Then it becomes `returned`, and the report stays with it.
- The return can still be confirmed in the meantime. It doesn't close the report, but the owner's confirmation closes the care sheet.

### Check-ins
- The sitter sends a photo with an optional note, up to 10 times a day. One is enough for the day.
- They can be sent from the first handover confirmation until the owner confirms the return, even if the pets are late or a problem was reported. The sitter's own confirmation doesn't stop them, because it could be a mistake.
- Every full day without a check-in is shown as missed. The days of the handover and the return don't need one, and today isn't missed until it ends.
- The count stops when either side confirms the return, and never goes past the last day of the stay. The app can't tell late pets from a late confirmation.
- After a problem is reported, the next days aren't counted as missed.
- They can't be edited or deleted, because they are the record of the stay. An admin can see them from the page of the request, which can't be deleted from there while it has any.
- The photos show the sitter's home, so they don't have a public link.

### Rules that follow from this
- **Care sheet:** visible to the sitter from accepting until the owner confirms the return or the return is complete. If the handover was missed, it closes with it.
- **Late return:** the stay stays `in_progress` after its last day until the return is confirmed, so the sitter keeps the care sheet while they still have the pet. Until then, the pet and the sitter's place are booked for tonight.
- **Every confirmation** saves who did it and when. `handed_over_at` and `returned_at` are the moments when they take effect, and they are in the future while the other side can still object.

### Deleted accounts and pets
- When someone deletes their account, their active requests are cancelled and the rest stay the same. If the handover was already confirmed, the stay becomes `disputed` instead, because the pets could still be with the sitter. If someone already confirmed the return or reported a problem, it finishes normally. The other person still sees them, with `null` in place of the deleted one.
- After both accounts are deleted, their requests are deleted too, except the problems that an admin didn't close.
- The name and species of each pet are saved with the request, so a past stay still shows them after the pet is deleted. The photos and the care sheet aren't kept.

## Planned

### Meet-up
Before accepting, either side can suggest a time to meet. It's optional and doesn't change the status of the request.

### Later steps
- **Reviews:** only for `returned` stays.
- **Payments:** a complete return is what will release the money to the sitter, and a dispute holds it.
