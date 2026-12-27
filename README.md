# zpc-ai

AI services for Zameen Pe Charcha. The first use case tells nearby agents and builders about new SELL, BUY, RENT, and INVEST posts.

## Flow

1. A member publishes a post. post-service saves it and sends `POST_CREATED` on Kafka `post-events`. The UI can also call `POST /api/v1/posts` with the signed-in member JWT.
2. Posts that are not public, not published, anonymous, auto-generated, or written by an `AGENT` / `BUILDER` are skipped. Only `USER` posts start this flow.
3. The AI reads the post and decides the category: `SELL`, `BUY`, `RENT`, `INVEST`, or none. Posts with no category are ignored.
4. The place is found from the post text or its location (locality and city).
5. Agents and builders are read from `"user".users` (role `AGENT` / `BUILDER`) with their city and coordinates from `api_gateway.locations`. Everyone in the same city or within `MATCHING_RADIUS_KM` is picked, nearest first, up to `MATCHING_MAX_RECIPIENTS` (default 50). The author is never notified, and nobody gets more than `MATCHING_DAILY_LEAD_LIMIT` posts a day.
6. One mail is drafted for the post. It is emailed to each recipient with a verified email, and a push event goes to every recipient on Kafka `user-events`. Phone numbers, emails, and flat numbers are removed from the mail. Logs show skip reasons, match counts, and the SMTP failure reason when mail does not send.
7. One row is saved in `zpc_ai.post_notification_history`.

## Table

`zpc_ai.post_notification_history` — one row per SELL / BUY / RENT / INVEST post.

| Column | Meaning |
| --- | --- |
| `post_id` | The post (unique, so a post is processed once) |
| `user_id` | Who posted it |
| `post_title`, `post_message` | The post as written |
| `category` | `SELL`, `BUY`, `RENT`, or `INVEST` |
| `city`, `locality`, `summary` | What the AI understood |
| `email_subject`, `email_body`, `push_message` | The drafted mail and push text |
| `recipient_count`, `emails_sent` | How many were notified, how many mails went out |
| `recipient_emails` | Every recipient email |
| `recipients` | JSON list: user_id, role, name, email, distance_km, email_sent, push_sent |
| `status` | `NOTIFIED`, or `NO_MATCH` with `reason` |
| `created_at` | When it ran |

## Run

```
cd zpc-ai
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --port 8095
```

Tests: `pytest`

## HTTP

| Method | Path | Auth |
| --- | --- | --- |
| POST | `/api/v1/posts` | Member `Authorization: Bearer`. Process a post the signed-in `USER` just created. The browser sends the current login JWT. |
| POST | `/api/v1/internal/posts` | Optional. Enabled only when `INTERNAL_SERVICE_TOKEN` is set. |
| GET | `/api/v1/admin/post-notifications?limit=50` | Optional. Enabled only when `ZPC_AI_ADMIN_TOKEN` is set. |
| GET | `/api/v1/admin/post-notifications/{post_id}` | Optional. Enabled only when `ZPC_AI_ADMIN_TOKEN` is set. |

## Settings

`MATCHING_ENABLED`, `MATCHING_MAX_RECIPIENTS` (50), `MATCHING_RADIUS_KM` (25), `MATCHING_DAILY_LEAD_LIMIT` (15), `NOTIFY_VERIFIED_EMAIL_ONLY` (true). SMTP uses the same `SMTP_*` and `FROM_EMAIL` values as `auth_service`. Kafka is off until `KAFKA_ENABLED=true`. Production Kafka uses the same `SASL_SSL` variables as the other ZPC services. Set `ZPC_AI_ENV=production` before deploy. `ZPC_AI_ADMIN_TOKEN` and `INTERNAL_SERVICE_TOKEN` are optional and unused by Kafka matching or agent/builder mail.

```
docker build -t zpc-ai .
docker run --env-file .env -p 8095:8095 zpc-ai
```

## LLM

With `ZPC_AI_LLM_API_KEY` or `OPENAI_API_KEY` set, the category is read by `ZPC_AI_LLM_MODEL` (default `gpt-4o-mini`) using `app/prompts/post_category.txt`. Without a key, a rule-based reader handles English, Hindi, and Hinglish.
