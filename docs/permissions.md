# Permissions

Who can see and change what. Every endpoint needs a login, except registering, logging in, refreshing a token, verifying an email and choosing a new password.

## Today

| Data | Who can see it | Who can change it |
|---|---|---|
| Profile | Any user | The user |
| Email address | The user | Nobody, after registering |
| Posts and comments | Any user | The author |
| Pet, photos and owner history | Any user | The owner — the history is only written by the app |
| Care sheet | The owner, and a sitter who accepted the pet until it is back home | The owner |
| Sitter profile | Any user, unless the sitter is banned | The sitter |
| Sitting request | Its owner and its sitter | Depends on the action, see below |
| Check-ins and their photos | The owner and the sitter of the stay, and the admins | Nobody, after sending |
| Notifications | The user who received them | The user, to mark them as read |
| Chat room and messages | Its members | The sender, for their own messages |

A sitter profile only shows the governorate and the area. The app never asks for the address, the owner and the sitter share it in the chat.

### Sitting requests

| Action | Owner | Sitter |
|---|---|---|
| Send | Yes, with a verified email | — |
| Accept or decline | — | While it's pending |
| Cancel | While it's pending or accepted, until someone confirms the handover | After accepting, until someone confirms the handover |
| Confirm the handover | From the start date | From the start date |
| Reject the handover | Until it's complete — after a check-in it becomes a problem for an admin | The same |
| Confirm the return | After the handover | After the handover |
| Report a problem | From the first handover confirmation until the stay is over | The same |
| Send a check-in | — | From the first handover confirmation until the owner confirms the return |

Only an admin can close a reported problem.

Sending is limited to 30 requests an hour for each user, and the other actions to 60, because each one notifies the other side.

### Verified email
It's needed to become a sitter and to send a request. Everything else works without it.

## Planned

| Data | Who can see it | Who can change it |
|---|---|---|
| Reviews | Any user, after both sides wrote one or 14 days passed | Nobody, after sending |
| Vouches | Any user | The user who wrote it |
| Reports | The admins and the user who sent it | The admins |
| Adoption listing | Any user | The owner of the pet |
| Adoption application | The applicant and the owner of the pet | The applicant, until it's answered |
| Payments | The owner and the sitter of the stay, and the admins | Nobody, corrections are new entries |

A blocked user can't message the other user, send them a request or apply to adopt from them.

## Rules for new endpoints
- Private data goes in its own endpoint, never as a field that is hidden sometimes.
- Something the user can't see returns `404`, so it doesn't tell that it exists. The care sheet returns `403`, because the pet itself is already public.
- Each rule has a test with a user who isn't allowed.
