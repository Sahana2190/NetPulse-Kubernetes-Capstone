from datetime import timezone

from fastapi import Depends, FastAPI, HTTPException, Query, Response, status
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.database import Base, engine, get_session
from app.models import Device, Metric, utc_now
from app.schemas import DeviceCreate, DeviceRead, DeviceStatusUpdate, MetricCreate, MetricRead
from prometheus_fastapi_instrumentator import Instrumentator

Base.metadata.create_all(bind=engine)

app = FastAPI(title="NetPulse API", version="1.0.0", description="Cisco network monitoring API")
Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)


def database_health(session: Session) -> dict:
    session.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}


@app.get("/health")
def health(session: Session = Depends(get_session)):
    return database_health(session)


@app.get("/api/health")
def api_health(session: Session = Depends(get_session)):
    return database_health(session)


@app.get("/api/devices", response_model=list[DeviceRead])
def list_devices(session: Session = Depends(get_session)):
    return session.query(Device).order_by(Device.name).all()


@app.post("/api/devices", response_model=DeviceRead, status_code=status.HTTP_201_CREATED)
def create_device(payload: DeviceCreate, session: Session = Depends(get_session)):
    if session.query(Device).filter(Device.name == payload.name).first():
        raise HTTPException(status_code=409, detail="A device with this name already exists")
    device = Device(**payload.model_dump())
    session.add(device)
    session.commit()
    session.refresh(device)
    return device


@app.delete("/api/devices/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_device(device_id: int, session: Session = Depends(get_session)):
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")
    session.delete(device)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.post("/api/devices/{device_id}/status", response_model=DeviceRead)
def update_device_status(device_id: int, payload: DeviceStatusUpdate, session: Session = Depends(get_session)):
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")
    device.status = payload.status
    session.commit()
    session.refresh(device)
    return device


@app.get("/api/metrics", response_model=list[MetricRead])
def list_metrics(
    device_id: int | None = None,
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_session),
):
    query = session.query(Metric)
    if device_id is not None:
        query = query.filter(Metric.device_id == device_id)
    return query.order_by(Metric.collected_at.desc()).limit(limit).all()


@app.post("/api/devices/{device_id}/metrics", response_model=MetricRead, status_code=status.HTTP_201_CREATED)
def record_metric(device_id: int, payload: MetricCreate, session: Session = Depends(get_session)):
    device = session.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")
    collected_at = payload.collected_at or utc_now()
    if collected_at.tzinfo is not None:
        collected_at = collected_at.astimezone(timezone.utc).replace(tzinfo=None)
    metric = Metric(device_id=device_id, name=payload.name, value=payload.value, unit=payload.unit, collected_at=collected_at)
    device.status = "online"
    device.last_seen = utc_now()
    session.add(metric)
    session.commit()
    session.refresh(metric)
    return metric


@app.get("/api/summary")
def summary(session: Session = Depends(get_session)):
    total = session.query(func.count(Device.id)).scalar() or 0
    online = session.query(func.count(Device.id)).filter(Device.status == "online").scalar() or 0
    metric_count = session.query(func.count(Metric.id)).scalar() or 0
    return {"devices_total": total, "devices_online": online, "metrics_total": metric_count}


@app.get("/simulate-error")
def simulate_error():
    raise HTTPException(status_code=500, detail="Simulated backend fault for observability testing")
