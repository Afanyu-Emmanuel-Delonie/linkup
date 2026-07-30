import hashlib
import secrets

from flask import current_app

from app.extensions import redis_client


def _otp_key(purpose: str, email: str) -> str:
    return f"otp:{purpose}:{email}"


def _attempts_key(purpose: str, email: str) -> str:
    return f"otp:{purpose}:{email}:attempts"


def _cooldown_key(purpose: str, email: str) -> str:
    return f"otp:{purpose}:{email}:cooldown"


def _hash_otp(otp: str) -> str:
    return hashlib.sha256(otp.encode()).hexdigest()


def is_on_cooldown(purpose: str, email: str) -> bool:
    return redis_client.exists(_cooldown_key(purpose, email)) == 1


def generate_and_store_otp(purpose: str, email: str) -> str:
    otp = f"{secrets.randbelow(1_000_000):06d}"
    ttl = current_app.config['OTP_EXPIRE_SECONDS']
    cooldown = current_app.config['OTP_RESEND_COOLDOWN_SECONDS']

    pipe = redis_client.pipeline()
    pipe.setex(_otp_key(purpose, email), ttl, _hash_otp(otp))
    pipe.delete(_attempts_key(purpose, email))
    pipe.setex(_cooldown_key(purpose, email), cooldown, "1")
    pipe.execute()

    return otp


# Atomic Lua script: increments attempts and returns (stored_hash, attempts) in one round-trip.
# This eliminates the race condition where parallel requests could bypass the attempt limit.
_VERIFY_LUA = """
local hash = redis.call('GET', KEYS[1])
if not hash then return {false, 0} end
local attempts = redis.call('INCR', KEYS[2])
if attempts == 1 then
  local ttl = redis.call('TTL', KEYS[1])
  if ttl > 0 then redis.call('EXPIRE', KEYS[2], ttl) end
end
return {hash, attempts}
"""


def verify_otp(purpose: str, email: str, submitted_otp: str) -> bool:
    max_attempts = current_app.config['OTP_MAX_ATTEMPTS']
    otp_key = _otp_key(purpose, email)
    attempts_key = _attempts_key(purpose, email)

    result = redis_client.eval(_VERIFY_LUA, 2, otp_key, attempts_key)
    if not result or not result[0]:
        return False

    stored_hash, attempts = result[0], result[1]

    if attempts > max_attempts:
        redis_client.delete(otp_key, attempts_key)
        return False

    if not secrets.compare_digest(stored_hash, _hash_otp(submitted_otp)):
        return False

    redis_client.delete(otp_key, attempts_key)
    return True


def clear_otp(purpose: str, email: str) -> None:
    redis_client.delete(_otp_key(purpose, email), _attempts_key(purpose, email))
