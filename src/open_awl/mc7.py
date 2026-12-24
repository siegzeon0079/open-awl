"""Clean-room MC7 bytecode disassembler.

Decodes a core subset of SIMATIC S7 MC7 instructions into readable STL/AWL
mnemonics with graceful fallback (``// UNKNOWN_MC7: <hex>``) for unmapped
opcodes so disassembly never crashes.
"""

from __future__ import annotations

from dataclasses import dataclass
import struct
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .symbols import SymbolTable


@dataclass(frozen=True)
class Instruction:
    """A single disassembled MC7 instruction."""

    offset: int
    raw: bytes
    mnemonic: str
    operand: str = ""
    known: bool = True

    def format(self, symbols: "SymbolTable | None" = None) -> str:
        """Render the instruction as an AWL/STL line."""
        if not self.known:
            return f"// UNKNOWN_MC7: {self.raw.hex().upper()}"
        if not self.operand:
            return self.mnemonic
        operand = self.operand
        if symbols is not None:
            operand = _substitute_operand(operand, symbols)
        return f"{self.mnemonic:<6s} {operand}"


def _substitute_operand(operand: str, symbols: "SymbolTable") -> str:
    # Skip immediates and literals (numbers, S5T#, P#, etc.)
    if operand.startswith(("#", "S5T#", "T#", "W#", "DW#", "B#", "L#")):
        return operand
    if operand[0:1].isdigit() or operand.startswith(("-", "+")):
        return operand
    entry = symbols.lookup_address(operand)
    if entry and entry.symbol:
        return f'"{entry.symbol}"'
    return operand


@dataclass
class DisassemblyResult:
    """Disassembly output with decoded vs. unknown coverage metrics."""

    instructions: list[Instruction]
    decoded_count: int
    unknown_count: int

    @property
    def total_count(self) -> int:
        return self.decoded_count + self.unknown_count

    @property
    def coverage(self) -> float:
        total = self.total_count
        if total == 0:
            return 1.0
        return self.decoded_count / total

    def to_awl_lines(self, symbols: "SymbolTable | None" = None) -> list[str]:
        return [inst.format(symbols) for inst in self.instructions]


# ---------------------------------------------------------------------------
# Clean-room MC7 opcode tables
# ---------------------------------------------------------------------------

# 2-byte fixed standalone instructions
_FIXED_2BYTE: dict[int, tuple[str, str]] = {
    0x0000: ("NOP", "0"),
    0x6500: ("BE", ""),
    0x6501: ("BEU", ""),
    0x0500: ("BEC", ""),
    0x1000: ("SET", ""),
    0x1001: ("CLR", ""),
    0x1002: ("NOT", ""),
    0xBA00: ("A(", ""),
    0xB800: ("O(", ""),
    0xBF00: (")", ""),
    # Integer math
    0x7900: ("+I", ""),
    0x7901: ("-I", ""),
    0x7902: ("*I", ""),
    0x7903: ("/I", ""),
    0x5900: ("-I", ""),
    0x6001: ("MOD", ""),
    # Integer comparisons
    0x7000: ("==I", ""),
    0x7001: ("<>I", ""),
    0x7002: ("TAK", ""),
    0x7003: ("<I", ""),
    0x7004: (">=I", ""),
    0x7005: ("<=I", ""),
    0x2180: ("==I", ""),
    0x21A0: (">=I", ""),
    0x21C0: ("<=I", ""),
    # Real math & comparisons (verified S7 MC7)
    0x6003: ("+R", ""),
    0x6007: ("*R", ""),
    0x600B: ("-R", ""),
    0x600F: ("/R", ""),
    0x3120: (">R", ""),
    0x3160: ("<R", ""),
    0x7B00: ("+R", ""),
    0x7B01: ("-R", ""),
    0x7B02: ("*R", ""),
    0x7B03: ("/R", ""),
    # Stack / control / display (verified S7 MC7)
    0x681C: ("SAVE", ""),
    0x681D: ("SET", ""),
    0xFFFF: ("NOP", "1"),
}

# 2-byte bit-address instructions: (opcode_hi, byte_addr_and_bit_lo)
# In this clean-room table, byte_offset = operand >> 3, bit = operand & 0x7.
_BIT_AREA_OPCODES: dict[int, tuple[str, str]] = {
    0x80: ("A", "I"),
    0x81: ("A", "Q"),
    0x82: ("A", "M"),
    0x88: ("AN", "I"),
    0x89: ("AN", "Q"),
    0x8A: ("AN", "M"),
    0x90: ("O", "I"),
    0x91: ("O", "Q"),
    0x92: ("O", "M"),
    0x98: ("ON", "I"),
    0x99: ("ON", "Q"),
    0x9A: ("ON", "M"),
    0xA0: ("X", "I"),
    0xA1: ("X", "Q"),
    0xA2: ("X", "M"),
    0xA8: ("XN", "I"),
    0xA9: ("XN", "Q"),
    0xAA: ("XN", "M"),
    0xE0: ("=", "I"),
    0xE1: ("=", "Q"),
    0xE2: ("=", "M"),
    0xE8: ("S", "I"),
    0xE9: ("S", "Q"),
    0xEA: ("S", "M"),
    0xF0: ("R", "I"),
    0xF1: ("R", "Q"),
    0xF2: ("R", "M"),
    0xC0: ("FP", "M"),
    0xC1: ("FN", "M"),
}

# 2-byte timer/counter instructions: (opcode_hi, index_lo)
_TIMER_COUNTER_OPCODES: dict[int, tuple[str, str]] = {
    0x20: ("SD", "T"),
    0x21: ("SE", "T"),
    0x22: ("SS", "T"),
    0x23: ("SF", "T"),
    0x24: ("SP", "T"),
    0x25: ("FR", "T"),
    0x28: ("CU", "C"),
    0x29: ("CD", "C"),
    0x2A: ("FR", "C"),
}

# 2-byte Load/Transfer byte-addressed memory operands: (opcode_hi, byte_addr_lo)
_LOAD_TRANSFER_AREA: dict[int, tuple[str, str]] = {
    0x40: ("L", "IB"),
    0x41: ("L", "IW"),
    0x42: ("L", "ID"),
    0x43: ("L", "QB"),
    0x44: ("L", "QW"),
    0x45: ("L", "QD"),
    0x46: ("L", "MB"),
    0x47: ("L", "MW"),
    0x48: ("L", "MD"),
    0x49: ("L", "DBB"),
    0x4A: ("L", "DBW"),
    0x4B: ("L", "DBD"),
    0x50: ("T", "IB"),
    0x51: ("T", "IW"),
    0x52: ("T", "ID"),
    0x53: ("T", "QB"),
    0x54: ("T", "QW"),
    0x55: ("T", "QD"),
    0x56: ("T", "MB"),
    0x57: ("T", "MW"),
    0x58: ("T", "MD"),
    0x59: ("T", "DBB"),
    0x5A: ("T", "DBW"),
    0x5B: ("T", "DBD"),
}

# 4-byte local temp & parameter addressing (verified S7 MC7)
_LOCAL_AND_PARAM_4BYTE: dict[int, tuple[str, str]] = {
    0x7E61: ("L", "LB"),
    0x7E62: ("L", "LW"),
    0x7E63: ("L", "LD"),
    0x7E65: ("T", "LB"),
    0x7E66: ("T", "LW"),
    0x7E67: ("T", "LD"),
    0xFBC2: ("L", "P#W"),
    0xFBC3: ("L", "P#D"),
    0xFBC6: ("T", "P#W"),
    0xFBC7: ("T", "P#D"),
}

# 4-byte control-flow & block-call instructions: (opcode_word, mnemonic, mode)
_CALL_AND_JUMP_4BYTE: dict[int, tuple[str, str]] = {
    0xFB00: ("JU", "rel"),
    0xFB01: ("JC", "rel"),
    0xFB02: ("JCN", "rel"),
    0x700B: ("JU", "rel"),
    0xFFB8: ("JCN", "rel"),
    0xFB10: ("CALL", "FC"),
    0xFB11: ("CALL", "FB"),
    0xFB12: ("UC", "FC"),
    0xFB13: ("CC", "FC"),
}

# S5TIME timebase multipliers in milliseconds (2-bit code)
_S5T_TIMEBASE_MS: dict[int, int] = {
    0: 10,
    1: 100,
    2: 1000,
    3: 10000,
}


def format_s5time(word: int) -> str:
    """Decode a 16-bit BCD S5TIME word into an S5T# literal."""
    base_code = (word >> 12) & 0x03
    d2 = (word >> 8) & 0x0F
    d1 = (word >> 4) & 0x0F
    d0 = word & 0x0F
    if d2 > 9 or d1 > 9 or d0 > 9:
        return f"W#16#{word:04X}"
    value = d2 * 100 + d1 * 10 + d0
    total_ms = value * _S5T_TIMEBASE_MS[base_code]
    if total_ms == 0:
        return "S5T#0MS"
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    seconds, ms = divmod(rem, 1000)
    parts: list[str] = []
    if hours:
        parts.append(f"{hours}H")
    if minutes:
        parts.append(f"{minutes}M")
    if seconds:
        parts.append(f"{seconds}S")
    if ms:
        parts.append(f"{ms}MS")
    return "S5T#" + "".join(parts)


def _format_bit_operand(area: str, arg: int) -> str:
    byte_addr = arg >> 3
    bit_addr = arg & 0x07
    return f"{area} {byte_addr}.{bit_addr}"


def disassemble(bytecode: bytes) -> DisassemblyResult:
    """Disassemble MC7 bytecode into a DisassemblyResult without raising on unknown opcodes."""
    instructions: list[Instruction] = []
    decoded = 0
    unknown = 0
    pos = 0
    length = len(bytecode)

    while pos < length:
        if pos + 2 > length:
            raw = bytecode[pos : pos + 1]
            instructions.append(Instruction(offset=pos, raw=raw, mnemonic="", known=False))
            unknown += 1
            pos += 1
            continue

        word = struct.unpack_from(">H", bytecode, pos)[0]
        hi = (word >> 8) & 0xFF
        lo = word & 0xFF

        # 1. Fixed 2-byte instructions
        if word in _FIXED_2BYTE:
            mnemonic, operand = _FIXED_2BYTE[word]
            instructions.append(
                Instruction(offset=pos, raw=bytecode[pos : pos + 2], mnemonic=mnemonic, operand=operand)
            )
            decoded += 1
            pos += 2
            continue

        # 1a. Real S7 MC7 4-byte Load 16-bit integer immediate: 0x3003 <int16>
        if word == 0x3003 and pos + 4 <= length:
            imm16 = struct.unpack_from(">h", bytecode, pos + 2)[0]
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 4],
                    mnemonic="L",
                    operand=str(imm16),
                )
            )
            decoded += 1
            pos += 4
            continue

        # 1b. Real S7 MC7 4-byte Load S5TIME: 0x300C <s5time16>
        if word == 0x300C and pos + 4 <= length:
            s5word = struct.unpack_from(">H", bytecode, pos + 2)[0]
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 4],
                    mnemonic="L",
                    operand=format_s5time(s5word),
                )
            )
            decoded += 1
            pos += 4
            continue

        # 1c. Real S7 MC7 6-byte Load 32-bit IEEE-754 real: 0x3801 <float32>
        if word == 0x3801 and pos + 6 <= length:
            fval = struct.unpack_from(">f", bytecode, pos + 2)[0]
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 6],
                    mnemonic="L",
                    operand=f"{fval:g}",
                )
            )
            decoded += 1
            pos += 6
            continue

        # 1d. Real S7 MC7 6-byte Load 32-bit immediate: 0x3803 <imm32>
        if word == 0x3803 and pos + 6 <= length:
            imm32 = struct.unpack_from(">I", bytecode, pos + 2)[0]
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 6],
                    mnemonic="L",
                    operand=f"DW#16#{imm32:08X}",
                )
            )
            decoded += 1
            pos += 6
            continue

        # 1e. Real S7 MC7 4-byte local temp & parameter addressing
        if word in _LOCAL_AND_PARAM_4BYTE and pos + 4 <= length:
            mnemonic, area = _LOCAL_AND_PARAM_4BYTE[word]
            offset_val = struct.unpack_from(">H", bytecode, pos + 2)[0]
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 4],
                    mnemonic=mnemonic,
                    operand=f"{area} {offset_val}",
                )
            )
            decoded += 1
            pos += 4
            continue

        # 1f. Real S7 MC7 BLD <n>: 0x10 <n>
        if hi == 0x10:
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 2],
                    mnemonic="BLD",
                    operand=str(lo),
                )
            )
            decoded += 1
            pos += 2
            continue

        # 1g. Real S7 MC7 CALL FC <n>: 0x3D <n>
        if hi == 0x3D:
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 2],
                    mnemonic="CALL",
                    operand=f"FC {lo}",
                )
            )
            decoded += 1
            pos += 2
            continue

        # 1h. Real S7 MC7 4-byte = L <byte>.0: 0x4160 <byte>
        if word == 0x4160 and pos + 4 <= length:
            byte_addr = struct.unpack_from(">H", bytecode, pos + 2)[0]
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 4],
                    mnemonic="=",
                    operand=f"L {byte_addr}.0",
                )
            )
            decoded += 1
            pos += 4
            continue

        # 1i. Real S7 MC7 timer SD T <n> (0x1C <n>) and A T <n> (0xF8 <n>)
        if hi == 0x1C:
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 2],
                    mnemonic="SD",
                    operand=f"T {lo}",
                )
            )
            decoded += 1
            pos += 2
            continue

        if hi == 0xF8:
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 2],
                    mnemonic="A",
                    operand=f"T {lo}",
                )
            )
            decoded += 1
            pos += 2
            continue

        # 2. Load 8-bit immediate: 0x30 <imm8>
        if hi == 0x30:
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 2],
                    mnemonic="L",
                    operand=f"B#16#{lo:02X}",
                )
            )
            decoded += 1
            pos += 2
            continue

        # 3. Load 16-bit immediate: 0x3800 <imm16>
        if word == 0x3800 and pos + 4 <= length:
            imm16 = struct.unpack_from(">H", bytecode, pos + 2)[0]
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 4],
                    mnemonic="L",
                    operand=f"W#16#{imm16:04X}",
                )
            )
            decoded += 1
            pos += 4
            continue

        # 4. Load 32-bit immediate: 0x3C00 <imm32>
        if word == 0x3C00 and pos + 6 <= length:
            imm32 = struct.unpack_from(">I", bytecode, pos + 2)[0]
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 6],
                    mnemonic="L",
                    operand=f"DW#16#{imm32:08X}",
                )
            )
            decoded += 1
            pos += 6
            continue

        # 5. Load S5TIME immediate: 0x3900 <s5time16>
        if word == 0x3900 and pos + 4 <= length:
            s5word = struct.unpack_from(">H", bytecode, pos + 2)[0]
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 4],
                    mnemonic="L",
                    operand=format_s5time(s5word),
                )
            )
            decoded += 1
            pos += 4
            continue

        # 6. 4-byte control flow & block calls
        if word in _CALL_AND_JUMP_4BYTE and pos + 4 <= length:
            mnemonic, mode = _CALL_AND_JUMP_4BYTE[word]
            arg = struct.unpack_from(">h" if mode == "rel" else ">H", bytecode, pos + 2)[0]
            if mode == "rel":
                operand = f"M{max(0, pos + 4 + arg):04X}"
            else:
                operand = f"{mode} {arg}"
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 4],
                    mnemonic=mnemonic,
                    operand=operand,
                )
            )
            decoded += 1
            pos += 4
            continue

        # 7. 2-byte bit logic instructions
        if hi in _BIT_AREA_OPCODES:
            mnemonic, area = _BIT_AREA_OPCODES[hi]
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 2],
                    mnemonic=mnemonic,
                    operand=_format_bit_operand(area, lo),
                )
            )
            decoded += 1
            pos += 2
            continue

        # 8. 2-byte timer/counter instructions
        if hi in _TIMER_COUNTER_OPCODES:
            mnemonic, area = _TIMER_COUNTER_OPCODES[hi]
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 2],
                    mnemonic=mnemonic,
                    operand=f"{area} {lo}",
                )
            )
            decoded += 1
            pos += 2
            continue

        # 9. 2-byte load/transfer memory operand instructions
        if hi in _LOAD_TRANSFER_AREA:
            mnemonic, area = _LOAD_TRANSFER_AREA[hi]
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 2],
                    mnemonic=mnemonic,
                    operand=f"{area} {lo}",
                )
            )
            decoded += 1
            pos += 2
            continue

        # 10. Unknown opcode fallback
        instructions.append(
            Instruction(offset=pos, raw=bytecode[pos : pos + 2], mnemonic="", known=False)
        )
        unknown += 1
        pos += 2

    return DisassemblyResult(
        instructions=instructions,
        decoded_count=decoded,
        unknown_count=unknown,
    )
