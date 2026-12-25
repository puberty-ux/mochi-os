#!/usr/bin/python3
"""A Bluetooth adapter for the PC, and a pair of headphones in range of it.  buds.py FOLDER_WITH_BUMBLE

The kernel's /dev/vhci is an adapter without hardware: what BlueZ sends to it ends up here, in the virtual radio of
Bumble (Google, Apache-2.0, https://google.github.io/bumble). The headphones are a second Bumble device in the same
air. Everything above, BlueZ first of all, is real."""

import asyncio
import sys

sys.path.insert(0, sys.argv[1])
from bumble.controller import Controller  # noqa: E402
from bumble.core import AdvertisingData, PhysicalTransport  # noqa: E402
from bumble.device import Device  # noqa: E402
from bumble.hci import Address, LeFeatureMask  # noqa: E402
from bumble.host import Host  # noqa: E402
from bumble.link import LocalLink  # noqa: E402
from bumble.pairing import PairingConfig  # noqa: E402
from bumble.profiles.battery_service import BatteryService  # noqa: E402
from bumble.transport import open_transport  # noqa: E402
from bumble.transport.common import AsyncPipeSink  # noqa: E402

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


async def main():
    air = Air()
    kernel = await open_transport("vhci")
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
    print("in range", flush=True)
    await asyncio.get_running_loop().create_future()


asyncio.run(main())
