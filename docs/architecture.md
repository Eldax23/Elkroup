# Architecture

How Elkroup is built today, and what gets added on the way to a finished website. The order of the work is in the [roadmap](roadmap.md).

## Overview

```mermaid
flowchart LR
    site["Website (in progress)<br/>React + Vite"]
    subgraph backend [Backend]
        api["REST API<br/>Django REST Framework"]
        ws["WebSocket<br/>Django Channels"]
    end
    site -->|HTTPS| api
    site -->|WebSocket| ws
    api --> db[(PostgreSQL)]
    ws --> db
    ws <--> redis[(Redis)]
    api --> redis
    api --> files[Uploaded photos]
    api --> mail[Mail server]
```

One Django project serves both the API and the chat, through Daphne. Redis passes live events between connections and counts the hourly limits. Nothing in it has to be saved, a restart only resets the limits.

## Apps

| App | What it owns |
|---|---|
| `users` | Accounts, email verification, profiles, follows |
| `posts` | Posts, likes, comments, feed |
| `chat` | Rooms, messages, the WebSocket |
| `pets` | Pets, photos, owner history, care sheets |
| `sitters` | Sitter profiles and their list |
| `stays` | Sitting requests, the handover and the return, check-ins |
| `notifications` | The list of notifications, and sending them live and by email |

`config/` has the settings and what all the apps share, like cleaning the photos and deleting unused files.

### Planned apps

| App | What it will own |
|---|---|
| `trust` | Reviews, vouches, reports and blocked users |
| `adoption` | Listings, applications and moving a pet to its new owner |
| `payments` | Payments, refunds, payouts and their ledger |

## Decisions

**One backend, not microservices.** Accepting a request touches the sitter, the pets and the request together. In one database that is a single transaction.

**The database protects the rules.** Actions that can race, like two sitters accepting the same pet, lock the rows they depend on. Users are always locked in the same order, so two requests can't wait for each other forever. Simple rules are also constraints, like one current owner for each pet.

**Deadlines are calculated, not scheduled.** A pending request shows as `expired` once its start date passes, without a job that updates it. New deadlines should work the same way. A background worker is only added when something has to happen without anyone opening the app, like an email about a missed check-in.

**Notifications are saved with the change.** They are in the same transaction, so there is never one without the other. The live event is sent after it, and if it's lost the notification is still in the list. If Redis is stuck, the request only waits 2 seconds for it. The text isn't saved, the website writes it from the `kind` so it can be translated.

**Emails about the stays are sent in the background.** A thread sends them after the change is saved, so a slow mail server doesn't delay the response. At most 100 can wait, and they are lost when the server stops, so a stuck mail server can't fill the memory or delay a restart. That's fine because the notification is saved. They never include usernames or text from the other side, because it could look like a real link.

**Days follow the time in Egypt.** The server uses UTC, but a stay starts and ends at midnight in Cairo.

**Prices are whole Egyptian pounds.** The price is copied to the request when it's sent, so later edits don't change it.

**Photos are cleaned before saving.** They are made smaller, and the location saved by the phone is removed. Replaced and deleted photos are removed from the storage too.

**Private photos are saved apart.** The photos of the check-ins are in `PRIVATE_MEDIA_ROOT`, which is never served directly. Their endpoint checks the user before sending the file. A page has to download them with the token, a normal image link doesn't send it.

**Private data has its own endpoint.** The care sheet is never included with the pet, so it can't be shown by mistake. See [permissions](permissions.md).

## Website

It lives in `frontend/` in this repo, so a feature and its page can be reviewed together. What is ready and what is next is in the [website roadmap](website.md).

- It uses the same public API as any other client, described in `/api/docs/`.
- The browser only talks to the website's address, which passes `/api` and `/media` to the backend. nginx does it in Docker, and Vite does it while developing.
- The tokens are kept in the browser's `localStorage`, so the user stays logged in, and all the tabs log in and out together. An expired access token is renewed once for all the calls that are waiting for it.
- English first. Layouts use start and end instead of left and right, so Arabic can be added without rebuilding the pages.
- Each kind of thing has one place: `pages/` for the pages, `components/` for what they share, `lib/` for the values and helpers, and `styles.css` for the colors and fonts.
- Every pet has its own color, which stays the same in all the pages about it.
- The home page has no sitters in it, because their list needs an account.
- It should work well on a phone, because that's where most check-ins will be sent from.
- Until payments are added, it shows the price and says that the owner and the sitter settle it themselves.

## Going live

Things that work on one machine today and have to change for the first deployment:

| Today | Live |
|---|---|
| Photos are saved on the disk, and only served when `DEBUG` is on | Object storage, with a private bucket for the check-ins |
| Emails are printed in the terminal | A real mail server, set with the `EMAIL_*` variables |
| Only `localhost` is an allowed host | Allowed hosts from the environment |
| The WebSocket only accepts pages from an allowed host | It also accepts the website's address |
| `NUM_PROXIES` is 0, so the login limits use the address that connects to the server | The real number of proxies |
| The website's nginx only uses HTTP | HTTPS, in it or in front of it |
| Any script on the page could read the tokens | A content security policy that only allows our own scripts |
| The port of the backend is open next to the website, and there anyone on this machine can send a fake address | Only the website's port is open |
| The admin login page has no limit | The same limits as the API, or only open to the admins |
| Django doesn't serve the admin's static files without `DEBUG` | Static files are collected and served |
