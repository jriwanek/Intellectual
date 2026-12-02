# Intel 8291A Addressing and Auxiliary Commands

This reference documents the logical behavior implemented by Intellectual. It distinguishes documented protocol behavior from electrical and target-specific timing that remains outside the model.

## Addressing modes

| Mode | Address Mode Register | Address 0 | Address 1 | CPU intervention |
| --- | --- | --- | --- | --- |
| Talk only | 80h | not used | not used | none for address recognition |
| Listen only | 40h | not used | not used | none for address recognition |
| Mode 1 | 01h | major primary T/L address | minor primary T/L address | none |
| Mode 2 | 02h | primary | secondary | none; both bytes are recognized internally |
| Mode 3 | 03h | major primary | minor primary | secondary address is passed through for validation |

## Mode 2

A matching primary address places the device in a pending secondary-address state. The following secondary address must match Address 1 and the talk/listen role before the corresponding interface function becomes addressed.

## Mode 3

A matching major or minor primary address starts a secondary-address transaction. The received secondary byte is placed in the Command Pass Through register and an APT condition is raised. The host must issue VSCMD: 07h rejects the secondary address; 0Fh accepts it. While waiting, the logical model records RFD holdoff.

## Auxiliary Mode Register

| Control | Encoding | Implemented logical action |
| --- | --- | --- |
| Execute command | 000CCCCC | Execute auxiliary command |
| Internal counter | 001FFFFF | Preset stored timing-counter value |
| Auxiliary Register A | 100AAAAA | Store hidden feature-enable bits |
| Auxiliary Register B | 101BBBBB | Store hidden feature-enable bits |
| Parallel-poll local command | 011UP3P2P1P0 | Enable/disable and select parallel-poll response line |

## Auxiliary commands

| Code | Command | Logical behavior |
| --- | --- | --- |
| 00h | Immediate PON | Return to power-on state |
| 01h | Clear parallel-poll flag | Clear IST flag |
| 02h | Chip reset | Initialize the device state |
| 03h | Finish handshake | Release modeled RFD holdoff |
| 04h | Trigger | Generate the local GET/trigger event |
| 05h | Set RTL | Return to local operation unless LLO applies |
| 06h | Send EOI | Arm EOI for the next transmitted byte |
| 07h | Invalid VSCMD | Reject pending Mode-3 secondary command |
| 09h | Set parallel-poll flag | Set IST flag |
| 0Dh | Clear RTL | Return to local operation |
| 0Fh | Valid VSCMD | Accept pending Mode-3 secondary command |

## Fidelity boundary

The implementation intentionally does not claim exact IEEE-488 electrical timing, open-collector transceiver behavior, or the 8292's internal 8041 firmware state machine. Those remain separate work items.

## Sources

- Intel 8291/8291A documentation and iSBX 488 hardware reference.
- Intel MCS-48 manual, 8291 addressing, command-pass-through, and auxiliary-command sections.
