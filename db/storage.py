"""
HajezNet - SQLite Database Storage & Repository
Provides thread-safe persistence for:
- Historical usage per SSID and App
- App firewall & speed limit rules
- Network hotspot profiles
- Settings & system backups
"""

from contextlib import contextmanager
from typing import Iterator
import sqlite3
import os
import sys
import json
import logging
from datetime import datetime, date
from typing import Dict, List, Optional, Tuple, Any

logger = logging.getLogger("HajezNet.Storage")


def _default_db_dir() -> str:
    if sys.platform == "win32":
        return os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "HajezNet")
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Application Support", "HajezNet")
    xdg_data = os.environ.get("XDG_DATA_HOME", os.path.join(os.path.expanduser("~"), ".local", "share"))
    return os.path.join(xdg_data, "HajezNet")


DEFAULT_DB_DIR = _default_db_dir()
DEFAULT_DB_PATH = os.path.join(DEFAULT_DB_DIR, "hajeznet.db")


class Storage:
    _instance = None

    def __init__(self, db_path: str = DEFAULT_DB_PATH):
        self.db_path = db_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_db()

    @classmethod
    def get_instance(cls, db_path: str = DEFAULT_DB_PATH) -> "Storage":
        if cls._instance is None:
            cls._instance = Storage(db_path)
        return cls._instance

    @contextmanager
    def _get_connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=FULL;")
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_db(self):
        """Create tables and indexes if they do not exist."""
        with self._get_connection() as conn:
            cursor = conn.cursor()

            # 1. Traffic History
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS traffic_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                hour INTEGER NOT NULL,
                ssid TEXT NOT NULL,
                exe_path TEXT NOT NULL,
                app_name TEXT NOT NULL,
                bytes_downloaded INTEGER DEFAULT 0,
                bytes_uploaded INTEGER DEFAULT 0
            );
            """)
            cursor.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_traffic_unique 
            ON traffic_history (date, hour, ssid, exe_path);
            """)
            cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_traffic_date ON traffic_history (date);
            """)

            # 2. App Rules
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS app_rules (
                exe_path TEXT PRIMARY KEY,
                app_name TEXT NOT NULL,
                block_mode INTEGER DEFAULT 0, -- 0: None, 1: Outbound, 2: Inbound, 3: Both
                dl_limit_kbps INTEGER DEFAULT 0, -- 0: Unlimited
                ul_limit_kbps INTEGER DEFAULT 0, -- 0: Unlimited
                is_whitelisted INTEGER DEFAULT 0, -- 1: Allowed during Whitelist/Hotspot mode
                temporary_until TEXT DEFAULT NULL,
                last_seen TEXT
            );
            """)

            # 3. Network Profiles
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS network_profiles (
                ssid TEXT PRIMARY KEY,
                is_hotspot INTEGER DEFAULT 0,
                auto_limit_dl_kbps INTEGER DEFAULT 0,
                auto_limit_ul_kbps INTEGER DEFAULT 0,
                daily_cap_mb INTEGER DEFAULT 0,
                monthly_cap_mb INTEGER DEFAULT 0,
                notes TEXT DEFAULT ''
            );
            """)

            # 4. App Settings
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );
            """)

            # 5. System State Backup
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS system_backups (
                component TEXT PRIMARY KEY,
                backup_data TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """)

            conn.commit()
            conn.execute("""CREATE TABLE IF NOT EXISTS firewall_events (
                id INTEGER PRIMARY KEY, at TEXT NOT NULL, name TEXT NOT NULL, path TEXT NOT NULL,
                source TEXT NOT NULL, network TEXT NOT NULL, action TEXT NOT NULL, direction TEXT NOT NULL
            )""")
            conn.execute("CREATE INDEX IF NOT EXISTS firewall_event_name ON firewall_events(name, id)")
            logger.info(f"Database initialized at {self.db_path}")

    # ==========================================
    # Traffic History & Recording
    # ==========================================

    def record_traffic_delta(self, records: List[Dict[str, Any]]):
        """
        Batch update/upsert traffic deltas.
        Each record: {'exe_path': str, 'app_name': str, 'ssid': str, 'bytes_dl': int, 'bytes_ul': int}
        """
        if not records:
            return

        now = datetime.now()
        date_str = now.strftime("%Y-%m-%d")
        hour = now.hour

        query = """
        INSERT INTO traffic_history (date, hour, ssid, exe_path, app_name, bytes_downloaded, bytes_uploaded)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(date, hour, ssid, exe_path) DO UPDATE SET
            bytes_downloaded = bytes_downloaded + excluded.bytes_downloaded,
            bytes_uploaded = bytes_uploaded + excluded.bytes_uploaded,
            app_name = excluded.app_name;
        """

        params = [
            (
                date_str,
                hour,
                r.get("ssid", "Default"),
                r["exe_path"].lower(),
                r.get("app_name", os.path.basename(r["exe_path"])),
                r.get("bytes_dl", 0),
                r.get("bytes_ul", 0)
            )
            for r in records if r.get("bytes_dl", 0) > 0 or r.get("bytes_ul", 0) > 0
        ]

        if not params:
            return

        with self._get_connection() as conn:
            conn.executemany(query, params)
            conn.commit()

    def get_today_app_traffic(self, exe_path: str) -> Tuple[int, int]:
        """Returns (today_dl_bytes, today_ul_bytes) for a specific app."""
        today = date.today().strftime("%Y-%m-%d")
        query = """
        SELECT SUM(bytes_downloaded) as dl, SUM(bytes_uploaded) as ul
        FROM traffic_history
        WHERE date = ? AND exe_path = ?;
        """
        with self._get_connection() as conn:
            cursor = conn.execute(query, (today, exe_path.lower()))
            row = cursor.fetchone()
            if row and row["dl"] is not None:
                return (row["dl"] or 0, row["ul"] or 0)
        return (0, 0)

    def get_all_today_traffic(self) -> Dict[str, Tuple[int, int]]:
        """Returns {exe_path: (dl_bytes, ul_bytes)} for today in a SINGLE batch query."""
        today = date.today().strftime("%Y-%m-%d")
        query = """
        SELECT exe_path, SUM(bytes_downloaded) as dl, SUM(bytes_uploaded) as ul
        FROM traffic_history
        WHERE date = ?
        GROUP BY exe_path;
        """
        with self._get_connection() as conn:
            cursor = conn.execute(query, (today,))
            return {row["exe_path"]: (row["dl"] or 0, row["ul"] or 0) for row in cursor.fetchall()}

    def get_today_total_traffic(self, ssid: Optional[str] = None) -> Tuple[int, int]:
        """Returns total (dl_bytes, ul_bytes) for today across all apps or for a specific SSID."""
        today = date.today().strftime("%Y-%m-%d")
        if ssid:
            query = """
            SELECT SUM(bytes_downloaded) as dl, SUM(bytes_uploaded) as ul
            FROM traffic_history
            WHERE date = ? AND ssid = ?;
            """
            params = (today, ssid)
        else:
            query = """
            SELECT SUM(bytes_downloaded) as dl, SUM(bytes_uploaded) as ul
            FROM traffic_history
            WHERE date = ?;
            """
            params = (today,)

        with self._get_connection() as conn:
            cursor = conn.execute(query, params)
            row = cursor.fetchone()
            if row and row["dl"] is not None:
                return (row["dl"] or 0, row["ul"] or 0)
        return (0, 0)

    def get_top_apps(self, days: int = 1, limit: int = 10, ssid: Optional[str] = None) -> List[Dict[str, Any]]:
        """Returns top bandwidth-consuming apps over the last N days."""
        query = """
        SELECT exe_path, app_name, 
               SUM(bytes_downloaded) as total_dl, 
               SUM(bytes_uploaded) as total_ul,
               SUM(bytes_downloaded + bytes_uploaded) as grand_total
        FROM traffic_history
        WHERE date >= date('now', ?)
        """
        params = [f"-{days - 1} days"]

        if ssid:
            query += " AND ssid = ?"
            params.append(ssid)

        query += """
        GROUP BY exe_path, app_name
        ORDER BY grand_total DESC
        LIMIT ?;
        """
        params.append(limit)

        with self._get_connection() as conn:
            cursor = conn.execute(query, tuple(params))
            return [dict(row) for row in cursor.fetchall()]

    def get_daily_trend(self, days: int = 7, ssid: Optional[str] = None) -> List[Dict[str, Any]]:
        """Returns daily DL/UL trend for the last N days."""
        query = """
        SELECT date, 
               SUM(bytes_downloaded) as total_dl, 
               SUM(bytes_uploaded) as total_ul
        FROM traffic_history
        WHERE date >= date('now', ?)
        """
        params = [f"-{days - 1} days"]
        if ssid:
            query += " AND ssid = ?"
            params.append(ssid)

        query += """
        GROUP BY date
        ORDER BY date ASC;
        """
        with self._get_connection() as conn:
            cursor = conn.execute(query, tuple(params))
            return [dict(row) for row in cursor.fetchall()]

    # ==========================================
    # App Rules (Firewall & Speed Limits)
    # ==========================================

    def set_app_rule(self, exe_path: str, app_name: str,
                     block_mode: Optional[int] = None,
                     dl_limit_kbps: Optional[int] = None,
                     ul_limit_kbps: Optional[int] = None,
                     is_whitelisted: Optional[int] = None,
                     temporary_until: Optional[str] = None):
        """Insert or update rule for an executable."""
        exe_key = exe_path.lower()
        now = datetime.now().isoformat()

        with self._get_connection() as conn:
            # Check existing
            cursor = conn.execute("SELECT * FROM app_rules WHERE exe_path = ?", (exe_key,))
            existing = cursor.fetchone()

            if existing:
                b_mode = existing["block_mode"] if block_mode is None else block_mode
                dl_lim = existing["dl_limit_kbps"] if dl_limit_kbps is None else dl_limit_kbps
                ul_lim = existing["ul_limit_kbps"] if ul_limit_kbps is None else ul_limit_kbps
                w_list = existing["is_whitelisted"] if is_whitelisted is None else is_whitelisted
                temp = existing["temporary_until"] if temporary_until is None else temporary_until

                conn.execute("""
                UPDATE app_rules 
                SET app_name = ?, block_mode = ?, dl_limit_kbps = ?, ul_limit_kbps = ?, 
                    is_whitelisted = ?, temporary_until = ?, last_seen = ?
                WHERE exe_path = ?;
                """, (app_name, b_mode, dl_lim, ul_lim, w_list, temp, now, exe_key))
            else:
                conn.execute("""
                INSERT INTO app_rules (exe_path, app_name, block_mode, dl_limit_kbps, ul_limit_kbps, is_whitelisted, temporary_until, last_seen)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """, (
                    exe_key,
                    app_name,
                    block_mode or 0,
                    dl_limit_kbps or 0,
                    ul_limit_kbps or 0,
                    is_whitelisted or 0,
                    temporary_until,
                    now
                ))
            conn.commit()

    def get_app_rule(self, exe_path: str) -> Optional[Dict[str, Any]]:
        """Fetch rule for a given exe."""
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT * FROM app_rules WHERE exe_path = ?", (exe_path.lower(),))
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_all_app_rules(self) -> Dict[str, Dict[str, Any]]:
        """Returns all rules indexed by lower-cased exe_path."""
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT * FROM app_rules")
            return {row["exe_path"]: dict(row) for row in cursor.fetchall()}

    def get_active_speed_limits(self) -> Dict[str, Tuple[int, int]]:
        """Returns {exe_path: (dl_kbps, ul_kbps)} for apps with active throttling."""
        with self._get_connection() as conn:
            cursor = conn.execute("""
            SELECT exe_path, dl_limit_kbps, ul_limit_kbps 
            FROM app_rules 
            WHERE dl_limit_kbps > 0 OR ul_limit_kbps > 0;
            """)
            return {row["exe_path"]: (row["dl_limit_kbps"], row["ul_limit_kbps"]) for row in cursor.fetchall()}

    def get_whitelisted_apps(self) -> set:
        """Returns set of lower-cased exe_paths that are whitelisted."""
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT exe_path FROM app_rules WHERE is_whitelisted = 1")
            return {row["exe_path"] for row in cursor.fetchall()}

    def clear_all_rules(self):
        """Clears all app rules (Factory reset)."""
        with self._get_connection() as conn:
            conn.execute("DELETE FROM app_rules")
            conn.commit()

    # ==========================================
    # Network Profiles (SSID)
    # ==========================================

    def get_network_profile(self, ssid: str) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT * FROM network_profiles WHERE ssid = ?", (ssid,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def set_network_profile(self, ssid: str, is_hotspot: int = 0,
                            auto_limit_dl_kbps: int = 0, auto_limit_ul_kbps: int = 0,
                            daily_cap_mb: int = 0, monthly_cap_mb: int = 0, notes: str = ""):
        with self._get_connection() as conn:
            conn.execute("""
            INSERT INTO network_profiles (ssid, is_hotspot, auto_limit_dl_kbps, auto_limit_ul_kbps, daily_cap_mb, monthly_cap_mb, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(ssid) DO UPDATE SET
                is_hotspot = excluded.is_hotspot,
                auto_limit_dl_kbps = excluded.auto_limit_dl_kbps,
                auto_limit_ul_kbps = excluded.auto_limit_ul_kbps,
                daily_cap_mb = excluded.daily_cap_mb,
                monthly_cap_mb = excluded.monthly_cap_mb,
                notes = excluded.notes;
            """, (ssid, is_hotspot, auto_limit_dl_kbps, auto_limit_ul_kbps, daily_cap_mb, monthly_cap_mb, notes))
            conn.commit()

    def get_all_network_profiles(self) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT * FROM network_profiles ORDER BY ssid ASC")
            return [dict(row) for row in cursor.fetchall()]

    # ==========================================
    # Settings Key/Value
    # ==========================================

    def get_setting(self, key: str, default: Any = None) -> Any:
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,))
            row = cursor.fetchone()
            if row:
                try:
                    return json.loads(row["value"])
                except Exception:
                    return row["value"]
            return default

    def set_setting(self, key: str, value: Any):
        val_str = json.dumps(value)
        with self._get_connection() as conn:
            conn.execute("""
            INSERT INTO app_settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value;
            """, (key, val_str))
            conn.commit()

    # ==========================================
    # System Backups (Windows Services & Registry)
    # ==========================================

    def record_firewall(self, rule, action):
        with self._get_connection() as conn:
            conn.execute("INSERT INTO firewall_events(at,name,path,source,network,action,direction) VALUES (?,?,?,?,?,?,?)",
                         (datetime.now().astimezone().isoformat(timespec="seconds"), rule["name"], rule["app"],
                          rule["source"], rule.get("network", ""), action, rule["direction"]))

    def record_reset_removals(self):
        with self._get_connection() as conn:
            conn.execute("""INSERT INTO firewall_events(at,name,path,source,network,action,direction)
                SELECT ?,name,path,source,network,'removed',direction FROM firewall_events
                WHERE action='added' AND id IN (SELECT MAX(id) FROM firewall_events GROUP BY name)""",
                (datetime.now().astimezone().isoformat(timespec="seconds"),))

    def firewall_history(self):
        with self._get_connection() as conn:
            return [dict(row) for row in conn.execute("SELECT * FROM firewall_events ORDER BY id DESC")]

    def backup_names(self):
        with self._get_connection() as conn:
            return [row[0] for row in conn.execute("SELECT component FROM system_backups WHERE backup_data != '{}'")]

    def deactivate_network_rules(self):
        with self._get_connection() as conn:
            conn.execute("DELETE FROM app_settings WHERE key IN ('saver_trial','saver_exceptions','saver_source','saver_skipped','saver_confirmed_once')")
            conn.execute("DELETE FROM app_rules")
            conn.execute("UPDATE network_profiles SET is_hotspot=0, auto_limit_dl_kbps=0, auto_limit_ul_kbps=0")
            conn.execute("INSERT OR REPLACE INTO app_settings VALUES ('whitelist_mode_enabled', 'false')")

    def remember_original(self, component, data):
        with self._get_connection() as conn:
            conn.execute("INSERT OR IGNORE INTO system_backups VALUES (?, ?, ?)",
                         (component, json.dumps(data), datetime.now().isoformat()))

    def forget_original(self, component):
        with self._get_connection() as conn:
            conn.execute("DELETE FROM system_backups WHERE component=?", (component,))

    def save_system_backup(self, component: str, data: Dict[str, Any]):
        now = datetime.now().isoformat()
        with self._get_connection() as conn:
            conn.execute("""
            INSERT INTO system_backups (component, backup_data, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(component) DO UPDATE SET
                backup_data = excluded.backup_data,
                updated_at = excluded.updated_at;
            """, (component, json.dumps(data), now))
            conn.commit()

    def get_system_backup(self, component: str) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT backup_data FROM system_backups WHERE component = ?", (component,))
            row = cursor.fetchone()
            if row:
                try:
                    return json.loads(row["backup_data"])
                except Exception:
                    pass
        return None
