"""timecapsule-dev-mailer: sends the "capsule sealed" email (simulated) for each SQS message.

The web server publishes capsule.sealed to SNS and answers at once; this function does the
slow part: waits MAIL_DELAY_SECONDS like a slow SMTP server and writes a row to
notifications. SQS delivers at least once, so the INSERT is idempotent: the unique index on
(capsule_id, kind) plus ON CONFLICT DO NOTHING turns a repeated message into a no-op.
"""
import json
import os
import ssl
import time

import pg8000.native

_conn = None


def connect():
    """One connection per execution environment, reused by later invocations."""
    global _conn
    if _conn is None:
        tls = ssl.create_default_context()
        tls.check_hostname = False  # RDS endpoint is reached by name, CA bundle not shipped
        tls.verify_mode = ssl.CERT_NONE
        _conn = pg8000.native.Connection(
            user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
            host=os.environ["DB_HOST"], port=int(os.environ.get("DB_PORT", "5432")),
            database=os.environ["DB_NAME"], ssl_context=tls, timeout=10,
        )
    return _conn


def handle(event):
    if event.get("type") != "capsule.sealed":
        print(f"skip: unknown event type {event.get('type')!r}")
        return False
    time.sleep(int(os.environ.get("MAIL_DELAY_SECONDS", "3")))
    rows = connect().run(
        """INSERT INTO notifications (capsule_id, user_id, recipient, message, kind)
           VALUES (:capsule_id, :user_id, :recipient, :message, 'sealed')
           ON CONFLICT (capsule_id, kind) DO NOTHING
           RETURNING id""",
        capsule_id=event["capsule_id"], user_id=event["user_id"],
        recipient=event["recipient"],
        message=f'Capsule "{event["title"]}" was sealed for you until {event["open_at"]}.',
    )
    print(f'capsule {event["capsule_id"]} event {event["event_id"]}: '
          + ("notification created" if rows else "duplicate, already notified"))
    return bool(rows)


def handler(event, context):
    """SQS batch: report only failed messages so the rest of the batch is not retried."""
    global _conn
    failures = []
    for record in event["Records"]:
        try:
            handle(json.loads(record["body"]))
        except Exception as exc:  # noqa: BLE001 - any error must return the message to the queue
            print(f'ERROR message {record["messageId"]}: {type(exc).__name__}: {exc}')
            failures.append({"itemIdentifier": record["messageId"]})
            _conn = None  # reconnect next time (wrong password, restarted database, ...)
    return {"batchItemFailures": failures}
