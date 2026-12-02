"""Short, bounded link tests between the handheld and the laptop."""
import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from .handheld import require_device

router = APIRouter(prefix="/api/device/link", tags=["device"], dependencies=[Depends(require_device)])
TEST_SIZE = 128 * 1024
TEST_DATA = bytes(TEST_SIZE)
UDP_PORT = 8002


class LinkEcho(asyncio.DatagramProtocol):
    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        if len(data) == 12 and data.startswith(b"ORBIT"):
            self.transport.sendto(data, addr)


async def start_link_echo():
    try:
        transport, _ = await asyncio.get_running_loop().create_datagram_endpoint(
            LinkEcho, local_addr=("0.0.0.0", UDP_PORT)
        )
    except OSError as error:
        logging.getLogger(__name__).warning("ORBIT UDP link test unavailable: %s", error)
        return None
    return transport


@router.get("/config")
def link_config(request: Request):
    return {"udp_port": request.app.state.link_udp_port}


@router.get("/download")
def download():
    return Response(TEST_DATA, media_type="application/octet-stream", headers={"Cache-Control": "no-store"})


@router.post("/upload", status_code=204)
async def upload(request: Request):
    if request.headers.get("content-length") != str(TEST_SIZE):
        raise HTTPException(413, "Expected the fixed-size ORBIT link test payload")
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > TEST_SIZE:
            raise HTTPException(413, "Link test payload too large")
    if total != TEST_SIZE:
        raise HTTPException(400, "Incomplete link test upload")
    return Response(status_code=204)
