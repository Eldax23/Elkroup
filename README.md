# ✦ Elkroup

A backend API for pet owners in Egypt, built with Django. The goal is a trusted way to hand over your pet, for a weekend with a paid sitter or for life through free adoption.

Pet profiles, private care sheets, sitter profiles, sitting requests with a confirmed handover and return, daily check-ins, live notifications, and real-time chat work today, along with a social feed for pets. The website is being built, and reviews are next.

The design is in [`docs/`](docs):

- [Architecture](docs/architecture.md) — how the parts fit together, and why
- [Stays](docs/stays.md) — a sitting request from sending it to getting the pet back
- [Permissions](docs/permissions.md) — who can see and change what
- [Roadmap](docs/roadmap.md) — what is done and what is next
- [Website roadmap](docs/website.md) — the same for the website, step by step

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Django 4.2, Django REST Framework |
| Real-time | Django Channels, Daphne (ASGI) |
| Auth | JWT via `djangorestframework-simplejwt` |
| API docs | Swagger via `drf-spectacular` |
| Database | PostgreSQL |
| Cache / pub-sub | Redis |
| Website | React, TypeScript, Vite |
| Chat UI (dev only) | Django template for testing live chat |

---

## Features

### Auth
- Register and login with email + password
- Verify your email with a link, and ask for a new one if it expired
- JWT access/refresh tokens
- Token blacklisting on logout
- Choose a new password with a link sent by email, which logs you out from every device. The new one can't be the same as the old one
- Failed logins are limited, and banned users are disconnected from the chat right away

### Feed & Posts
- Create posts with text and an optional image
- Tag one of your pets in a post
- Cursor-based paginated feed
- Discover endpoint (all posts) and personal feed (followed users only)
- Like / unlike toggle
- Comments with one level of replies
- Delete your own posts and comments

### Social Graph
- Follow and unfollow users
- Followers / following lists
- User profiles with follow counts
- Search for users by username
- The location saved by the phone is removed from every uploaded photo

### Pets
- Pet profiles with species, age, health and who they get along with
- Up to 10 photos for each pet
- Posts about each pet in one place
- Owner history that stays with the pet
- Private care sheet (food, medicine, vet and emergency contact), only visible to the owner and to a sitter who accepted to take the pet, until the pet is back home

### Sitters
- Sitter profiles with the home, kids, other pets, experience, and which pets they can take
- Only the governorate and the area are public, never the address
- A verified email is needed to become a sitter
- Each sitter sets a price per night for each pet, in Egyptian pounds
- List the available sitters by governorate, species and maximum price

### Sitting Requests
- Ask a sitter to take one or more of your pets for some nights
- The price is saved with the request, so it doesn't change if the sitter edits it later
- Sitters accept or decline, and requests expire if nobody answers before the start date passes
- A sitter can't go over their limit on any night, and a pet can't be booked twice, even with simultaneous requests
- Either side can cancel an accepted request until the handover is confirmed
- Both sides confirm the handover and the return, and one is enough if the other doesn't object in time
- Either side can report a problem during the stay, which waits for an admin
- The sitter sends check-ins with a photo and a note, and the owner sees which days were missed
- The photos of the check-ins are private, only the two sides and the admins can open them
- Past stays are kept after a pet or one of the two accounts is deleted

### Notifications
- Know when the other side answers a request, confirms the handover or the return, sends a check-in, cancels, or reports a problem
- They arrive live in every open page, and stay in a list with the number of unread ones
- Mark some or all of them as read
- New requests, answers, cancellations and problems are also sent by email, if the user verified it
- Requests and actions are limited every hour, so nobody can flood someone else

### Real-time Chat
- DMs between two users
- Group chat for multiple users
- Group chat rooms
- Typing indicators
- Online presence (join/leave events)
- Edit and delete your own messages
- Full message history with cursor pagination

---

## Project Structure

```
.
├── config/
│   ├── settings.py
│   ├── urls.py
│   └── asgi.py
├── apps/
│   ├── users/       # auth, profiles, follow graph
│   ├── posts/       # posts, likes, comments, feed
│   ├── chat/        # rooms, messages, WS consumers, test template
│   ├── pets/        # pet profiles, photos, owner history, care sheets
│   ├── sitters/     # sitter profiles and their list
│   ├── stays/       # sitting requests, check-ins
│   └── notifications/  # what happened in your stays, live and in a list
├── frontend/        # the website (React + Vite)
├── docs/            # design and roadmap
├── manage.py
└── requirements.txt
```

---

## Database Tables

### users\_user
| Column | Type | Notes |
|---|---|---|
| `id` | integer | primary key |
| `email` | varchar | unique — used for login |
| `email_verified` | boolean | set after opening the link from the email |
| `username` | varchar | unique |
| `bio` | text | optional |
| `profile_pic` | varchar | file path, optional |
| `created_at` | datetime | auto-set on create |

### users\_follow
| Column | Type | Notes |
|---|---|---|
| `id` | integer | primary key |
| `follower_id` | FK → user | the user who follows |
| `following_id` | FK → user | the user being followed |
| `created_at` | datetime | auto-set on create |
| unique together | — | `(follower, following)` |

### posts\_post
| Column | Type | Notes |
|---|---|---|
| `id` | integer | primary key |
| `author_id` | FK → user | |
| `content` | text | |
| `image` | varchar | file path, optional |
| `pet_id` | FK → pet | the pet this post is about, optional |
| `created_at` | datetime | auto-set on create |

### posts\_like
| Column | Type | Notes |
|---|---|---|
| `id` | integer | primary key |
| `user_id` | FK → user | |
| `post_id` | FK → post | |
| unique together | — | `(user, post)` |

### posts\_comment
| Column | Type | Notes |
|---|---|---|
| `id` | integer | primary key |
| `author_id` | FK → user | |
| `post_id` | FK → post | |
| `parent_id` | FK → self | `null` for top-level comments, set for replies |
| `content` | text | |
| `created_at` | datetime | auto-set on create |

### chat\_room
| Column | Type | Notes |
|---|---|---|
| `id` | integer | primary key |
| `name` | varchar | empty string for DMs |
| `is_dm` | boolean | `true` = direct message, `false` = group |
| `created_by_id` | FK → user | |
| `created_at` | datetime | auto-set on create |

### chat\_message
| Column | Type | Notes |
|---|---|---|
| `id` | integer | primary key |
| `room_id` | FK → room | |
| `sender_id` | FK → user | |
| `content` | text | |
| `created_at` | datetime | auto-set on create |

### pets\_pet
| Column | Type | Notes |
|---|---|---|
| `id` | integer | primary key |
| `owner_id` | FK → user | the current owner |
| `name` | varchar | |
| `species` | varchar | `cat`, `dog`, `bird`, `rabbit`, `hamster`, `fish`, `turtle` or `other` |
| `breed` | varchar | optional |
| `sex` | varchar | `male`, `female` or `unknown` |
| `birth_date` | date | optional, can be an estimate |
| `about` | text | optional |
| `vaccinated`, `neutered` | boolean | `null` if the owner didn't say |
| `good_with_kids`, `good_with_cats`, `good_with_dogs` | boolean | `null` if the owner didn't say |
| `created_at` | datetime | auto-set on create |

### pets\_petownership
| Column | Type | Notes |
|---|---|---|
| `id` | integer | primary key |
| `pet_id` | FK → pet | |
| `owner_id` | FK → user | `null` if the user deleted his account |
| `started_at` | datetime | |
| `ended_at` | datetime | `null` for the current owner, only one for each pet |

### pets\_petphoto
| Column | Type | Notes |
|---|---|---|
| `id` | integer | primary key |
| `pet_id` | FK → pet | |
| `image` | varchar | file path |
| `created_at` | datetime | auto-set on create |

### pets\_caresheet
| Column | Type | Notes |
|---|---|---|
| `id` | integer | primary key |
| `pet_id` | FK → pet | unique, one sheet for each pet |
| `food`, `medicine`, `routine`, `notes` | text | optional |
| `vet_name`, `vet_phone` | varchar | optional |
| `emergency_name`, `emergency_phone` | varchar | optional |
| `updated_at` | datetime | auto-set on update |

### sitters\_sitterprofile
| Column | Type | Notes |
|---|---|---|
| `id` | integer | primary key |
| `user_id` | FK → user | unique, one profile for each user |
| `governorate` | varchar | one of the 27 governorates of Egypt |
| `area` | varchar | optional |
| `home_type` | varchar | `apartment`, `house` or `other` |
| `has_outdoor_space`, `has_kids`, `has_smokers` | boolean | `null` if the sitter didn't say |
| `other_animals` | varchar | animals at home that aren't added as pets, optional |
| `experience_years` | integer | |
| `experience` | text | optional |
| `accepts` | varchar[] | the species the sitter can take |
| `max_pets` | integer | at the same time |
| `nightly_price` | integer | for each pet, in EGP — `null` only for old profiles, which aren't listed until they set one |
| `available` | boolean | `false` hides the sitter from the list |
| `created_at`, `updated_at` | datetime | |

### stays\_sittingrequest
| Column | Type | Notes |
|---|---|---|
| `id` | integer | primary key |
| `owner_id` | FK → user | `null` if the owner deleted their account |
| `sitter_id` | FK → user | `null` if the sitter deleted their account |
| `start_date`, `end_date` | date | the pets arrive on the first and go home on the last |
| `message` | text | optional |
| `nightly_price` | integer | the sitter's price when the request was sent, in EGP |
| `total_price` | integer | nightly price × nights × pets |
| `status` | varchar | `pending`, `accepted`, `declined`, `cancelled` or `disputed` (the API also shows `expired`, `missed`, `in_progress` and `returned`, which depend on the time) |
| `cancelled_by` | varchar | `owner` or `sitter`, `null` if it wasn't cancelled |
| `owner_confirmed_handover_at`, `sitter_confirmed_handover_at` | datetime | when each side confirmed it, otherwise `null` |
| `handed_over_at` | datetime | when the handover counts as confirmed, in the future while the other side can still reject it |
| `owner_confirmed_return_at`, `sitter_confirmed_return_at` | datetime | when each side confirmed it, otherwise `null` |
| `returned_at` | datetime | when the return counts as confirmed, in the future while the other side can still report a problem |
| `disputed_by` | varchar | `owner` or `sitter`, `null` if there was no problem |
| `disputed_at` | datetime | |
| `dispute_reason` | text | |
| `created_at`, `updated_at` | datetime | |

### stays\_bookedpet
| Column | Type | Notes |
|---|---|---|
| `id` | integer | primary key |
| `sitting_request_id` | FK → sitting request | |
| `pet_id` | FK → pet | `null` if the pet was deleted |
| `name`, `species` | varchar | saved when the request was sent |
| unique together | — | `(sitting_request, pet)` |

### stays\_checkin
| Column | Type | Notes |
|---|---|---|
| `id` | integer | primary key |
| `sitting_request_id` | FK → sitting request | |
| `day` | date | the day in Egypt when it was sent |
| `photo` | varchar | file path, in the private folder |
| `note` | text | optional |
| `created_at` | datetime | auto-set on create |

### notifications\_notification
| Column | Type | Notes |
|---|---|---|
| `id` | integer | primary key |
| `user_id` | FK → user | who receives it |
| `kind` | varchar | what happened, see the [list](#notifications-1) |
| `actor_id` | FK → user | who did it, `null` for an admin or a deleted account |
| `sitting_request_id` | FK → sitting request | |
| `read_at` | datetime | `null` until it's read |
| `created_at` | datetime | auto-set on create |

---

## Getting Started

### Run with Docker

The easiest way to run everything, it only needs Docker:

```bash
cp .env.example .env
# Edit .env with your secret key and database password
docker compose up --build
```

The website is now on `http://localhost:5180`, and the API on `http://localhost:8000`. If a port is already used, pick another one with `WEBSITE_PORT=5181` or `BACKEND_PORT=8001` before the command.

After changing the code, run the same command again. To see the changes in the website while you write them, stop its container with `docker compose stop website` and [run it with Vite](#run-the-website).

The database and the uploaded files are kept in volumes. Use `docker compose down` to stop the app, or `docker compose down -v` to delete its data too.

To run it without Docker, follow the steps below.

### Prerequisites

- Python 3.10+
- PostgreSQL 15+
- Redis

### Setup

```bash
# 1. Clone the repo
git clone https://github.com/Eldax23/Elkroup.git
cd Elkroup

# 2. Create and activate a virtual environment
python -m venv venv
source venv/bin/activate       # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Set up environment variables
cp .env.example .env
# Edit .env with your secret key and database password

# 5. Create the database and its user (use the same password as .env)
# CREATEDB lets the tests create their own database
sudo -u postgres psql -c "CREATE USER elkroup WITH CREATEDB PASSWORD 'your-database-password-here'"
sudo -u postgres createdb -O elkroup elkroup

# 6. Run migrations
python manage.py migrate

# 7. Create a superuser (optional)
python manage.py createsuperuser

# 8. Start Redis
redis-server

# 9. Start the server
DJANGO_SETTINGS_MODULE=config.settings daphne -p 8000 config.asgi:application
```

### Run the Website

It already runs [with Docker](#run-with-docker). This is for working on it, the page updates when a file is saved. It needs Node.js 22.22+.

```bash
cd frontend
npm install
npm run dev
```

It opens on `http://localhost:5180` and passes the API calls to the backend on `http://localhost:8000`, so start the backend first. If yours is somewhere else, use `BACKEND_URL=http://localhost:8001 npm run dev`.

The home page and the accounts are ready, the rest is in the [website roadmap](docs/website.md).

### Environment Variables

Create a `.env` file in the project root:

```env
SECRET_KEY=your-secret-key-here
DEBUG=True
FRONTEND_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
POSTGRES_DB=elkroup
POSTGRES_USER=elkroup
POSTGRES_PASSWORD=your-database-password-here
```

`FRONTEND_ORIGINS` is a comma separated list of the other websites that are allowed to call the API from a browser. Our own website doesn't need it. If the database isn't on this machine's default port, also set `POSTGRES_HOST` and `POSTGRES_PORT`.

Emails are printed in the terminal (or in `docker compose logs backend`) instead of being sent. With Docker their links open the website. Without it they open simple pages in the backend, unless you set `FRONTEND_URL=http://localhost:5180`. Its `/verify-email` page sends `uid` and `token` to `/api/auth/verify-email/`, and its `/reset-password` page sends them with the new `password` to `/api/auth/password-reset/confirm/`. The emails about the stays open `/requests/:id`. If the server is behind a proxy, set `NUM_PROXIES` to how many there are (it's already 1 with Docker, because of the website), so the login limits see the real address of each user.

To send real emails, set the `EMAIL_*` variables from `.env.example`.

### Running the Tests

```bash
python manage.py test apps.users apps.posts apps.chat apps.pets apps.sitters apps.stays apps.notifications

# or inside Docker
docker compose exec backend python manage.py test apps.users apps.posts apps.chat apps.pets apps.sitters apps.stays apps.notifications
```

The website has its own tests:

```bash
cd frontend
npm test
npm run lint
```

---

## Testing Live Chat

A minimal Django template is included to test WebSocket chat without any frontend setup.

```
http://127.0.0.1:8000/chat-test/
```

Open the page in two browser tabs, log in as different users, and chat in real time.

---

## API Reference

The easiest way to try the API is the Swagger page, it lists every endpoint and can send real requests:

```
http://127.0.0.1:8000/api/docs/
```

Login with `POST /api/auth/login/`, copy the `access` token, then press **Authorize** and paste it.

Two access levels are used across all endpoints:

- `PUBLIC` — no token needed, open to anyone
- `PRIVATE` — must include `Authorization: Bearer <access_token>` in the request header

---

### Auth

| Method | Endpoint | Access | Description |
|---|---|---|---|
| `POST` | `/api/auth/register/` | `PUBLIC` | Create a new account |
| `POST` | `/api/auth/login/` | `PUBLIC` | Login, returns access + refresh tokens — at most 10 failed attempts an hour for the same account |
| `POST` | `/api/auth/refresh/` | `PUBLIC` | Exchange a refresh token for a new access token |
| `POST` | `/api/auth/logout/` | `PRIVATE` | Invalidate the refresh token |
| `POST` | `/api/auth/verify-email/` | `PUBLIC` | Verify your email — body: `{ "uid": "...", "token": "..." }` from the link |
| `POST` | `/api/auth/verify-email/resend/` | `PRIVATE` | Send a new link, at most 3 times an hour |
| `POST` | `/api/auth/password-reset/` | `PUBLIC` | Send a link to choose a new password — body: `{ "email": "..." }`, at most 3 times an hour |
| `POST` | `/api/auth/password-reset/confirm/` | `PUBLIC` | Choose a new password — body: `{ "uid": "...", "token": "...", "password": "..." }` with the values from the link |

---

### Users

| Method | Endpoint | Access | Description |
|---|---|---|---|
| `GET` | `/api/users/?search=` | `PRIVATE` | Search for users by username (first 20 matches) |
| `GET` | `/api/users/myprofile/` | `PRIVATE` | Get your own profile |
| `PATCH` | `/api/users/myprofile/` | `PRIVATE` | Update your `bio`, `profile_pic`, or `username` |
| `GET` | `/api/users/:username/` | `PRIVATE` | View any user's public profile |
| `POST` | `/api/users/:username/follow/` | `PRIVATE` | Follow or unfollow a user (toggles) |
| `GET` | `/api/users/:username/followers/` | `PRIVATE` | List a user's followers |
| `GET` | `/api/users/:username/following/` | `PRIVATE` | List who a user is following |
| `GET` | `/api/users/:username/posts/` | `PRIVATE` | List all posts by a user |

---

### Posts

| Method | Endpoint | Access | Description |
|---|---|---|---|
| `GET` | `/api/feed/` | `PRIVATE` | Paginated feed from users you follow |
| `GET` | `/api/discover/` | `PRIVATE` | Paginated feed of all posts |
| `POST` | `/api/posts/` | `PRIVATE` | Create a post — `content` + optional `image` file and `pet_id` (one of your pets) |
| `GET` | `/api/posts/:id/` | `PRIVATE` | Get a single post by id |
| `PATCH` | `/api/posts/:id/` | `PRIVATE` | Edit your post |
| `DELETE` | `/api/posts/:id/` | `PRIVATE` | Delete your post |
| `POST` | `/api/posts/:id/like/` | `PRIVATE` | Like or unlike a post (toggles) |
| `GET` | `/api/posts/:id/comments/` | `PRIVATE` | List comments with their replies |
| `POST` | `/api/posts/:id/comments/` | `PRIVATE` | Add a comment — include `parent` id for a reply |
| `PATCH` | `/api/comments/:id/` | `PRIVATE` | Edit your comment |
| `DELETE` | `/api/comments/:id/` | `PRIVATE` | Delete your comment |

---

### Pets

| Method | Endpoint | Access | Description |
|---|---|---|---|
| `GET` | `/api/pets/` | `PRIVATE` | List your own pets |
| `POST` | `/api/pets/` | `PRIVATE` | Add a pet — `name` and `species` are required |
| `GET` | `/api/pets/:id/` | `PRIVATE` | Get a pet with its photos and owner history |
| `PATCH` | `/api/pets/:id/` | `PRIVATE` | Edit your pet |
| `DELETE` | `/api/pets/:id/` | `PRIVATE` | Delete your pet and its photos — not while it has an active sitting request |
| `GET` | `/api/pets/:id/posts/` | `PRIVATE` | List all posts about a pet |
| `GET` | `/api/users/:username/pets/` | `PRIVATE` | List a user's pets |
| `POST` | `/api/pets/:id/photos/` | `PRIVATE` | Add a photo to your pet — `image` file (JPEG, PNG or WebP, up to 10 MB) |
| `DELETE` | `/api/pets/:id/photos/:photo_id/` | `PRIVATE` | Delete a photo of your pet |
| `GET` | `/api/pets/:id/care-sheet/` | `PRIVATE` | Get the care sheet of your pet, or of a pet you accepted to sit |
| `PATCH` | `/api/pets/:id/care-sheet/` | `PRIVATE` | Edit the care sheet of your pet |

---

### Sitters

| Method | Endpoint | Access | Description |
|---|---|---|---|
| `GET` | `/api/sitters/?governorate=&species=&max_price=` | `PRIVATE` | List the available sitters, all filters are optional |
| `GET` | `/api/sitters/me/` | `PRIVATE` | Get your own sitter profile |
| `PUT` | `/api/sitters/me/` | `PRIVATE` | Become a sitter or update your profile — `governorate`, `home_type`, `accepts` and `nightly_price` are required |
| `PATCH` | `/api/sitters/me/` | `PRIVATE` | Edit some fields of your sitter profile |
| `DELETE` | `/api/sitters/me/` | `PRIVATE` | Stop being a sitter |
| `GET` | `/api/users/:username/sitter/` | `PRIVATE` | Get the sitter profile of a user |

---

### Sitting Requests

| Method | Endpoint | Access | Description |
|---|---|---|---|
| `GET` | `/api/sitting-requests/?role=&status=` | `PRIVATE` | List the requests you sent or received — `role` is `owner` or `sitter`, both filters are optional |
| `POST` | `/api/sitting-requests/` | `PRIVATE` | Ask a sitter — body: `{ "sitter": "sara" , "pets": [1] , "start_date": "2027-01-10" , "end_date": "2027-01-13" , "message": "" }` |
| `GET` | `/api/sitting-requests/:id/` | `PRIVATE` | Get a request you sent or received |
| `POST` | `/api/sitting-requests/:id/accept/` | `PRIVATE` | Accept a request you received |
| `POST` | `/api/sitting-requests/:id/decline/` | `PRIVATE` | Decline a request you received |
| `POST` | `/api/sitting-requests/:id/cancel/` | `PRIVATE` | Cancel a request you sent, or one you accepted |
| `POST` | `/api/sitting-requests/:id/handover/confirm/` | `PRIVATE` | Confirm that the pets were handed over, from the start date |
| `POST` | `/api/sitting-requests/:id/handover/reject/` | `PRIVATE` | Say that the handover didn't happen, before both sides confirm it or 24 hours pass |
| `POST` | `/api/sitting-requests/:id/return/confirm/` | `PRIVATE` | Confirm that the pets are back home, the stay is over after both sides do it or 48 hours pass |
| `POST` | `/api/sitting-requests/:id/dispute/` | `PRIVATE` | Report a problem in a stay — body: `{ "reason": "..." }` |
| `GET` | `/api/sitting-requests/:id/check-ins/` | `PRIVATE` | Paginated check-ins of a stay, newest first, with the `missed_days` |
| `POST` | `/api/sitting-requests/:id/check-ins/` | `PRIVATE` | Send a check-in as the sitter — `photo` file (JPEG, PNG or WebP, up to 10 MB) and an optional `note`, at most 10 a day |
| `GET` | `/api/sitting-requests/:id/check-ins/:check_in_id/photo/` | `PRIVATE` | Get the photo of a check-in |

Each user can send at most 30 requests an hour, and do 60 actions an hour in all the stays together (accepting, declining, cancelling, confirming, rejecting and reporting). The refused ones are counted too.

---

### Notifications

| Method | Endpoint | Access | Description |
|---|---|---|---|
| `GET` | `/api/notifications/` | `PRIVATE` | Your notifications, newest first, with the `unread_count` |
| `POST` | `/api/notifications/read/` | `PRIVATE` | Mark some as read — body: `{ "ids": [1, 2] }`, or leave it empty to mark all of them |

| `kind` | What happened |
|---|---|
| `request_received` | An owner asked you to take their pets |
| `request_accepted`, `request_declined` | The sitter answered your request |
| `request_cancelled` | The other side cancelled, or deleted their account |
| `handover_confirmed`, `handover_rejected` | The other side answered about the handover |
| `check_in_sent` | The sitter sent a check-in |
| `return_confirmed` | The other side confirmed that the pets are back |
| `problem_reported` | The other side reported a problem, or deleted their account during the stay |
| `problem_closed` | An admin closed the problem |

The requests and the problems are also sent by email. One user can cause at most 10 emails an hour for another, and the reported problems are counted alone. The rest are only in the list.

---

### Chat

| Method | Endpoint | Access | Description |
|---|---|---|---|
| `GET` | `/api/rooms/` | `PRIVATE` | List all rooms you're part of, with the last message of each one |
| `POST` | `/api/rooms/dm/` | `PRIVATE` | Start or retrieve a DM — body: `{ "username": "bob" }` |
| `POST` | `/api/rooms/group/` | `PRIVATE` | Create a Group — body: `{ "name": "the groupchat" , "members": ["alice" , "bob" , "james"] }` |
| `GET` | `/api/rooms/:id/messages/` | `PRIVATE` | Paginated message history for a room, newest first |

---

### WebSocket

Connect with your access token in the query string — no extra header needed:

```
ws://localhost:8000/ws/chat/:room_id/?token=<access_token>
```

**Client → Server:**

```json
{ "type": "message", "content": "hello!" }
{ "type": "typing",  "is_typing": true }
{ "type": "edit",    "message_id": 42, "new_message": "hello again!" }
{ "type": "delete",  "message_id": 42 }
```

**Server → Client:**

```json
{ "type": "message",  "id": 1, "content": "hello!", "sender": "alice", "created_at": "..." }
{ "type": "typing",   "user_id": 1, "username": "alice", "is_typing": true }
{ "type": "presence", "user_id": 1, "username": "alice", "online": true }
{ "type": "edit",     "message_id": 42, "new_message": "hello again!" }
{ "type": "delete",   "message_id": 42 }
{ "type": "error",    "detail": "You can only edit your own messages." }
```

For the live notifications, connect to:

```
ws://localhost:8000/ws/notifications/?token=<access_token>
```

It only sends new ones. After reconnecting, get the ones you missed from `/api/notifications/`:

```json
{ "type": "notification", "id": 57, "kind": "request_accepted", "actor": "sara", "sitting_request": 7, "read_at": null, "created_at": "..." }
```

Both connections are closed with the code `4001` when the token expires, the user gets banned or his password changes. Refresh the token and connect again, or login again if refreshing fails.
