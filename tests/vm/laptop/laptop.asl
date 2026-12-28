// What makes a virtual PC a laptop: a battery, a power supply, a screen with a brightness, and its keys.
// The kernel's own drivers find them, so UPower, logind and the desktop on top of them are the real thing.
//
// The test says what happens by writing a thousand times one of these numbers to the battery's "alarm" (the kernel
// hands it on to _BTP, tells everybody that something changed, and asks again):
//     echo $((101042 * 1000)) > /sys/class/power_supply/BAT0/alarm        42%, on battery
//   101000 + percent   on battery       102000 + percent   charging       103100   full, plugged in
//   104001, 104002     the keys for brighter and darker
//   104003, 104004     the lid is closed, and opened
DefinitionBlock ("laptop.aml", "SSDT", 2, "MOCHI", "LAPTOP", 0x00000001)
{
    External (\_SB.PCI0.S10, DeviceObj)          // the graphics card's place in QEMU's standard PC

    Scope (\_SB)
    {
        Name (PLUG, 1)                           // is the power supply plugged in?
        Name (LEVL, 78)                          // percent
        Name (MODE, 2)                           // as _BST wants it: 1 discharging, 2 charging, 0 neither
        Name (OPEN, 1)                           // is the lid open?

        Device (LID0)
        {
            Name (_HID, EisaId ("PNP0C0D"))
            Method (_LID) { Return (OPEN) }
        }

        Device (AC0)
        {
            Name (_HID, "ACPI0003")
            Name (_PCL, Package () { \_SB })
            Method (_PSR) { Return (PLUG) }
            Method (_STA) { Return (0x0F) }
        }

        Device (BAT0)
        {
            Name (_HID, EisaId ("PNP0C0A"))
            Name (_UID, 0)
            Name (_PCL, Package () { \_SB })
            Method (_STA) { Return (0x1F) }
            Method (_BIF)
            {
                Return (Package () { 0, 50000, 50000, 1, 11400, 5000, 2500, 100, 100,
                                     "Pretend", "1", "LION", "MOCHI" })
            }
            Method (_BST)
            {
                Local0 = Package () { 0, 0, 0, 11400 }
                Local0 [0] = MODE
                If (MODE) { Local0 [1] = 10000 }              // 10 W
                Local0 [2] = LEVL * 500                       // of 50000 mWh
                Return (Local0)
            }
            Method (_BTP, 1, Serialized)
            {
                If (Arg0 < 100000) { Return () }              // the kernel's own warning level, at the start
                Local1 = Arg0 / 1000 - 100
                If (Local1 == 4)
                {
                    If (Arg0 == 104001) { Notify (\_SB.PCI0.S10.LCD0, 0x86) }
                    If (Arg0 == 104002) { Notify (\_SB.PCI0.S10.LCD0, 0x87) }
                    If (Arg0 >= 104003)
                    {
                        OPEN = Arg0 - 104003
                        Notify (\_SB.LID0, 0x80)
                    }
                    Return ()
                }
                LEVL = Arg0 % 1000
                If (Local1 == 1) { PLUG = 0 } Else { PLUG = 1 }
                If (Local1 == 3) { MODE = 0 } Else { MODE = Local1 }
                Notify (\_SB.AC0, 0x80)
                Notify (\_SB.BAT0, 0x80)
            }
        }
    }

    // Whoever opens the lid wakes the laptop, so after sleeping it is open.
    Method (\_WAK, 1)
    {
        \_SB.OPEN = 1
        Notify (\_SB.LID0, 0x80)
        Return (Package () { 0, 0 })
    }

    Scope (\_SB.PCI0.S10)
    {
        // No driver of a virtual graphics card asks the firmware for a brightness, so what comes of this is only the keys.
        // The brightness itself is a chip on a pretend bus: see laptop.sh.
        Method (_DOS, 1) { }
        Method (_DOD) { Return (Package () { 0x80010400 }) }
        Device (LCD0)
        {
            Name (_ADR, 0x0400)
            Name (BRGT, 80)
            Method (_BCL)
            {
                Return (Package () { 100, 50, 0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100 })
            }
            Method (_BCM, 1) { BRGT = Arg0 }
            Method (_BQC) { Return (BRGT) }
        }
    }
}
