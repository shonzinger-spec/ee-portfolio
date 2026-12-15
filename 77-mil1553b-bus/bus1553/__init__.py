"""bus1553 - MIL-STD-1553B-style data link layer simulator.

Bus Controller (BC) scheduling cyclic messages, Remote Terminals (RT)
answering with sensor payloads, passive Bus Monitor (BM) logging.
Manchester II bi-phase encoding, odd parity, response-timeout fault
injection.  Simulated textbook protocol - no avionics hardware, no
compliance claim.
"""

from .manchester import (ManchesterError, decode_bits, encode_bits)
from .word import (SYNC_CMD, SYNC_DATA, ParityError, SyncError,
                   check_parity, decode_word, encode_word, pack_cmd,
                   parity_bit, unpack_cmd)
from .bus import BM, BC, Bus, RT

__all__ = ["BM", "BC", "Bus", "RT", "ManchesterError", "ParityError",
           "SYNC_CMD", "SYNC_DATA", "SyncError", "check_parity",
           "decode_bits", "decode_word", "encode_bits", "encode_word",
           "pack_cmd", "parity_bit", "unpack_cmd"]
