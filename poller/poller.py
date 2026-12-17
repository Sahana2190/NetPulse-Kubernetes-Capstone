import asyncio
import logging
import os

import httpx
from pysnmp.hlapi.v3arch.asyncio import (
    ContextData,
    ObjectIdentity,
    ObjectType,
    SnmpEngine,
    UdpTransportTarget,
    UsmUserData,
    get_cmd,
    usmAesCfb192Protocol,
    usmAesCfb256Protocol,
    usmAesCfb128Protocol,
    usmDESPrivProtocol,
    usmHMAC128SHA224AuthProtocol,
    usmHMAC192SHA256AuthProtocol,
    usmHMAC256SHA384AuthProtocol,
    usmHMAC384SHA512AuthProtocol,
    usmHMACMD5AuthProtocol,
    usmHMACSHAAuthProtocol,
    walk_cmd,
)

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("netpulse-poller")
API_BASE_URL = os.getenv("BACKEND_URL", os.getenv("API_BASE_URL", "http://localhost:8000")).rstrip("/")
POLL_INTERVAL = max(10, int(os.getenv("POLL_INTERVAL", os.getenv("POLL_INTERVAL_SECONDS", "60"))))
SNMP_TIMEOUT = max(1, int(os.getenv("SNMP_TIMEOUT_SECONDS", "3")))
SNMP_RETRIES = max(0, int(os.getenv("SNMP_RETRIES", "1")))
SNMP_USERNAME = os.getenv("SNMP_USERNAME", "")
SNMP_AUTH_KEY = os.getenv("SNMP_AUTH_KEY", "")
SNMP_PRIV_KEY = os.getenv("SNMP_PRIV_KEY", "")
AUTH_PROTOCOLS = {
    "md5": usmHMACMD5AuthProtocol,
    "sha": usmHMACSHAAuthProtocol,
    "sha224": usmHMAC128SHA224AuthProtocol,
    "sha256": usmHMAC192SHA256AuthProtocol,
    "sha384": usmHMAC256SHA384AuthProtocol,
    "sha512": usmHMAC384SHA512AuthProtocol,
}
PRIV_PROTOCOLS = {
    "aes": usmAesCfb128Protocol,
    "aes192": usmAesCfb192Protocol,
    "aes256": usmAesCfb256Protocol,
    "des": usmDESPrivProtocol,
}

SYSTEM_OIDS = {
    "system_uptime": ("1.3.6.1.2.1.1.3.0", "TimeTicks"),
    "interface_count": ("1.3.6.1.2.1.2.1.0", "interfaces"),
}
INTERFACE_OIDS = {
    "interface_in_octets": "1.3.6.1.2.1.31.1.1.1.6",
    "interface_out_octets": "1.3.6.1.2.1.31.1.1.1.10",
}


def snmp_user():
    if not SNMP_USERNAME or not SNMP_AUTH_KEY or not SNMP_PRIV_KEY:
        raise RuntimeError("SNMPv3 authPriv credentials are not configured")
    auth_protocol = os.getenv("SNMP_AUTH_PROTOCOL", "sha").lower()
    priv_protocol = os.getenv("SNMP_PRIV_PROTOCOL", "aes").lower()
    if auth_protocol not in AUTH_PROTOCOLS or priv_protocol not in PRIV_PROTOCOLS:
        raise RuntimeError("Unsupported SNMPv3 authentication or privacy protocol")
    return UsmUserData(
        SNMP_USERNAME,
        authKey=SNMP_AUTH_KEY,
        privKey=SNMP_PRIV_KEY,
        authProtocol=AUTH_PROTOCOLS[auth_protocol],
        privProtocol=PRIV_PROTOCOLS[priv_protocol],
    )


async def read_system_metric(device, name, oid, unit):
    engine = SnmpEngine()
    target = await UdpTransportTarget.create(
        (device["host"], device["snmp_port"]), timeout=SNMP_TIMEOUT, retries=SNMP_RETRIES
    )
    error_indication, error_status, error_index, var_binds = await get_cmd(
        engine,
        snmp_user(),
        target,
        ContextData(),
        ObjectType(ObjectIdentity(oid)),
    )
    engine.close_dispatcher()
    if error_indication:
        raise RuntimeError(str(error_indication))
    if error_status:
        raise RuntimeError(f"{error_status.prettyPrint()} at index {error_index}")
    value = int(var_binds[0][1])
    if name == "system_uptime":
        value //= 100
        unit = "seconds"
    return {"name": name, "value": value, "unit": unit}


async def read_interface_metrics(device):
    engine = SnmpEngine()
    target = await UdpTransportTarget.create(
        (device["host"], device["snmp_port"]), timeout=SNMP_TIMEOUT, retries=SNMP_RETRIES
    )
    metrics = []
    try:
        for metric_prefix, base_oid in INTERFACE_OIDS.items():
            async for error_indication, error_status, error_index, var_binds in walk_cmd(
                engine,
                snmp_user(),
                target,
                ContextData(),
                ObjectType(ObjectIdentity(base_oid)),
                lexicographicMode=False,
            ):
                if error_indication:
                    raise RuntimeError(str(error_indication))
                if error_status:
                    raise RuntimeError(f"{error_status.prettyPrint()} at index {error_index}")
                oid, value = var_binds[0]
                interface_index = oid.prettyPrint().rsplit(".", 1)[-1]
                metrics.append({
                    "name": f"{metric_prefix}_{interface_index}",
                    "value": int(value),
                    "unit": "bytes",
                })
    finally:
        engine.close_dispatcher()
    return metrics


async def poll_device(client, device):
    successful = 0
    for metric_name, (oid, unit) in SYSTEM_OIDS.items():
        try:
            metric = await read_system_metric(device, metric_name, oid, unit)
            response = await client.post(f"/api/devices/{device['id']}/metrics", json=metric)
            response.raise_for_status()
            successful += 1
        except Exception as error:
            logger.warning("Poll failed for %s (%s): %s", device["name"], metric_name, error)
    try:
        for metric in await read_interface_metrics(device):
            response = await client.post(f"/api/devices/{device['id']}/metrics", json=metric)
            response.raise_for_status()
            successful += 1
    except Exception as error:
        logger.warning("Interface poll failed for %s: %s", device["name"], error)
    try:
        response = await client.post(
            f"/api/devices/{device['id']}/status",
            json={"status": "online" if successful else "offline"},
        )
        response.raise_for_status()
    except Exception as error:
        logger.warning("Could not update status for %s: %s", device["name"], error)


async def run():
    async with httpx.AsyncClient(base_url=API_BASE_URL, timeout=10) as client:
        while True:
            try:
                response = await client.get("/api/devices")
                response.raise_for_status()
                devices = response.json()
                if devices and not (SNMP_USERNAME and SNMP_AUTH_KEY and SNMP_PRIV_KEY):
                    logger.warning("Devices are configured but SNMPv3 credentials are missing")
                await asyncio.gather(*(poll_device(client, device) for device in devices))
            except Exception as error:
                logger.warning("Could not retrieve devices from API: %s", error)
            await asyncio.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    asyncio.run(run())
