# Portability

The emulator core is intended to run on any supported Python 3.12+ host where
the optional GUI dependencies are available.

Defined binary formats do not depend on the host machine's native byte order.
Integer packing uses explicit byte order, and byte-oriented formats contain no
multi-byte integer representation.

Machine execution uses Python integers and byte sequences rather than C native
struct layouts or host-endian memory casts. Consequently an x86 little-endian
host and a hypothetical big-endian Python host use the same architectural
representation.

Project state is deterministic JSON + Base64. Legacy pickle loading remains
for compatibility, but pickle should not be treated as a portable archival
format across arbitrary Python versions.
