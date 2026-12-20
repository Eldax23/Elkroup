# ✦ Rifq

[![CI](https://github.com/Eldax23/Rifq/actions/workflows/ci.yml/badge.svg)](https://github.com/Eldax23/Rifq/actions/workflows/ci.yml)

**A trusted place to find someone to care for your pet while you're away, or a new home for a pet that needs one.** Built for Egypt.

The name comes from *rifq* (رفق), the Arabic word for gentleness, as in *al-rifq bil-hayawan* (الرفق بالحيوان), kindness to animals.

## Why

Pet boarding is expensive, so many owners ask for help or give pets away through Facebook groups, where they know very little about the person on the other side. The hardest question is always the same: **can I trust this person with my pet?**

Rifq is built around that question. Owners can pay a sitter for less than a shelter, adoption is free, and both start with knowing who you're dealing with.

## Status

The project is in progress. This repository has the backend API, the web app comes later.

| Part | Status |
|---|---|
| Accounts, profiles and follows | ✅ Done |
| Pet profiles, photos, owner history and care sheets | ✅ Done |
| Posts about pets, likes and comments | ✅ Done |
| Real-time chat | ✅ Done |
| Trust profiles: verified email, home and experience, vouches from other users | 🔜 Next |
| Paid sitting: requests, bookings, and payments held until the pet is back | Planned |
| During a stay: handover confirmation and daily photo check-ins | Planned |
| Reviews and reports | Planned |
| Free adoption with follow-ups after the pet moves in | Planned |
| Searching for sitters and pets nearby | Planned |

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python, Django, Django REST Framework |
| Real-time | Django Channels, Daphne (ASGI) |
| Auth | JWT via `djangorestframework-simplejwt` |
| Database | PostgreSQL |
| Pub-sub | Redis |
| Running and testing | Docker Compose, GitHub Actions |
| Chat UI (dev only) | Django template for testing live chat |

---

## Features

### Pets
- Pet profiles with species, age, health and who they get along with
- Up to 10 photos for each pet
- Owner history that stays with the pet
- Private care sheet (food, medicine, vet and emergency contact), only visible to the owner
- Posts about each pet in one place

### Privacy and Safety
- The location saved by the phone is removed from every uploaded photo, because it's usually the owner's home
- Replaced and deleted photos are removed from the server, so old links stop working
- Emails are only visible to their owner
- Requests sent twice at the same time don't create duplicates

### Community
- Posts with text, an optional image, and an optional tag for one of your pets
- Personal feed of the users you follow, and a discover page with all the posts
- Likes, and comments with one level of replies
- User profiles, follows, and search by username

### Real-time Chat
- DMs and group chats
- Typing indicators and online presence
- Edit and delete your own messages
- Full message history with cursor pagination

### Accounts
- Register and login with email + password
- JWT access/refresh tokens, blacklisted on logout

---

## Project Structure

```
.
├── config/
│   ├── settings.py
│   ├── urls.py
│   └── asgi.py
├── apps/
│   ├── pets/        # pet profiles, photos, owner history, care sheets
│   ├── users/       # auth, profiles, follow graph
│   ├── posts/       # posts, likes, comments, feed
│   └── chat/        # rooms, messages, WS consumers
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

---

## Getting Started

### Run with Docker

The easiest way to run the backend, it only needs Docker:

```bash
cp .env.example .env
# Edit .env with your secret key and database password
docker compose up --build
```

The API is now on `http://127.0.0.1:8000`. If the port is already used, pick another one with `BACKEND_PORT=8001 docker compose up`.

The database and the uploaded files are kept in volumes. Use `docker compose down` to stop the app, or `docker compose down -v` to delete its data too.

To run it without Docker, follow the steps below.

### Prerequisites

- Python 3.10+
- PostgreSQL 15+
- Redis

### Setup

```bash
# 1. Clone the repo
git clone https://github.com/Eldax23/Rifq.git
cd Rifq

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
sudo -u postgres psql -c "CREATE USER rifq WITH CREATEDB PASSWORD 'your-database-password-here'"
sudo -u postgres createdb -O rifq rifq

# 6. Run migrations
python manage.py migrate

# 7. Create a superuser (optional)
python manage.py createsuperuser

# 8. Start Redis
redis-server

# 9. Start the server
DJANGO_SETTINGS_MODULE=config.settings daphne -p 8000 config.asgi:application
```

### Environment Variables

Create a `.env` file in the project root:

```env
SECRET_KEY=your-secret-key-here
DEBUG=True
FRONTEND_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
POSTGRES_DB=rifq
POSTGRES_USER=rifq
POSTGRES_PASSWORD=your-database-password-here
```

`FRONTEND_ORIGINS` is a comma separated list of the frontend urls that are allowed to call the API. If the database isn't on this machine's default port, also set `POSTGRES_HOST` and `POSTGRES_PORT`.

### Running the Tests

```bash
python manage.py test apps.users apps.posts apps.chat apps.pets

# or inside Docker
docker compose exec backend python manage.py test apps.users apps.posts apps.chat apps.pets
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

Two access levels are used across all endpoints:

- `PUBLIC` — no token needed, open to anyone
- `PRIVATE` — must include `Authorization: Bearer <access_token>` in the request header

---

### Auth

| Method | Endpoint | Access | Description |
|---|---|---|---|
| `POST` | `/api/auth/register/` | `PUBLIC` | Create a new account |
| `POST` | `/api/auth/login/` | `PUBLIC` | Login, returns access + refresh tokens |
| `POST` | `/api/auth/refresh/` | `PUBLIC` | Exchange a refresh token for a new access token |
| `POST` | `/api/auth/logout/` | `PRIVATE` | Invalidate the refresh token |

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
| `DELETE` | `/api/pets/:id/` | `PRIVATE` | Delete your pet and its photos |
| `GET` | `/api/pets/:id/posts/` | `PRIVATE` | List all posts about a pet |
| `GET` | `/api/users/:username/pets/` | `PRIVATE` | List a user's pets |
| `POST` | `/api/pets/:id/photos/` | `PRIVATE` | Add a photo to your pet — `image` file (JPEG, PNG or WebP, up to 10 MB) |
| `DELETE` | `/api/pets/:id/photos/:photo_id/` | `PRIVATE` | Delete a photo of your pet |
| `GET` | `/api/pets/:id/care-sheet/` | `PRIVATE` | Get the care sheet of your pet |
| `PATCH` | `/api/pets/:id/care-sheet/` | `PRIVATE` | Edit the care sheet of your pet |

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
