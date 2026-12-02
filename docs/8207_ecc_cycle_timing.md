# Intel 8207 / 8206 ECC Cycle Timing

The 8206 September 1987 timing data gives a maximum 67 ns correction-path propagation boundary for the standard device. Intel's 80286 hardware documentation describes the 8207 ECC interface as using an additional wait state for the documented ECC-protected memory path.

| Boundary | Value | Model |
| --- | --- | --- |
| 8206 maximum correction propagation | 67 ns | Exposed as `ecc_delay_ns` |
| Documented ECC bus contribution | 1 wait state | `access_wait_states()` |
| Clock conversion | ceil(67 ns / clock period) | `ecc_wait_states_for_clock()` |

## 80286 processor-interface topology

Intel's 80286 Hardware Reference Manual, Figure 4-14, documents four fast-cycle 8207 arrangements: synchronous-status, asynchronous-status, synchronous-command, and asynchronous-command. The standalone model exposes these as `configure_interface()` modes and records whether the documented address latch is required. In the documented single-port synchronous-status arrangement the latch is not required; dual-port operation and the other arrangements retain the latch boundary.

| Mode | Interface | Single-port address latch |
| --- | --- | --- |
| synchronous_status | Status | Not required |
| asynchronous_status | Status | Required |
| synchronous_command | Command | Required |
| asynchronous_command | Command | Required |

The clock-conversion helper does not replace the documented one-wait-state 8207 interface. It provides a reusable timing boundary for future CPU/bus integrations without assuming a processor clock in the standalone memory device.

Target-specific synchronous 8207/80286 waveforms remain deferred until a documented hardware configuration is selected.

The 8202 controller boundary also exposes Intel's documented Advanced Read mode: REFRQ/ALE is repurposed for the 8085 ALE/status interface, so external transparent refresh requests are not accepted in that mode.
