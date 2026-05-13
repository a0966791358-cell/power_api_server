#即時資料
from fastapi import FastAPI, HTTPException
from sqlalchemy import create_engine, text
from dotenv import load_dotenv
from datetime import date
import os

load_dotenv()

#建立fastAPI
app = FastAPI()

#環境設置
DB_HOST = os.getenv("MySQL_HOST")
DB_PORT = os.getenv("MySQL_PORT")
DB_NAME = os.getenv("MySQL_DB")
DB_USER = os.getenv("MySQL_USER")
DB_PASSWORD = os.getenv("MySQL_PASSWORD")

DATABASE_URL = (
    f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
)

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    future=True
)


@app.get("/")
def root():
    return {"message": "FastAPI server is running"}


@app.get("/api/test")
def test_api():
    return {"status": "ok", "message": "API server is working"}

#即時資料API(/api/latest)
@app.get("/api/db-test")
def db_test():
    try:
        with engine.connect() as connection:
            result = connection.execute(text("SELECT 1 AS test_value"))
            row = result.fetchone()
            return {
                "status": "ok",
                "message": "Database connection successful",
                "result": row._mapping["test_value"]
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/latest")
def get_latest():
    try:
        query = text("""
            SELECT
                device_id,
                measured_at,
                voltage_v,
                current_a,
                power_w,
                energy_kwh,
                frequency_hz,
                power_factor,
                co2e_kg,
                updated_at
            FROM device_latest
            ORDER BY device_id
        """)

        with engine.connect() as connection:
            result = connection.execute(query)
            rows = result.fetchall()

        items = []
        for row in rows:
            data = dict(row._mapping)

            for key, value in data.items():
                if hasattr(value, "isoformat"):
                    data[key] = value.isoformat()

            items.append(data)

        return {
            "status": "ok",
            "count": len(items),
            "items": items
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    


#時間區間(/api/devices/{device_id}/measurements)
from datetime import datetime, timedelta
from fastapi import Query, HTTPException

@app.get("/api/devices/{device_id}/measurements")
def get_measurements(
    device_id: int,
    start: str = Query(...),
    end: str = Query(...),
    limit: int = Query(1440, ge=1, le=20000)
):
    try:
        # 前端 / AI 傳入台北時間
        start_taipei = datetime.strptime(start, "%Y-%m-%d %H:%M:%S")
        end_taipei = datetime.strptime(end, "%Y-%m-%d %H:%M:%S")

        # DB measured_at 使用 UTC，因此查詢前轉 UTC
        start_utc = start_taipei - timedelta(hours=8)
        end_utc = end_taipei - timedelta(hours=8)

        query = text("""
            SELECT
                measured_at,
                voltage_v,
                current_a,
                power_w,
                energy_kwh,
                frequency_hz,
                power_factor,
                co2e_kg
            FROM measurements
            WHERE device_id = :device_id
              AND measured_at BETWEEN :start_utc AND :end_utc
            ORDER BY measured_at
            LIMIT :limit
        """)

        with engine.connect() as connection:
            result = connection.execute(query, {
                "device_id": device_id,
                "start_utc": start_utc,
                "end_utc": end_utc,
                "limit": limit
            })
            rows = result.fetchall()

        items = []
        for row in rows:
            data = dict(row._mapping)

            measured_at_utc = data["measured_at"]
            measured_at_taipei = measured_at_utc + timedelta(hours=8)

            data["measured_at_utc"] = measured_at_utc.isoformat()
            data["measured_at"] = measured_at_taipei.isoformat()
            data["measured_at_timezone"] = "Asia/Taipei"

            items.append(data)

        return {
            "status": "ok",
            "device_id": device_id,
            "count": len(items),
            "start": start,
            "end": end,
            "timezone": "Asia/Taipei",
            "items": items
        }

    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid datetime format. Use YYYY-MM-DD HH:MM:SS"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    

#設備查詢(/api/devices)
@app.get("/api/devices")
def get_devices():
    try:
        query = text("""
            SELECT
                device_id,
                space_id,
                device_name,
                phase_type,
                thingspeak_channel_id,
                created_at
            FROM devices
            ORDER BY device_id
        """)

        with engine.connect() as connection:
            result = connection.execute(query)
            rows = result.fetchall()

        items = []
        for row in rows:
            data = dict(row._mapping)
            for key, value in data.items():
                if hasattr(value, "isoformat"):
                    data[key] = value.isoformat()
            items.append(data)

        return {
            "status": "ok",
            "count": len(items),
            "items": items
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    

#單一設備查詢API

@app.get("/api/devices/{device_id}/latest")
def get_device_latest(device_id: int):
    try:
        query = text("""
            SELECT
                device_id,
                measured_at,
                voltage_v,
                current_a,
                power_w,
                energy_kwh,
                frequency_hz,
                power_factor,
                co2e_kg,
                updated_at
            FROM device_latest
            WHERE device_id = :device_id
        """)

        with engine.connect() as connection:
            result = connection.execute(query, {"device_id": device_id})
            row = result.fetchone()

        if row is None:
            raise HTTPException(status_code=404, detail="Device not found")

        data = dict(row._mapping)

        for key, value in data.items():
            if hasattr(value, "isoformat"):
                data[key] = value.isoformat()

        return {
            "status": "ok",
            "item": data
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



#場域(api/api/spaces/{space_id}/overview)
@app.get("/api/spaces/{space_id}/overview")
def get_space_overview(space_id: int):
    try:
        query = text("""
            SELECT
                s.space_id,
                s.space_name,
                d.device_id,
                d.device_name,
                d.phase_type,
                dl.measured_at,
                dl.voltage_v,
                dl.current_a,
                dl.power_w,
                dl.energy_kwh,
                dl.frequency_hz,
                dl.power_factor,
                dl.co2e_kg,
                dl.updated_at
            FROM spaces s
            JOIN devices d
                ON s.space_id = d.space_id
            LEFT JOIN device_latest dl
                ON d.device_id = dl.device_id
            WHERE s.space_id = :space_id
            ORDER BY d.device_id
        """)

        with engine.connect() as connection:
            result = connection.execute(query, {"space_id": space_id})
            rows = result.fetchall()

        if not rows:
            raise HTTPException(status_code=404, detail="Space not found")

        items = []
        total_power_w = 0
        latest_update = None

        for row in rows:
            data = dict(row._mapping)

            if data["power_w"] is not None:
                total_power_w += data["power_w"]

            if data["updated_at"] is not None:
                current_update = data["updated_at"]
                if latest_update is None or current_update > latest_update:
                    latest_update = current_update

            for key, value in data.items():
                if hasattr(value, "isoformat"):
                    data[key] = value.isoformat()

            items.append(data)

        return {
            "status": "ok",
            "space_id": rows[0]._mapping["space_id"],
            "space_name": rows[0]._mapping["space_name"],
            "device_count": len(items),
            "total_power_w": total_power_w,
            "latest_update": latest_update.isoformat() if latest_update else None,
            "items": items
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    

#今日用電量API
@app.get("/api/devices/{device_id}/today-energy")
def get_today_energy(device_id: int):
    try:
        query = text("""
            SELECT
                MIN(measured_at) AS first_time,
                MAX(measured_at) AS latest_time,
                (
                    SELECT energy_kwh
                    FROM measurements
                    WHERE device_id = :device_id
                      AND DATE(measured_at) = CURDATE()
                    ORDER BY measured_at ASC
                    LIMIT 1
                ) AS first_energy_kwh,
                (
                    SELECT energy_kwh
                    FROM measurements
                    WHERE device_id = :device_id
                      AND DATE(measured_at) = CURDATE()
                    ORDER BY measured_at DESC
                    LIMIT 1
                ) AS latest_energy_kwh
            FROM measurements
            WHERE device_id = :device_id
              AND DATE(measured_at) = CURDATE()
        """)

        with engine.connect() as connection:
            row = connection.execute(query, {"device_id": device_id}).fetchone()

        if row is None or row._mapping["first_energy_kwh"] is None:
            raise HTTPException(status_code=404, detail="No data for today")

        data = dict(row._mapping)

        daily_energy_kwh = data["latest_energy_kwh"] - data["first_energy_kwh"]

        return {
            "status": "ok",
            "device_id": device_id,
            "date": str(data["first_time"].date()),
            "first_time": data["first_time"].isoformat(),
            "latest_time": data["latest_time"].isoformat(),
            "first_energy_kwh": data["first_energy_kwh"],
            "latest_energy_kwh": data["latest_energy_kwh"],
            "today_energy_kwh": round(daily_energy_kwh, 4)
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    

#一日炭排API
@app.get("/api/devices/{device_id}/today-co2e")
def get_today_co2e(device_id: int):
    try:
        query = text("""
            SELECT
                MIN(measured_at) AS first_time,
                MAX(measured_at) AS latest_time,
                (
                    SELECT co2e_kg
                    FROM measurements
                    WHERE device_id = :device_id
                      AND DATE(measured_at) = CURDATE()
                    ORDER BY measured_at ASC
                    LIMIT 1
                ) AS first_co2e_kg,
                (
                    SELECT co2e_kg
                    FROM measurements
                    WHERE device_id = :device_id
                      AND DATE(measured_at) = CURDATE()
                    ORDER BY measured_at DESC
                    LIMIT 1
                ) AS latest_co2e_kg
            FROM measurements
            WHERE device_id = :device_id
              AND DATE(measured_at) = CURDATE()
        """)

        with engine.connect() as connection:
            row = connection.execute(query, {"device_id": device_id}).fetchone()

        if row is None or row._mapping["first_co2e_kg"] is None:
            raise HTTPException(status_code=404, detail="No data for today")

        data = dict(row._mapping)

        daily_co2e_kg = data["latest_co2e_kg"] - data["first_co2e_kg"]

        return {
            "status": "ok",
            "device_id": device_id,
            "date": str(data["first_time"].date()),
            "first_time": data["first_time"].isoformat(),
            "latest_time": data["latest_time"].isoformat(),
            "first_co2e_kg": data["first_co2e_kg"],
            "latest_co2e_kg": data["latest_co2e_kg"],
            "today_co2e_kg": round(daily_co2e_kg, 4)
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    

#多設備今日用電總量 API
@app.get("/api/devices/today-energy")
def get_all_devices_today_energy():
    try:
        query = text("""
            SELECT
                d.device_id,
                d.device_name,
                (
                    SELECT energy_kwh
                    FROM measurements
                    WHERE device_id = d.device_id
                      AND DATE(measured_at + INTERVAL 8 HOUR) = CURDATE()
                    ORDER BY measured_at ASC
                    LIMIT 1
                ) AS first_energy_kwh,
                (
                    SELECT energy_kwh
                    FROM measurements
                    WHERE device_id = d.device_id
                      AND DATE(measured_at + INTERVAL 8 HOUR) = CURDATE()
                    ORDER BY measured_at DESC
                    LIMIT 1
                ) AS latest_energy_kwh
            FROM devices d
            ORDER BY d.device_id
        """)

        with engine.connect() as connection:
            rows = connection.execute(query).fetchall()

        items = []
        total_energy = 0

        for row in rows:
            data = dict(row._mapping)

            first_energy = data["first_energy_kwh"]
            latest_energy = data["latest_energy_kwh"]

            if first_energy is not None and latest_energy is not None:
                today_energy = latest_energy - first_energy
                total_energy += today_energy
            else:
                today_energy = None

            items.append({
                "device_id": data["device_id"],
                "device_name": data["device_name"],
                "today_energy_kwh": round(today_energy, 4) if today_energy is not None else None
            })

        return {
            "status": "ok",
            "date_timezone": "Asia/Taipei",
            "device_count": len(items),
            "total_today_energy_kwh": round(total_energy, 4),
            "items": items
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    

#今日設備單一用電量
@app.get("/api/devices/{device_id}/today-energy")
def get_today_energy(device_id: int):
    try:
        query = text("""
            SELECT
                MIN(measured_at + INTERVAL 8 HOUR) AS first_time_taipei,
                MAX(measured_at + INTERVAL 8 HOUR) AS latest_time_taipei,
                (
                    SELECT energy_kwh
                    FROM measurements
                    WHERE device_id = :device_id
                      AND DATE(measured_at + INTERVAL 8 HOUR) = CURDATE()
                    ORDER BY measured_at ASC
                    LIMIT 1
                ) AS first_energy_kwh,
                (
                    SELECT energy_kwh
                    FROM measurements
                    WHERE device_id = :device_id
                      AND DATE(measured_at + INTERVAL 8 HOUR) = CURDATE()
                    ORDER BY measured_at DESC
                    LIMIT 1
                ) AS latest_energy_kwh
            FROM measurements
            WHERE device_id = :device_id
              AND DATE(measured_at + INTERVAL 8 HOUR) = CURDATE()
        """)

        with engine.connect() as connection:
            row = connection.execute(query, {"device_id": device_id}).fetchone()

        if row is None or row._mapping["first_energy_kwh"] is None:
            raise HTTPException(status_code=404, detail="No data for today")

        data = dict(row._mapping)

        today_energy = data["latest_energy_kwh"] - data["first_energy_kwh"]

        return {
            "status": "ok",
            "device_id": device_id,
            "date_timezone": "Asia/Taipei",
            "first_time": data["first_time_taipei"].isoformat(),
            "latest_time": data["latest_time_taipei"].isoformat(),
            "today_energy_kwh": round(today_energy, 4)
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



#教室課表資料API
@app.get("/api/spaces/{space_id}/schedules")
def get_space_schedules(
    space_id: int,
    weekday: int = Query(..., ge=1, le=7),
    semester: str = Query(...)
):
    try:
        query = text("""
            SELECT
                start_time,
                end_time,
                course_name,
                class_name,
                instructor_name
            FROM class_schedules
            WHERE space_id = :space_id
              AND weekday = :weekday
              AND semester = :semester
              AND is_active = 1
            ORDER BY start_time
        """)

        with engine.connect() as connection:
            result = connection.execute(query, {
                "space_id": space_id,
                "weekday": weekday,
                "semester": semester
            })
            rows = result.fetchall()

        schedules = []
        for row in rows:
            data = dict(row._mapping)

            if data["start_time"] is not None:
                data["start_time"] = str(data["start_time"])
            if data["end_time"] is not None:
                data["end_time"] = str(data["end_time"])

            schedules.append(data)

        return {
            "status": "ok",
            "space_id": space_id,
            "weekday": weekday,
            "semester": semester,
            "count": len(schedules),
            "schedules": schedules
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    


#1個月資料彙總
from datetime import datetime, timedelta
from fastapi import Query, HTTPException

@app.get("/api/devices/{device_id}/daily-summary")
def get_device_daily_summary(
    device_id: int,
    start: str = Query(...),  # 格式：YYYY-MM-DD
    end: str = Query(...)     # 格式：YYYY-MM-DD
):
    try:
        # API 對外使用台北日期
        start_date = datetime.strptime(start, "%Y-%m-%d")
        end_date = datetime.strptime(end, "%Y-%m-%d")

        # 查詢區間：台北時間 start 00:00:00 到 end 隔天 00:00:00
        # DB measured_at 若為 UTC，需轉成 UTC 查詢
        start_utc = start_date - timedelta(hours=8)
        end_utc = end_date + timedelta(days=1) - timedelta(hours=8)

        query = text("""
            SELECT
                DATE(measured_at + INTERVAL 8 HOUR) AS date,
                AVG(power_w) AS avg_power_w,
                MAX(power_w) AS max_power_w,
                MIN(power_w) AS min_power_w,
                MAX(energy_kwh) - MIN(energy_kwh) AS energy_kwh,
                MAX(co2e_kg) - MIN(co2e_kg) AS co2e_kg,
                COUNT(*) AS sample_count
            FROM measurements
            WHERE device_id = :device_id
              AND measured_at >= :start_utc
              AND measured_at < :end_utc
            GROUP BY DATE(measured_at + INTERVAL 8 HOUR)
            ORDER BY date
        """)

        with engine.connect() as connection:
            rows = connection.execute(query, {
                "device_id": device_id,
                "start_utc": start_utc,
                "end_utc": end_utc
            }).fetchall()

        items = []
        for row in rows:
            data = dict(row._mapping)

            items.append({
                "date": str(data["date"]),
                "avg_power_w": round(data["avg_power_w"], 4) if data["avg_power_w"] is not None else None,
                "max_power_w": round(data["max_power_w"], 4) if data["max_power_w"] is not None else None,
                "min_power_w": round(data["min_power_w"], 4) if data["min_power_w"] is not None else None,
                "energy_kwh": round(data["energy_kwh"], 4) if data["energy_kwh"] is not None else None,
                "co2e_kg": round(data["co2e_kg"], 4) if data["co2e_kg"] is not None else None,
                "sample_count": data["sample_count"]
            })

        return {
            "status": "ok",
            "device_id": device_id,
            "start": start,
            "end": end,
            "timezone": "Asia/Taipei",
            "count": len(items),
            "items": items
        }

    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid date format. Use YYYY-MM-DD"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))