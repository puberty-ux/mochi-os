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
from bumble import hci, lmp, rfcomm, sdp  # noqa: E402
from bumble.controller import Controller  # noqa: E402
from bumble.core import BT_L2CAP_PROTOCOL_ID, BT_RFCOMM_PROTOCOL_ID, UUID, AdvertisingData, PhysicalTransport  # noqa: E402
from bumble.device import Device  # noqa: E402
from bumble.host import Host  # noqa: E402
from bumble.pairing import PairingConfig, PairingDelegate  # noqa: E402
from bumble.transport.common import AsyncPipeSink  # noqa: E402

KIND = 0x5A020C                                                  # a smartphone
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
    if not connection.is_encrypted:                              # nobody lets a stranger in: the two pair first, as with every phone since 2008
        await connection.authenticate()
        await connection.encrypt()
        print("paired with the PC", flush=True)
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
    with contextlib.suppress(asyncio.TimeoutError):
        await asyncio.wait_for(client.shutdown(), 3)


class Raw(bytes):
    """An answer that Bumble has no words for."""


class Adapter(Controller):
    """Bumble's pretend adapter is one for Low Energy only, and says so. Sending files needs the older kind of Bluetooth: this one knows that, too,
    as far as Linux asks for it. around: [(address, what kind of device, name)], found when somebody looks around."""

    # What Linux wants to know when it switches an adapter on, and the shortest answer that is right (the first byte says: fine)
    ANSWERS = {0x0C25: b"\0\x60\0", 0x0C38: b"\0\x01", 0x0C39: b"\0\x01\x33\x8b\x9e", 0x0C1B: b"\0\0\x08\x12\0", 0x0C46: b"\0\0", 0x0C58: b"\0\0", 0x0C5A: b"\0\0",
               0x0C12: b"\0\0\0", 0x0C0D: b"\0\0\0\0\0", 0x080E: b"\0\0\0"}
    FINE = {0x0402, 0x0C05, 0x0C16, 0x0C18, 0x0C1C, 0x0C26, 0x0C3A, 0x0C43, 0x0C45, 0x0C47, 0x0C52, 0x0C5B, 0x080F}
    WITH_HANDLE = {0x080D, 0x0C37, 0x0C28}                   # these say again for which connection

    def __init__(self, *args, around=(), **more):
        super().__init__(*args, **more)
        bits = hci.LmpFeatureMask
        self.lmp_features = (self.lmp_features & ~bits.BR_EDR_NOT_SUPPORTED) | bits.ENCRYPTION | bits.EXTENDED_INQUIRY_RESPONSE | bits.SECURE_SIMPLE_PAIRING_CONTROLLER_SUPPORT | \
            bits.RSSI_WITH_INQUIRY_RESULTS
        self.acl_data_packet_length, self.around, self.looking = 1021, around, None

    def event(self, code, data):
        self.send_hci_packet(Raw(bytes([4, code, len(data)]) + data))

    def on_hci_command(self, command):
        code = command.op_code
        said = self.ANSWERS.get(code) or (b"\0" if code in self.FINE else b"\0" + bytes(command)[4:6] if code in self.WITH_HANDLE else None)
        if said is None:
            return super().on_hci_command(command)
        self.event(0x0E, b"\x01" + struct.pack("<H", code) + said)
        return None

    def on_hci_reject_connection_request_command(self, command):
        self._send_hci_command_status(0, command.op_code)
        self.send_lmp_packet(command.bd_addr, lmp.LmpNotAccepted(lmp.Opcode.LMP_HOST_CONNECTION_REQ, command.reason))
        self.on_classic_connection_complete(command.bd_addr, command.reason)

    def on_hci_change_connection_packet_type_command(self, command):
        self._send_hci_command_status(0, command.op_code)
        self.event(0x1D, struct.pack("<BHH", 0, command.connection_handle, command.packet_type))

    def on_hci_read_remote_version_information_command(self, command):
        self._send_hci_command_status(0, command.op_code)
        self.event(0x0C, struct.pack("<BHBHH", 0, command.connection_handle, 9, 0xFFFF, 0))

    def on_hci_authentication_requested_command(self, command):
        """Do the two know each other already? Only if the host has no key they pair (Bumble's own would do it every time)."""
        connection = self.find_classic_connection_by_handle(command.connection_handle)
        self._send_hci_command_status(0 if connection else 2, command.op_code)
        if connection:
            connection.ssp_state = type(connection.ssp_state)()
            connection.ssp_state.is_initiator = True
            self.send_hci_packet(hci.HCI_Link_Key_Request_Event(bd_addr=connection.peer_address))

    def on_lmp_packet(self, sender_address, packet):
        if isinstance(packet, lmp.LmpIoCapabilityReq) and (connection := self.classic_connections.get(sender_address)):
            connection.ssp_state = type(connection.ssp_state)()      # the other one wants to pair, perhaps again
        super().on_lmp_packet(sender_address, packet)

    def on_hci_set_connection_encryption_command(self, command):
        """2 is AES-CCM, which belongs to the kind of keys that these two make. With anything less Linux hangs up."""
        connection = self.find_classic_connection_by_handle(command.connection_handle)
        self._send_hci_command_status(0 if connection else 2, command.op_code)
        if connection:
            on = 2 if command.encryption_enable else 0
            self.encrypted(connection.peer_address, on)
            self.link.find_classic_controller(connection.peer_address).encrypted(self.public_address, on)

    def encrypted(self, address, on):
        self.send_hci_packet(hci.HCI_Encryption_Change_Event(status=0, connection_handle=self.classic_connections[address].handle, encryption_enabled=on))

    def on_hci_inquiry_command(self, command):
        """Somebody looks around. The others answer after a moment, as in life: Linux takes no answer that comes before it has sat down to listen."""
        self._send_hci_command_status(0, command.op_code)
        later = asyncio.get_running_loop().call_later
        self.looking = [later(4, self.event, 0x01, b"\0")]
        for n, (address, kind, name) in enumerate(self.around):
            words = bytes([len(name) + 1, 9]) + name.encode()
            self.looking.append(later(.8 + n / 2, self.event, 0x2F, b"\x01" + bytes(hci.Address(address, hci.Address.PUBLIC_DEVICE_ADDRESS)) + b"\x01\0" + kind.to_bytes(3, "little") +
                                      b"\0\0" + struct.pack("b", -48) + words.ljust(240, b"\0")))

    def on_hci_inquiry_cancel_command(self, command):
        for timer in self.looking or ():
            timer.cancel()
        self.event(0x0E, b"\x01" + struct.pack("<H", command.op_code) + b"\0")


class Yes(PairingDelegate):
    async def compare_numbers(self, number, digits):
        print(f"code {number:0{digits}}", flush=True)
        return True


async def phone(air, name, address, folder):
    os.makedirs(folder, exist_ok=True)
    chip = Adapter(name, link=air, public_address=address)
    dev = Device(name=name, host=Host(chip, AsyncPipeSink(chip)))
    dev.classic_enabled = dev.classic_ssp_enabled = dev.classic_accept_any = True
    dev.le_enabled = False
    dev.class_of_device = KIND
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
            except (Exception, asyncio.CancelledError) as err:  # noqa: BLE001 - it ends up in the test's log. (Cancelled: the PC has hung up)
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
    line = next(iter(one.connections.values()))
    print("encrypted:", line.is_encrypted, "| keys kept:", bool((await one.keystore.get(str(two.public_address))) and (await two.keystore.get(str(one.public_address)))))
    await line.disconnect()
    await asyncio.wait_for(send(one, two.public_address, folder + "/Grüße.bin"), 20)      # without a question: they know each other


if __name__ == "__main__":
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        asyncio.run(alone(d))
