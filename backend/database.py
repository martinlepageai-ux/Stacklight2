import os
from pathlib import Path
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

mongo_url = os.environ["MONGO_URL"]
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ["DB_NAME"]]


async def ensure_indexes():
    await db.users.create_index("email", unique=True)
    await db.users.create_index("user_id", unique=True)
    await db.user_sessions.create_index("session_token")
    await db.user_sessions.create_index("expires_at", expireAfterSeconds=0)
    await db.login_attempts.create_index("identifier")
    await db.rate_limits.create_index("updated_at", expireAfterSeconds=3600)
    await db.password_reset_tokens.create_index("token", unique=True)
    await db.password_reset_tokens.create_index("expires_at", expireAfterSeconds=0)
    await db.tools.create_index("org_id")
    await db.vendors.create_index("org_id")
    await db.incidents.create_index("org_id")
    await db.reviews.create_index("org_id")
    await db.events.create_index("tool_id")
    await db.notifications.create_index("org_id")
    await db.invites.create_index("token")
    # Blackboard (if.blackboard) module
    await db.bb_tasks.create_index("org_id")
    await db.bb_tasks.create_index([("org_id", 1), ("task_id", 1)], unique=True)
    await db.bb_events.create_index([("org_id", 1), ("task_id", 1)])
    await db.bb_sessions.create_index("org_id")
    await db.bb_api_keys.create_index("key_hash")
    await db.bb_counters.create_index("org_id", unique=True)
    await db.bb_access_log.create_index([("org_id", 1), ("task_id", 1)])
    await db.bb_idempotency.create_index([("org_id", 1), ("key", 1)], unique=True)
