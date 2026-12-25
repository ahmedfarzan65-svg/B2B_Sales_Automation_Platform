"""Portable local PostgreSQL: `python scripts/devdb.py start|stop|status`.

Creates two roles so row level security is real in development:
  pf_owner  owns the schema and runs migrations (no BYPASSRLS)
  pf_app    runtime role used by the API and workers (no ownership, no BYPASSRLS)
"""
import os
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BIN = ROOT / "infra/pg/node_modules/@embedded-postgres/windows-x64/native/bin"
DATA = ROOT / "infra/pg/data"
ENV = ROOT / ".env"
PORT = "54329"


def run(*args, **kw):
    return subprocess.run([str(a) for a in args], **kw)


def read_env():
    out = {}
    if ENV.exists():
        for line in ENV.read_text().splitlines():
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                out[k] = v
    return out


def ensure_env():
    env = read_env()
    if "DB_SUPER_PASSWORD" not in env:
        import base64
        env = {
            "DB_SUPER_PASSWORD": secrets.token_hex(16),
            "DB_OWNER_PASSWORD": secrets.token_hex(16),
            "DB_APP_PASSWORD": secrets.token_hex(16),
            "DJANGO_SECRET_KEY": secrets.token_urlsafe(50),
            "ENCRYPTION_KEY": base64.b64encode(secrets.token_bytes(32)).decode(),
            "DJANGO_DEBUG": "1",
        }
        env["DATABASE_URL"] = f"postgresql://pf_app:{env['DB_APP_PASSWORD']}@127.0.0.1:{PORT}/prospectflow"
        env["MIGRATION_DATABASE_URL"] = f"postgresql://pf_owner:{env['DB_OWNER_PASSWORD']}@127.0.0.1:{PORT}/prospectflow"
        ENV.write_text("".join(f"{k}={v}\n" for k, v in env.items()))
    return env


def init():
    env = ensure_env()
    if (DATA / "PG_VERSION").exists():
        return
    pw = ROOT / "infra/pg/.pw"
    pw.write_text(env["DB_SUPER_PASSWORD"])
    try:
        run(BIN / "initdb.exe", "-D", DATA, "-U", "postgres", "--pwfile", pw, "-A", "scram-sha-256",
            "-E", "UTF8", "--locale=C", check=True)
    finally:
        pw.unlink()


def running():
    return run(BIN / "pg_ctl.exe", "-D", DATA, "status", capture_output=True).returncode == 0


def start():
    init()
    if not running():
        (ROOT / "logs").mkdir(exist_ok=True)
        # DEVNULL: the server must not inherit our pipes, or the caller never sees EOF.
        run(BIN / "pg_ctl.exe", "-D", DATA, "-l", ROOT / "logs/postgres.log", "-o", f"-p {PORT} -h 127.0.0.1",
            "-w", "start", check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL)
    bootstrap()
    print(f"PostgreSQL ready on 127.0.0.1:{PORT}")


def bootstrap():
    import psycopg
    from psycopg import sql
    env = read_env()
    with psycopg.connect(host="127.0.0.1", port=PORT, user="postgres", dbname="postgres",
                         password=env["DB_SUPER_PASSWORD"], autocommit=True) as c:
        for role, key, extra in (("pf_owner", "DB_OWNER_PASSWORD", "CREATEDB"), ("pf_app", "DB_APP_PASSWORD", "")):
            if not c.execute("select 1 from pg_roles where rolname=%s", [role]).fetchone():
                c.execute(sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOBYPASSRLS " + extra + " PASSWORD {}").format(
                    sql.Identifier(role), sql.Literal(env[key])))
        if not c.execute("select 1 from pg_database where datname='prospectflow'").fetchone():
            c.execute("CREATE DATABASE prospectflow OWNER pf_owner")


def stop():
    if running():
        run(BIN / "pg_ctl.exe", "-D", DATA, "-m", "fast", "stop", check=True)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "start"
    {"start": start, "stop": stop, "init": init,
     "status": lambda: print("running" if running() else "stopped")}[cmd]()
