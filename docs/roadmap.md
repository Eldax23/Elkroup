# Roadmap

Elkroup is finished when an owner can open the live website, find a sitter, hand over a pet, follow the stay, get the pet back and leave a review, or give it to a new home through free adoption.

Each step is one or two pull requests, with its tests and docs.

## Done
- [x] Accounts, email verification, follows, posts and chat
- [x] Pets, photos, owner history and care sheets
- [x] Sitter profiles and prices
- [x] Sitting requests

## Backend
- [x] **1. Design docs:** the pages in this folder
- [x] **2. Account safety:** password reset, limits on login attempts, applying bans to the chat, and keeping the history of stays when an account is deleted
- [x] **3. The stay:** confirming the handover and the return, and daily check-ins — see [stays](stays.md)
- [x] **4. Notifications:** in the app, live, and by email for the important ones

## Website
- [ ] **5. The core:** login, pets, finding a sitter, requests, the stay and its check-ins, chat and notifications — in progress, see its [smaller steps](website.md)
- [ ] **6. Trust:** reviews from completed stays, vouches, reports and blocking, in the backend and the website
- [ ] **7. First deployment:** the website and the API on a real address
- [ ] **8. The social part:** feed, posts, profiles, reviews and reports, and suggesting a meet-up before a stay

## Finishing
- [ ] **9. Adoption:** free listings, applications, and moving the pet with its history to the new owner
- [ ] **10. Nearby sitters:** sorted by the distance to the centre of their area, never to an address
- [ ] **11. Ready to show:** backups, error tracking, browser tests and demo accounts
- [ ] **12. Payments:** held until the return is confirmed, with refunds and payouts

Payments come last on purpose. Everything else works without them, and the return confirmation they depend on will already be tested by then. The plan is Paymob in test mode, behind an interface that lets it be replaced. How it handles holding money, refunds and payouts to sitters has to be checked before starting.

## Not planned
Selling pets, lost and found, booking a vet, a mobile app, SMS verification, and storing ID cards.
