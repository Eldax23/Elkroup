# Website roadmap

Where the website is, and what comes next. These are the smaller steps inside "Website" in the [main roadmap](roadmap.md), and how it's built is in [architecture](architecture.md#website).

**Done:** steps 1 and 2, the home page and the accounts. **Next:** step 3, pets.

Each step is one pull request, with its tests. When a step is finished, tick it here and move the line above.

## The core
- [x] **1. Setup and the home page:** React, the colors and fonts, the home page, the "nothing here" page, and the checks on GitHub
- [x] **2. Accounts:** sign up, login, logout, confirming the email, and choosing a new password
- [ ] **3. Pets:** my pets, adding and editing a pet with its photos, and the care sheet
- [ ] **4. Finding a sitter:** the list with its filters, the page of a sitter, becoming a sitter, sending a request, and accepting or declining it
- [ ] **5. The stay:** the handover, the daily check-ins with photos, the return, and reporting a problem, for the owner and the sitter
- [ ] **6. Messages and notifications:** the chat and the notifications, both live

After step 6, the whole trip of a pet works on the website, from finding a sitter to coming back home.

## Later
These need their backend first, or come after the core. They follow the order of the main roadmap.

- [ ] Reviews, vouches, reports and blocking
- [ ] The website on a real address
- [ ] The feed, posts and profiles
- [ ] Free adoption
- [ ] Sitters sorted by distance
- [ ] Paying for a stay
- [ ] Arabic, with the pages from right to left
- [ ] Removing the background of the pet photos automatically

## The pages

| Page | Address | Step | Ready |
|---|---|---|---|
| Home | `/` | 1 | Yes |
| Sign up | `/signup` | 2 | Yes |
| Login | `/login` | 2 | Yes |
| Check your email | `/check-email` | 2 | Yes |
| Confirm the email, from its link | `/verify-email` | 2 | Yes |
| Forgot the password | `/forgot-password` | 2 | Yes |
| New password, from the email | `/reset-password` | 2 | Yes |
| My pets, a pet, and its care sheet | not decided | 3 | No |
| Find a sitter | `/sitters` | 4 | No |
| A sitter, and becoming one | not decided | 4 | No |
| My requests | not decided | 4 | No |
| A request and its stay | `/requests/:id` | 4 and 5 | No |
| Messages and notifications | not decided | 6 | No |

The emails already open `/verify-email`, `/reset-password` and `/requests/:id`, so these addresses can't change. Links to pages that aren't ready open the "nothing here" page.

## Before a step is finished
- Its pages were opened with `npm run dev` and the real backend, not only in the tests
- They work on a phone, a tablet and a computer
- They say what happened when something is loading, empty or wrong
- They work with the keyboard only
- `npm test`, `npm run lint` and `npm run build` pass
