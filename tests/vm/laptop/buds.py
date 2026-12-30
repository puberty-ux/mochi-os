#!/usr/bin/python3
"""A Bluetooth adapter for the PC, and a pair of headphones in range of it.  buds.py FOLDER_WITH_BUMBLE [more] [phone]

The kernel's /dev/vhci is an adapter without hardware: what BlueZ sends to it ends up here, in the virtual radio of
Bumble (Google, Apache-2.0, https://google.github.io/bumble). The headphones are a second Bumble device in the same
air. Everything above, BlueZ first of all, is real.

With "more" there are two others, as strict as real ones can be: a speaker with a small screen (both have to show the same
code: it prints its own as "code 123456") and a keyboard (the PC shows a code that has to be typed on it: that is what the
test writes into /tmp/laptop/typed). With "phone" there is a phone that sends and takes files (phone.py)."""

import asyncio
import logging
import os
import sys

sys.path.insert(0, sys.argv[1])
from bumble.controller import Controller  # noqa: E402
from bumble.core import AdvertisingData, PhysicalTransport  # noqa: E402
from bumble.device import Device  # noqa: E402
from bumble.hci import Address, LeFeatureMask  # noqa: E402
from bumble.host import Host  # noqa: E402
from bumble.link import LocalLink  # noqa: E402
from bumble.pairing import PairingConfig, PairingDelegate  # noqa: E402
from bumble.profiles.battery_service import BatteryService  # noqa: E402
from bumble.transport import open_transport  # noqa: E402
from bumble.transport.common import AsyncPipeSink  # noqa: E402
from phone import KIND, Adapter, orders, phone  # noqa: E402

NAME, LOOKS = "Mochi Buds", 0x0943            # the number says: headphones that sit in the ear


class Air(LocalLink):
    """Bumble's air, with one correction: what an adapter sends over a connection comes from the address that it made the
    connection with. (Bumble 0.0.236 always writes its random address on it. BlueZ uses the other one, and everything after
    the first hello was lost: no pairing.)"""

    def send_acl_data(self, sender_controller, destination_address, transport, data):
        link = sender_controller.le_connections.get(destination_address) if transport == PhysicalTransport.LE else None
        there = self.find_le_controller(destination_address) if link else None
        if there is None:
            super().send_acl_data(sender_controller, destination_address, transport, data)
        else:
            asyncio.get_running_loop().call_soon(there.on_link_acl_data, link.self_address, transport, data)


class Screen(PairingDelegate):
    async def compare_numbers(self, number, digits):
        print(f"code {number:0{digits}}", flush=True)
        return True


class Keys(PairingDelegate):
    async def get_number(self):
        print("waits for a code", flush=True)
        while not os.path.exists("/tmp/laptop/typed"):
            await asyncio.sleep(.2)
        with open("/tmp/laptop/typed", encoding="utf-8") as fh:
            return int(fh.read())


async def another(air, name, looks, end, delegate):
    """One more device in the air, that wants a code before it is paired."""
    chip = Controller(name, link=air)
    dev = Device(name=name, address=Address(f"C0:98:E5:00:00:{end:02}", Address.RANDOM_DEVICE_ADDRESS), host=Host(chip, AsyncPipeSink(chip)))
    dev.pairing_config_factory = lambda _connection: PairingConfig(sc=True, mitm=True, bonding=True, delegate=delegate)
    dev.add_service(BatteryService(lambda _connection: 55))
    dev.advertising_data = bytes(AdvertisingData([(AdvertisingData.FLAGS, bytes([6])), (AdvertisingData.COMPLETE_LOCAL_NAME, name.encode()),
                                                  (AdvertisingData.APPEARANCE, looks.to_bytes(2, "little"))]))
    await dev.power_on()
    await dev.start_advertising(auto_restart=True)
    return dev


async def main():
    if "phone" in sys.argv:
        logging.basicConfig(filename="/tmp/laptop/radio.log", level=logging.DEBUG, format="%(relativeCreated)d %(name)s %(message)s")
    air = Air()
    kernel = await open_transport("vhci")
    with_phone = "phone" in sys.argv
    if with_phone:                               # it knows the older kind of Bluetooth, too
        adapter = Adapter("PC", host_source=kernel.source, host_sink=kernel.sink, link=air, public_address="C0:98:E5:00:00:01", around=[("C0:98:E5:00:00:05", KIND, "Mochi Phone")])
    else:
        adapter = Controller("PC", host_source=kernel.source, host_sink=kernel.sink, link=air, public_address="C0:98:E5:00:00:01")
    # Bumble's adapter claims two newer abilities, but announces a connection the old way. The kernel waits for the announcement
    # that goes with them, 20 seconds at every connection. Without those claims it doesn't.
    adapter.le_features &= ~(LeFeatureMask.LL_PRIVACY | LeFeatureMask.LE_EXTENDED_ADVERTISING)
    # A "random" address, as most earbuds have one: that is what they call in this air, and both sides count with it.
    chip = Controller("Buds", link=air)
    buds = Device(name=NAME, address=Address("C0:98:E5:00:00:02", Address.RANDOM_DEVICE_ADDRESS), host=Host(chip, AsyncPipeSink(chip)))
    buds.pairing_config_factory = lambda _connection: PairingConfig(sc=True, mitm=False, bonding=True)
    buds.add_service(BatteryService(lambda _connection: 80))
    buds.advertising_data = bytes(AdvertisingData([
        (AdvertisingData.FLAGS, bytes([6])), (AdvertisingData.COMPLETE_LOCAL_NAME, NAME.encode()),
        (AdvertisingData.APPEARANCE, LOOKS.to_bytes(2, "little")),
        (AdvertisingData.INCOMPLETE_LIST_OF_16_BIT_SERVICE_CLASS_UUIDS, bytes.fromhex("0f18"))]))
    buds.on("connection", lambda connection: print("connected:", connection, flush=True))
    buds.on("disconnection", lambda *_: print("gone", flush=True))
    await buds.power_on()
    await buds.start_advertising(auto_restart=True)
    kinds = PairingDelegate.IoCapability
    more = [await another(air, "Mochi Speaker", 0x0841, 3, Screen(kinds.DISPLAY_OUTPUT_AND_YES_NO_INPUT)),
            await another(air, "Mochi Keys", 0x03C1, 4, Keys(kinds.KEYBOARD_INPUT_ONLY))] if "more" in sys.argv else []
    if with_phone:
        more.append(await phone(air, "Mochi Phone", "C0:98:E5:00:00:05", "/tmp/laptop/phone"))
        todo = asyncio.create_task(orders(more[-1], "C0:98:E5:00:00:01", "/tmp/laptop/phone-send"))
        todo.add_done_callback(lambda _t: print("the phone takes no more orders", flush=True))
    print("in range", *(d.name for d in more), flush=True)
    await asyncio.get_running_loop().create_future()


asyncio.run(main())
