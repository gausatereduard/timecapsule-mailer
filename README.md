# timecapsule-mailer

AWS Lambda function `timecapsule-dev-mailer` for [TimeCapsule](https://github.com/gausatereduard/timecapsule) (lab 7).

It reads `capsule.sealed` events from the SQS queue `timecapsule-dev-mail` (subscribed to the SNS topic `timecapsule-dev-events` with raw delivery), waits `MAIL_DELAY_SECONDS` like a slow SMTP server and writes a row to the `notifications` table in RDS PostgreSQL.

- **At-least-once delivery.** `INSERT ... ON CONFLICT (capsule_id, kind) DO NOTHING` on a unique index makes a repeated message a no-op: one notification per capsule.
- **Partial batch failures.** The handler returns `batchItemFailures`, so only failed messages go back to the queue; after `maxReceiveCount = 3` they move to `timecapsule-dev-mail-dlq`.
- **Network.** Runs in the private subnets with `timecapsule-dev-lambda-sg`; RDS accepts 5432 from that group. No internet access is needed: the Lambda service polls SQS.

## Configuration

| Variable | Meaning |
| --- | --- |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | RDS connection (TLS is always on) |
| `MAIL_DELAY_SECONDS` | Simulated SMTP delay, default 3 |

Runtime: Python 3.13, handler `lambda_function.handler`, timeout 30 s.

## Build

```bash
pip install --target package -r requirements.txt --platform manylinux2014_x86_64 --python-version 3.13 --only-binary=:all:
cp lambda_function.py package/ && (cd package && zip -r ../mailer.zip .)
aws lambda update-function-code --function-name timecapsule-dev-mailer --zip-file fileb://mailer.zip
```

`scramp` is pinned to 1.4.5: `pg8000` 1.31 calls `scramp.make_channel_binding`, removed in scramp 1.5.
