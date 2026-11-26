import csv
import io
import json
import re
import sqlite3
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2
import numpy as np


def normalize_plate(text: Optional[str]) -> str:
    """Chuẩn hóa chuỗi biển số về dạng chữ + số viết hoa để so khớp chính xác."""
    if not text:
        return ""
    return re.sub(r"[^A-Z0-9]", "", str(text).upper())


def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class VisionTrackStorage:
    """Lưu trữ bền vững nhật ký phương tiện, ảnh bằng chứng và danh sách cảnh báo (SQLite)."""

    def __init__(self, storage_dir: Path):
        self.storage_dir = Path(storage_dir)
        self.crops_dir = self.storage_dir / "crops"
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.crops_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.storage_dir / "visiontrack.db"
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        with self._lock:
            cur = self._conn.cursor()
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS watchlist (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    plate_raw TEXT UNIQUE NOT NULL,
                    plate_display TEXT NOT NULL,
                    label TEXT NOT NULL,
                    severity TEXT NOT NULL DEFAULT 'alert',
                    note TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS vehicle_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_type TEXT NOT NULL,
                    source_name TEXT NOT NULL,
                    job_id TEXT DEFAULT '',
                    track_uid INTEGER DEFAULT 1,
                    vehicle_type TEXT NOT NULL,
                    det_conf REAL DEFAULT 0.0,
                    brand TEXT NOT NULL,
                    brand_conf REAL DEFAULT 0.0,
                    brand_top3_json TEXT DEFAULT '[]',
                    plate_display TEXT NOT NULL,
                    plate_raw TEXT DEFAULT '',
                    plate_valid INTEGER DEFAULT 0,
                    plate_conf REAL DEFAULT 0.0,
                    plate_color TEXT DEFAULT 'Chưa rõ',
                    province TEXT DEFAULT 'Chưa rõ',
                    veh_crop_file TEXT DEFAULT '',
                    plate_crop_file TEXT DEFAULT '',
                    model_profile TEXT DEFAULT 'fast',
                    watchlist_label TEXT DEFAULT '',
                    watchlist_severity TEXT DEFAULT '',
                    edited_manually INTEGER DEFAULT 0,
                    note TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                )
                """
            )
            cur.execute("CREATE INDEX IF NOT EXISTS idx_vr_created ON vehicle_records(created_at DESC)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_vr_plate ON vehicle_records(plate_raw)")
            self._conn.commit()

    @staticmethod
    def _save_crop_bgr(bgr: Optional[np.ndarray], target_path: Path) -> str:
        if bgr is None or not isinstance(bgr, np.ndarray) or bgr.size == 0:
            return ""
        ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, 90])
        if not ok:
            return ""
        target_path.write_bytes(buf.tobytes())
        return target_path.name

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        try:
            d["brand_top3"] = json.loads(d.pop("brand_top3_json", "[]") or "[]")
        except Exception:
            d["brand_top3"] = []
        d["plate_valid"] = bool(d.get("plate_valid", 0))
        d["edited_manually"] = bool(d.get("edited_manually", 0))
        vf = d.get("veh_crop_file") or ""
        pf = d.get("plate_crop_file") or ""
        d["veh_crop_url"] = f"/api/storage/crops/{vf}" if vf else None
        d["plate_crop_url"] = f"/api/storage/crops/{pf}" if pf else None
        d["watchlist_hit"] = (
            {"label": d["watchlist_label"], "severity": d["watchlist_severity"] or "alert"}
            if d.get("watchlist_label")
            else None
        )
        return d

    # ------------------------------------------------------------------
    # Watchlist (Danh sách biển số theo dõi / cảnh báo)
    # ------------------------------------------------------------------
    def list_watchlist(self) -> List[Dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM watchlist ORDER BY id DESC").fetchall()
            return [dict(r) for r in rows]

    def match_watchlist(self, plate_text: Optional[str]) -> Optional[Dict[str, Any]]:
        raw = normalize_plate(plate_text)
        if not raw or len(raw) < 5:
            return None
        with self._lock:
            row = self._conn.execute("SELECT * FROM watchlist WHERE plate_raw = ?", (raw,)).fetchone()
            return dict(row) if row else None

    def add_watchlist(
        self,
        plate_text: str,
        label: str = "Xe cần chú ý",
        severity: str = "alert",
        note: str = "",
    ) -> Dict[str, Any]:
        raw = normalize_plate(plate_text)
        if len(raw) < 5:
            raise ValueError("Biển số không hợp lệ (cần tối thiểu 5 ký tự chữ/số).")
        sev = severity if severity in ("alert", "vip", "info") else "alert"
        disp = str(plate_text).strip().upper() or raw
        lbl = str(label).strip() or "Xe cần chú ý"
        nt = str(note).strip()
        ts = _now_iso()

        with self._lock:
            existing = self._conn.execute("SELECT id FROM watchlist WHERE plate_raw = ?", (raw,)).fetchone()
            if existing:
                self._conn.execute(
                    "UPDATE watchlist SET plate_display=?, label=?, severity=?, note=? WHERE id=?",
                    (disp, lbl, sev, nt, existing["id"]),
                )
                item_id = int(existing["id"])
            else:
                cur = self._conn.execute(
                    "INSERT INTO watchlist (plate_raw, plate_display, label, severity, note, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (raw, disp, lbl, sev, nt, ts),
                )
                item_id = int(cur.lastrowid)

            # Đồng bộ lại các bản ghi cũ khớp biển số này
            self._conn.execute(
                "UPDATE vehicle_records SET watchlist_label=?, watchlist_severity=? WHERE plate_raw=?",
                (lbl, sev, raw),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM watchlist WHERE id = ?", (item_id,)).fetchone()
            return dict(row)

    def remove_watchlist(self, item_id: int) -> bool:
        with self._lock:
            row = self._conn.execute("SELECT plate_raw FROM watchlist WHERE id = ?", (item_id,)).fetchone()
            if not row:
                return False
            self._conn.execute("DELETE FROM watchlist WHERE id = ?", (item_id,))
            self._conn.execute(
                "UPDATE vehicle_records SET watchlist_label='', watchlist_severity='' WHERE plate_raw=?",
                (row["plate_raw"],),
            )
            self._conn.commit()
            return True

    # ------------------------------------------------------------------
    # Vehicle Records (Nhật ký phương tiện)
    # ------------------------------------------------------------------
    def save_vehicle_record(
        self,
        *,
        source_type: str,
        source_name: str,
        vehicle_type: str,
        det_conf: float,
        brand: str,
        brand_conf: float,
        brand_top3: List[Dict[str, Any]],
        plate_display: str,
        plate_valid: bool,
        plate_conf: float,
        plate_color: str,
        province: str,
        model_profile: str = "fast",
        job_id: str = "",
        track_uid: int = 1,
        veh_crop_bgr: Optional[np.ndarray] = None,
        plate_crop_bgr: Optional[np.ndarray] = None,
        veh_crop_bytes: Optional[bytes] = None,
        plate_crop_bytes: Optional[bytes] = None,
        note: str = "",
    ) -> Dict[str, Any]:
        uid_hex = uuid.uuid4().hex[:12]
        veh_fn = ""
        plate_fn = ""

        if veh_crop_bytes:
            veh_fn = f"{uid_hex}_veh.jpg"
            (self.crops_dir / veh_fn).write_bytes(veh_crop_bytes)
        elif veh_crop_bgr is not None:
            veh_fn = self._save_crop_bgr(veh_crop_bgr, self.crops_dir / f"{uid_hex}_veh.jpg")

        if plate_crop_bytes:
            plate_fn = f"{uid_hex}_plate.jpg"
            (self.crops_dir / plate_fn).write_bytes(plate_crop_bytes)
        elif plate_crop_bgr is not None:
            plate_fn = self._save_crop_bgr(plate_crop_bgr, self.crops_dir / f"{uid_hex}_plate.jpg")

        plate_raw = normalize_plate(plate_display) if plate_valid else ""
        wl = self.match_watchlist(plate_display) if plate_valid else None
        wl_lbl = wl["label"] if wl else ""
        wl_sev = wl["severity"] if wl else ""
        ts = _now_iso()

        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO vehicle_records (
                    source_type, source_name, job_id, track_uid, vehicle_type, det_conf,
                    brand, brand_conf, brand_top3_json,
                    plate_display, plate_raw, plate_valid, plate_conf, plate_color, province,
                    veh_crop_file, plate_crop_file, model_profile,
                    watchlist_label, watchlist_severity, edited_manually, note, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                """,
                (
                    source_type,
                    source_name,
                    job_id,
                    int(track_uid),
                    vehicle_type,
                    round(float(det_conf), 4),
                    brand,
                    round(float(brand_conf), 4),
                    json.dumps(brand_top3[:3], ensure_ascii=False),
                    plate_display,
                    plate_raw,
                    1 if plate_valid else 0,
                    round(float(plate_conf), 4),
                    plate_color or "Chưa rõ",
                    province or "Chưa rõ",
                    veh_fn,
                    plate_fn,
                    model_profile,
                    wl_lbl,
                    wl_sev,
                    note,
                    ts,
                ),
            )
            self._conn.commit()
            rec_id = int(cur.lastrowid)
            row = self._conn.execute("SELECT * FROM vehicle_records WHERE id = ?", (rec_id,)).fetchone()
            return self._row_to_record(row)

    def _build_where(
        self,
        q: str = "",
        vehicle_type: str = "all",
        brand: str = "all",
        plate_color: str = "all",
        source_type: str = "all",
        watchlist_only: bool = False,
        plate_only: bool = False,
    ):
        clauses = []
        params: List[Any] = []
        if vehicle_type in ("car", "motorcycle"):
            clauses.append("vehicle_type = ?")
            params.append(vehicle_type)
        if brand and brand != "all":
            clauses.append("LOWER(brand) = LOWER(?)")
            params.append(brand)
        if plate_color and plate_color != "all":
            clauses.append("plate_color = ?")
            params.append(plate_color)
        if source_type and source_type != "all":
            clauses.append("source_type = ?")
            params.append(source_type)
        if watchlist_only:
            clauses.append("watchlist_label != ''")
        if plate_only:
            clauses.append("plate_valid = 1")
        if q and q.strip():
            q_raw = normalize_plate(q)
            q_like = f"%{q.strip()}%"
            if q_raw:
                clauses.append(
                    "(plate_raw LIKE ? OR plate_display LIKE ? OR brand LIKE ? OR province LIKE ? OR source_name LIKE ? OR note LIKE ?)"
                )
                params.extend([f"%{q_raw}%", q_like, q_like, q_like, q_like, q_like])
            else:
                clauses.append("(plate_display LIKE ? OR brand LIKE ? OR province LIKE ? OR source_name LIKE ? OR note LIKE ?)")
                params.extend([q_like, q_like, q_like, q_like, q_like])
        where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        return where_sql, params

    def list_records(
        self,
        q: str = "",
        vehicle_type: str = "all",
        brand: str = "all",
        plate_color: str = "all",
        source_type: str = "all",
        watchlist_only: bool = False,
        plate_only: bool = False,
        limit: int = 150,
        offset: int = 0,
    ) -> Dict[str, Any]:
        where_sql, params = self._build_where(
            q=q,
            vehicle_type=vehicle_type,
            brand=brand,
            plate_color=plate_color,
            source_type=source_type,
            watchlist_only=watchlist_only,
            plate_only=plate_only,
        )
        with self._lock:
            total = int(
                self._conn.execute(f"SELECT COUNT(*) FROM vehicle_records {where_sql}", params).fetchone()[0]
            )
            rows = self._conn.execute(
                f"SELECT * FROM vehicle_records {where_sql} ORDER BY id DESC LIMIT ? OFFSET ?",
                params + [int(limit), int(offset)],
            ).fetchall()
            items = [self._row_to_record(r) for r in rows]
        return {"total": total, "items": items}

    def update_record(
        self,
        record_id: int,
        *,
        brand: Optional[str] = None,
        plate_display: Optional[str] = None,
        vehicle_type: Optional[str] = None,
        province: Optional[str] = None,
        plate_color: Optional[str] = None,
        note: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute("SELECT * FROM vehicle_records WHERE id = ?", (record_id,)).fetchone()
            if not row:
                return None

            new_brand = brand.strip() if brand is not None and brand.strip() else row["brand"]
            new_vtype = vehicle_type if vehicle_type in ("car", "motorcycle") else row["vehicle_type"]
            new_prov = province.strip() if province is not None else row["province"]
            new_pcol = plate_color.strip() if plate_color is not None else row["plate_color"]
            new_note = note.strip() if note is not None else row["note"]

            if plate_display is not None:
                p_clean = plate_display.strip().upper()
                p_raw = normalize_plate(p_clean)
                if len(p_raw) >= 5:
                    new_plate_disp = p_clean
                    new_plate_raw = p_raw
                    new_plate_valid = 1
                    wl = self.match_watchlist(p_clean)
                    wl_lbl = wl["label"] if wl else ""
                    wl_sev = wl["severity"] if wl else ""
                else:
                    new_plate_disp = "Không đọc được"
                    new_plate_raw = ""
                    new_plate_valid = 0
                    wl_lbl = ""
                    wl_sev = ""
            else:
                new_plate_disp = row["plate_display"]
                new_plate_raw = row["plate_raw"]
                new_plate_valid = row["plate_valid"]
                wl_lbl = row["watchlist_label"]
                wl_sev = row["watchlist_severity"]

            self._conn.execute(
                """
                UPDATE vehicle_records
                SET vehicle_type=?, brand=?, plate_display=?, plate_raw=?, plate_valid=?,
                    province=?, plate_color=?, watchlist_label=?, watchlist_severity=?,
                    edited_manually=1, note=?
                WHERE id=?
                """,
                (
                    new_vtype,
                    new_brand,
                    new_plate_disp,
                    new_plate_raw,
                    new_plate_valid,
                    new_prov,
                    new_pcol,
                    wl_lbl,
                    wl_sev,
                    new_note,
                    record_id,
                ),
            )
            self._conn.commit()
            updated = self._conn.execute("SELECT * FROM vehicle_records WHERE id = ?", (record_id,)).fetchone()
            return self._row_to_record(updated)

    def delete_record(self, record_id: int) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT veh_crop_file, plate_crop_file FROM vehicle_records WHERE id = ?", (record_id,)
            ).fetchone()
            if not row:
                return False
            for col in ("veh_crop_file", "plate_crop_file"):
                fn = row[col]
                if fn:
                    p = self.crops_dir / fn
                    if p.exists():
                        p.unlink(missing_ok=True)
            self._conn.execute("DELETE FROM vehicle_records WHERE id = ?", (record_id,))
            self._conn.commit()
            return True

    def clear_records(self) -> int:
        with self._lock:
            cnt = int(self._conn.execute("SELECT COUNT(*) FROM vehicle_records").fetchone()[0])
            self._conn.execute("DELETE FROM vehicle_records")
            self._conn.commit()
            for p in self.crops_dir.glob("*.jpg"):
                p.unlink(missing_ok=True)
            return cnt

    def export_csv(
        self,
        q: str = "",
        vehicle_type: str = "all",
        brand: str = "all",
        plate_color: str = "all",
        source_type: str = "all",
        watchlist_only: bool = False,
        plate_only: bool = False,
    ) -> bytes:
        res = self.list_records(
            q=q,
            vehicle_type=vehicle_type,
            brand=brand,
            plate_color=plate_color,
            source_type=source_type,
            watchlist_only=watchlist_only,
            plate_only=plate_only,
            limit=5000,
            offset=0,
        )
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "ID", "Thời gian", "Nguồn", "Tên tệp", "Loại xe", "Hãng xe", "Tin cậy hãng (%)",
            "Biển số", "Tỉnh thành", "Màu biển", "Tin cậy OCR (%)", "Cảnh báo Watchlist", "Ghi chú",
        ])
        for it in res["items"]:
            v_vi = "Ô tô" if it["vehicle_type"] == "car" else "Xe máy"
            writer.writerow([
                it["id"],
                it["created_at"],
                it["source_type"],
                it["source_name"],
                v_vi,
                it["brand"],
                round(float(it["brand_conf"]) * 100, 1),
                it["plate_display"],
                it["province"],
                it["plate_color"],
                round(float(it["plate_conf"]) * 100, 1) if it["plate_valid"] else 0,
                it["watchlist_label"] or "",
                it["note"] or "",
            ])
        return buf.getvalue().encode("utf-8-sig")

    def get_dashboard_stats(self) -> Dict[str, Any]:
        with self._lock:
            cur = self._conn.cursor()
            total = int(cur.execute("SELECT COUNT(*) FROM vehicle_records").fetchone()[0])
            cars = int(cur.execute("SELECT COUNT(*) FROM vehicle_records WHERE vehicle_type='car'").fetchone()[0])
            bikes = int(cur.execute("SELECT COUNT(*) FROM vehicle_records WHERE vehicle_type='motorcycle'").fetchone()[0])
            plates_ok = int(cur.execute("SELECT COUNT(*) FROM vehicle_records WHERE plate_valid=1").fetchone()[0])
            wl_hits = int(cur.execute("SELECT COUNT(*) FROM vehicle_records WHERE watchlist_label!=''").fetchone()[0])
            wl_count = int(cur.execute("SELECT COUNT(*) FROM watchlist").fetchone()[0])

            top_brands = [
                {"brand": r["brand"], "count": int(r["cnt"])}
                for r in cur.execute(
                    "SELECT brand, COUNT(*) AS cnt FROM vehicle_records WHERE brand NOT IN ('Other', 'Unknown') GROUP BY brand ORDER BY cnt DESC LIMIT 10"
                ).fetchall()
            ]
            top_provinces = [
                {"province": r["province"], "count": int(r["cnt"])}
                for r in cur.execute(
                    "SELECT province, COUNT(*) AS cnt FROM vehicle_records WHERE plate_valid=1 AND province!='Chưa rõ' GROUP BY province ORDER BY cnt DESC LIMIT 8"
                ).fetchall()
            ]
            color_dist = [
                {"color": r["plate_color"], "count": int(r["cnt"])}
                for r in cur.execute(
                    "SELECT plate_color, COUNT(*) AS cnt FROM vehicle_records WHERE plate_valid=1 GROUP BY plate_color ORDER BY cnt DESC"
                ).fetchall()
            ]
            source_dist = [
                {"source": r["source_type"], "count": int(r["cnt"])}
                for r in cur.execute(
                    "SELECT source_type, COUNT(*) AS cnt FROM vehicle_records GROUP BY source_type ORDER BY cnt DESC"
                ).fetchall()
            ]
            recent = [
                self._row_to_record(r)
                for r in cur.execute("SELECT * FROM vehicle_records ORDER BY id DESC LIMIT 6").fetchall()
            ]

        return {
            "summary": {
                "total_vehicles": total,
                "cars": cars,
                "motorcycles": bikes,
                "plates_valid": plates_ok,
                "plate_rate_pct": round((plates_ok / total * 100.0), 1) if total > 0 else 0.0,
                "watchlist_hits": wl_hits,
                "watchlist_rules": wl_count,
            },
            "top_brands": top_brands,
            "top_provinces": top_provinces,
            "plate_colors": color_dist,
            "sources": source_dist,
            "recent": recent,
        }
