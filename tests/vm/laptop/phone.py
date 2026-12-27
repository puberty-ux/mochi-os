#!/usr/bin/python3
"""A pretend phone in the air of buds.py that takes and sends files over Bluetooth, as Android does: OBEX Object Push over RFCOMM.

What it gets lands in FOLDER/phone. To make it send something, write the file's path into FOLDER/phone-send: it goes to the PC.
Alone (phone.py BUMBLE) it tries itself out: two of them send each other a file."""

import asyncio
import contextlib
import os
import struct
import sys

if __name__ == "__main__":
    sys.path.insert(0, sys.argv[1])
from bumble import rfcomm, sdp  # noqa: E402
from bumble.controller import Controller  # noqa: E402
from bumble.core import BT_L2CAP_PROTOCOL_ID, BT_RFCOMM_PROTOCOL_ID, UUID, AdvertisingData, PhysicalTransport  # noqa: E402
from bumble.device import Device  # noqa: E402
from bumble.host import Host  # noqa: E402
from bumble.pairing import PairingConfig, PairingDelegate  # noqa: E402
from bumble.transport.common import AsyncPipeSink  # noqa: E402

PUSH, OBEX, CHANNEL = UUID.from_16_bits(0x1105), UUID.from_16_bits(0x0008), 12
CONNECT, DISCONNECT, PUT, PUT_LAST, CONTINUE, SUCCESS = 0x80, 0x81, 0x02, 0x82, 0x90, 0xA0
NAME, LENGTH, BODY, BODY_END = 0x01, 0xC3, 0x48, 0x49
MOST = 4000


def packet(code, rest=b""):
    return struct.pack(">BH", code, 3 + len(rest)) + rest


def header(kind, value):
    if kind == NAME:
        value = value.encode("utf-16-be") + b"\0\0"
    return struct.pack(">BI", kind, value) if kind >> 6 == 3 else struct.pack(">BH", kind, 3 + len(value)) + value


def headers(data):
    while data:
        kind = data[0]
        if kind >> 6 in (0, 1):
            size = struct.unpack(">H", data[1:3])[0]
            yield kind, data[3:size]
        else:
            size = 5 if kind >> 6 == 3 else 2
            yield kind, int.from_bytes(data[1:size], "big")
        data = data[size:]


class Packets:
    """The pieces that RFCOMM brings, put together again."""

    def __init__(self, dlc):
        self.dlc, self.data, self.queue = dlc, b"", asyncio.Queue()
        dlc.sink = self.feed

    def feed(self, data):
        self.data += data
        while len(self.data) >= 3 and len(self.data) >= (size := struct.unpack(">H", self.data[1:3])[0]):
            self.queue.put_nowait(self.data[:size])
            self.data = self.data[size:]

    async def say(self, data):
        self.dlc.write(data)
        await self.dlc.drain()


async def take(dlc, folder):
    """Somebody sends."""
    link, name, body = Packets(dlc), "file", b""
    while True:
        said = await link.queue.get()
        if said[0] == CONNECT:
            await link.say(packet(SUCCESS, b"\x10\0" + struct.pack(">H", MOST)))
        elif said[0] in (PUT, PUT_LAST):
            for kind, value in headers(said[3:]):
                if kind == NAME:
                    name, body = value.decode("utf-16-be").rstrip("\0"), b""
                elif kind in (BODY, BODY_END):
                    body += value
            if said[0] == PUT_LAST:
                with open(os.path.join(folder, os.path.basename(name)), "wb") as f:
                    f.write(body)
                print("phone got", name, len(body), flush=True)
            await link.say(packet(SUCCESS if said[0] == PUT_LAST else CONTINUE))
        else:
            await link.say(packet(SUCCESS))


async def send(device, address, path):
    """To the PC."""
    connection = next((c for c in device.connections.values() if c.transport == PhysicalTransport.BR_EDR), None) or await device.connect(address, transport=PhysicalTransport.BR_EDR)
    print("connected to the PC", flush=True)
    channel = await rfcomm.find_rfcomm_channel_with_uuid(connection, PUSH)
    print("the PC takes files on channel", channel, flush=True)
    client = rfcomm.Client(connection)
    link = Packets(await (await client.start()).open_dlc(channel))
    await link.say(packet(CONNECT, b"\x10\0" + struct.pack(">H", MOST)))
    most = min(struct.unpack(">H", (await link.queue.get())[5:7])[0], MOST) - 40
    with open(path, "rb") as f:
        data = f.read()
    first, at, answer = header(NAME, os.path.basename(path)) + header(LENGTH, len(data)), 0, CONTINUE
    while answer == CONTINUE:
        room = most - len(first)
        last = at + room >= len(data)
        await link.say(packet(PUT_LAST if last else PUT, first + header(BODY_END if last else BODY, data[at:at + room])))
        first, at, answer = b"", at + room, (await link.queue.get())[0]
        if last:
            break
    print("phone sent" if answer == SUCCESS else f"the PC said no ({answer:#x})", os.path.basename(path), flush=True)
    await link.say(packet(DISCONNECT))
    with contextlib.suppress(asyncio.TimeoutError):
        await asyncio.wait_for(link.queue.get(), 5)
    await client.shutdown()


class Yes(PairingDelegate):
    async def compare_numbers(self, number, digits):
        print(f"code {number:0{digits}}", flush=True)
        return True


async def phone(air, name, address, folder):
    os.makedirs(folder, exist_ok=True)
    chip = Controller(name, link=air, public_address=address)
    dev = Device(name=name, host=Host(chip, AsyncPipeSink(chip)))
    dev.classic_enabled = dev.classic_ssp_enabled = dev.classic_accept_any = True
    dev.le_enabled = False
    dev.class_of_device = 0x5A020C                               # a smartphone
    dev.pairing_config_factory = lambda _c: PairingConfig(sc=True, mitm=True, bonding=True, delegate=Yes(PairingDelegate.IoCapability.DISPLAY_OUTPUT_AND_YES_NO_INPUT))
    dev.sdp_service_records = {0x10001: [
        sdp.ServiceAttribute(sdp.SDP_SERVICE_RECORD_HANDLE_ATTRIBUTE_ID, sdp.DataElement.unsigned_integer_32(0x10001)),
        sdp.ServiceAttribute(sdp.SDP_BROWSE_GROUP_LIST_ATTRIBUTE_ID, sdp.DataElement.sequence([sdp.DataElement.uuid(sdp.SDP_PUBLIC_BROWSE_ROOT)])),
        sdp.ServiceAttribute(sdp.SDP_SERVICE_CLASS_ID_LIST_ATTRIBUTE_ID, sdp.DataElement.sequence([sdp.DataElement.uuid(PUSH)])),
        sdp.ServiceAttribute(sdp.SDP_PROTOCOL_DESCRIPTOR_LIST_ATTRIBUTE_ID, sdp.DataElement.sequence([
            sdp.DataElement.sequence([sdp.DataElement.uuid(BT_L2CAP_PROTOCOL_ID)]),
            sdp.DataElement.sequence([sdp.DataElement.uuid(BT_RFCOMM_PROTOCOL_ID), sdp.DataElement.unsigned_integer_8(CHANNEL)]),
            sdp.DataElement.sequence([sdp.DataElement.uuid(OBEX)])])),
        sdp.ServiceAttribute(sdp.SDP_BLUETOOTH_PROFILE_DESCRIPTOR_LIST_ATTRIBUTE_ID, sdp.DataElement.sequence([
            sdp.DataElement.sequence([sdp.DataElement.uuid(PUSH), sdp.DataElement.unsigned_integer_16(0x0102)])])),
        sdp.ServiceAttribute(0x0303, sdp.DataElement.sequence([sdp.DataElement.unsigned_integer_8(0xFF)]))]}
    dev.inquiry_response = bytes(AdvertisingData([(AdvertisingData.COMPLETE_LOCAL_NAME, name.encode())]))
    await dev.power_on()
    rfcomm.Server(dev).listen(lambda dlc: asyncio.get_running_loop().create_task(take(dlc, folder)), CHANNEL)
    await dev.set_discoverable(True)
    await dev.set_connectable(True)
    return dev


async def orders(dev, address, file):
    """What it should send, written into a file by the test."""
    while True:
        if os.path.exists(file):
            with open(file, encoding="utf-8") as f:
                path = f.read().strip()
            os.unlink(file)
            try:
                await asyncio.wait_for(send(dev, address, path), 60)
            except Exception as err:  # noqa: BLE001 - it ends up in the test's log
                print("phone couldn't send:", type(err).__name__, err, flush=True)
        await asyncio.sleep(.3)


async def alone(folder):
    from bumble.link import LocalLink
    air = LocalLink()
    one, two = await phone(air, "One", "C0:98:E5:00:00:11", folder + "/one"), await phone(air, "Two", "C0:98:E5:00:00:12", folder + "/two")
    with open(folder + "/Grüße.bin", "wb") as f:
        f.write(os.urandom(150_000))
    await asyncio.wait_for(send(one, two.public_address, folder + "/Grüße.bin"), 20)
    with open(folder + "/two/Grüße.bin", "rb") as a, open(folder + "/Grüße.bin", "rb") as b:
        print("the same:", a.read() == b.read())


if __name__ == "__main__":
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        asyncio.run(alone(d))
