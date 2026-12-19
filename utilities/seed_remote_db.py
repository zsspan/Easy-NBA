"""
One-command script to migrate all players and stats from local SQLite
(instance/site.db) into a remote MySQL / TiDB Cloud database.

Usage:
    .\venv\Scripts\python.exe utilities\seed_remote_db.py "mysql+pymysql://USER:PASS@HOST:4000/DB"
or:
    $env:TARGET_DATABASE_URL = "mysql+pymysql://..."
    .\venv\Scripts\python.exe utilities\seed_remote_db.py
"""

from datetime import datetime, timezone
import os
import sqlite3
import sys

import certifi
from dotenv import load_dotenv
import pymysql
from sqlalchemy import create_engine, text

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

pymysql.install_as_MySQLdb()

from app.models.TableModels import (  # noqa: E402
    MasterPlayer,
    Player,
    PlayerInfo,
    PostSeason,
    RegularSeason,
    db,
)


def parse_dt(val):
    if not val:
        return datetime.now(timezone.utc)
    if isinstance(val, datetime):
        return val
    try:
        return datetime.fromisoformat(str(val).replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(timezone.utc)


def main():
    load_dotenv(override=True)
    target_uri = (
        sys.argv[1]
        if len(sys.argv) > 1
        else (os.getenv("TARGET_DATABASE_URL") or os.getenv("DATABASE_URL") or os.getenv("MYSQL_DB_URI"))
    )
    if not target_uri:
        print("Error: Provide the remote DB URI as an argument or set DATABASE_URL in .env.")
        sys.exit(1)

    if target_uri.startswith("mysql://"):
        target_uri = target_uri.replace("mysql://", "mysql+pymysql://", 1)

    connect_args = {}
    if "tidbcloud.com" in target_uri and "ssl_ca" not in target_uri:
        connect_args["ssl"] = {"ca": certifi.where()}

    sqlite_path = os.path.join(ROOT_DIR, "instance", "site.db")
    if not os.path.exists(sqlite_path):
        print(f"Error: Local SQLite DB not found at {sqlite_path}")
        sys.exit(1)

    print("Connecting to target database...")
    engine = create_engine(target_uri, pool_pre_ping=True, connect_args=connect_args)

    # Create schema tables on target DB
    db.metadata.create_all(engine)
    print("Schema ensured on target database.")

    src = sqlite3.connect(sqlite_path)
    src.row_factory = sqlite3.Row
    cur = src.cursor()

    players = cur.execute("SELECT id, name FROM player ORDER BY id").fetchall()
    reg_rows = cur.execute("SELECT * FROM regular_season ORDER BY id").fetchall()
    post_rows = cur.execute("SELECT * FROM post_season ORDER BY id").fetchall()
    info_rows = cur.execute("SELECT * FROM player_info ORDER BY id").fetchall()
    master_rows = cur.execute("SELECT * FROM master_table ORDER BY id").fetchall()
    src.close()

    with engine.begin() as conn:
        existing_names = {
            row[0] for row in conn.execute(text("SELECT name FROM player")).fetchall()
        }
        new_players = [p for p in players if p["name"] not in existing_names]

        if not new_players:
            print(f"Target DB already contains all {len(players)} players. Nothing to insert.")
            return

        print(f"Uploading {len(new_players)} new players (skipping {len(players) - len(new_players)} existing)...")

        # Map old SQLite player_id -> new remote player_id
        id_map = {}
        for p in new_players:
            res = conn.execute(
                Player.__table__.insert().values(name=p["name"])
            )
            id_map[p["id"]] = res.inserted_primary_key[0]

        reg_payload = [
            {
                "player_id": id_map[r["player_id"]],
                "season": r["season"],
                "team": r["team"],
                "pos": r["pos"],
                "games": r["games"],
                "points": r["points"],
                "rebounds": r["rebounds"],
                "assists": r["assists"],
                "steals": r["steals"],
                "blocks": r["blocks"],
                "minutes": r["minutes"],
                "fg_percentage": r["fg_percentage"],
                "three_point_percentage": r["three_point_percentage"],
                "ft_percentage": r["ft_percentage"],
                "turnovers": r["turnovers"],
            }
            for r in reg_rows
            if r["player_id"] in id_map
        ]
        if reg_payload:
            conn.execute(RegularSeason.__table__.insert(), reg_payload)

        post_payload = [
            {
                "player_id": id_map[r["player_id"]],
                "season": r["season"],
                "team": r["team"],
                "pos": r["pos"],
                "games": r["games"],
                "points": r["points"],
                "rebounds": r["rebounds"],
                "assists": r["assists"],
                "steals": r["steals"],
                "blocks": r["blocks"],
                "minutes": r["minutes"],
                "fg_percentage": r["fg_percentage"],
                "three_point_percentage": r["three_point_percentage"],
                "ft_percentage": r["ft_percentage"],
                "turnovers": r["turnovers"],
            }
            for r in post_rows
            if r["player_id"] in id_map
        ]
        if post_payload:
            conn.execute(PostSeason.__table__.insert(), post_payload)

        info_payload = [
            {
                "player_id": id_map[r["player_id"]],
                "link": r["link"],
                "positions": r["positions"],
                "teams": r["teams"],
                "awards": r["awards"],
                "case_name": r["case_name"],
            }
            for r in info_rows
            if r["player_id"] in id_map
        ]
        if info_payload:
            conn.execute(PlayerInfo.__table__.insert(), info_payload)

        master_payload = [
            {
                "player_id": id_map[r["player_id"]],
                "games": r["games"],
                "pos": r["pos"],
                "points": r["points"],
                "rebounds": r["rebounds"],
                "assists": r["assists"],
                "steals": r["steals"],
                "blocks": r["blocks"],
                "turnovers": r["turnovers"],
                "minutes": r["minutes"],
                "fg_percentage": r["fg_percentage"],
                "three_point_percentage": r["three_point_percentage"],
                "free_throw_percentage": r["free_throw_percentage"],
                "updated_at": parse_dt(r["updated_at"]),
            }
            for r in master_rows
            if r["player_id"] in id_map
        ]
        if master_payload:
            conn.execute(MasterPlayer.__table__.insert(), master_payload)

    print(
        f"Done! Inserted {len(id_map)} players, {len(reg_payload)} regular season rows, "
        f"{len(post_payload)} playoff rows, {len(info_payload)} info rows, and {len(master_payload)} master rows."
    )


if __name__ == "__main__":
    main()
