"""Clean-room MC7 bytecode disassembler.

Decodes verified SIMATIC S7 MC7 instructions into readable STL/AWL mnemonics
with graceful fallback (``// UNKNOWN_MC7: <hex>``) for unmapped opcodes so
disassembly never crashes.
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
    if operand.startswith(("#", "S5T#", "T#", "W#", "DW#", "B#", "L#", "P#")):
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
# Verified real STEP 7 V5.x MC7 opcode tables (clean-room)
# ---------------------------------------------------------------------------

# 2-byte fixed standalone instructions
_FIXED_2BYTE: dict[int, tuple[str, str]] = {
    0x0000: ("NOP", "0"),
    0xFFFF: ("NOP", "1"),
    0x6500: ("BE", ""),
    0x6501: ("BEU", ""),
    0x0500: ("BEC", ""),
    0xBA00: ("A(", ""),
    0xB800: ("O(", ""),
    0xBF00: (")", ""),
    0xFB00: ("O", ""),
    0x681C: ("CLR", ""),
    0x681D: ("SET", ""),
    0x681E: ("ITD", ""),
    0x682C: ("SAVE", ""),
    0x682D: ("NOT", ""),
    0x682E: ("PUSH", ""),
    0xFB7C: ("TAR2", ""),
    0xFE0B: ("LAR1", "AR2"),
    # Integer math & comparisons
    0x7900: ("+I", ""),
    0x5900: ("-I", ""),
    0x6001: ("MOD", ""),
    0x6004: ("*I", ""),
    0x7002: ("TAK", ""),
    0x2180: ("==I", ""),
    0x21A0: (">=I", ""),
    0x21C0: ("<=I", ""),
    # 32-bit DINT comparisons
    0x3920: (">D", ""),
    0x3940: ("<D", ""),
    0x3960: ("<>D", ""),
    0x3980: ("==D", ""),
    0x39A0: (">=D", ""),
    0x39C0: ("<=D", ""),
    # Real math, functions & comparisons
    0x6003: ("+R", ""),
    0x6007: ("*R", ""),
    0x600B: ("-R", ""),
    0x600F: ("/R", ""),
    0x6010: ("ITD", ""),
    0x6011: ("DTR", ""),
    0x6012: ("RND", ""),
    0x6013: ("SQRT", ""),
    0x6019: ("LN", ""),
    0x601A: ("ABS", ""),
    0x601B: ("ATAN", ""),
    0x3120: (">R", ""),
    0x3140: (">=R", ""),
    0x3160: ("<R", ""),
    0x3180: ("==R", ""),
    0x31C0: ("<=R", ""),
}

# 4-byte local temp, parameter & FB/DB addressing
_LOCAL_AND_PARAM_4BYTE: dict[int, tuple[str, str]] = {
    0x7E51: ("L", "DIB"),
    0x7E52: ("L", "DIW"),
    0x7E53: ("L", "DID"),
    0x7E55: ("T", "DIB"),
    0x7E56: ("T", "DIW"),
    0x7E57: ("T", "DID"),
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
    0xFB79: ("OPN", "DI"),
    0xFE6B: ("LAR2", "LD"),
    0xFE6F: ("TAR2", "LD"),
}

# 4-byte relative jumps
_JUMP_4BYTE: dict[int, str] = {
    0x700B: "JU",
    0xFFB8: "JCN",
    0xFFF8: "JC",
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

        # 2. 4-byte Load 16-bit integer immediate: 0x3003 <int16>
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

        # 3. 4-byte Load S5TIME: 0x300C <s5time16>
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

        # 4. 6-byte Load 32-bit IEEE-754 real: 0x3801 <float32>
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

        # 5. 6-byte Load 32-bit immediate: 0x3803 <imm32>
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

        # 5b. 6-byte Load IEC TIME constant: 0x3809 <i32_be ms>
        if word == 0x3809 and pos + 6 <= length:
            ms = struct.unpack_from(">i", bytecode, pos + 2)[0]
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 6],
                    mnemonic="L",
                    operand=f"T#{ms}ms",
                )
            )
            decoded += 1
            pos += 6
            continue

        # 5c. 6-byte Load AR1 with 32-bit pointer: 0xFE03 <ptr32_be>
        if word == 0xFE03 and pos + 6 <= length:
            ptr = struct.unpack_from(">I", bytecode, pos + 2)[0]
            area = (ptr >> 24) & 0xFF
            byte_addr = (ptr & 0x00FFFFFF) >> 3
            bit_addr = ptr & 0x7
            area_map = {
                0x81: "I",
                0x82: "Q",
                0x83: "M",
                0x84: "DBX",
                0x85: "DIX",
                0x86: "L",
                0x87: "V",
            }
            area_name = area_map.get(area)
            operand = f"P#{area_name} {byte_addr}.{bit_addr}" if area_name else f"P#{byte_addr}.{bit_addr}"
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 6],
                    mnemonic="LAR1",
                    operand=operand,
                )
            )
            decoded += 1
            pos += 6
            continue

        # 5d. 4-byte Load 16-bit WORD hex constant: 0x3007 <u16_be>
        if word == 0x3007 and pos + 4 <= length:
            u16 = struct.unpack_from(">H", bytecode, pos + 2)[0]
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 4],
                    mnemonic="L",
                    operand=f"W#16#{u16:04X}",
                )
            )
            decoded += 1
            pos += 4
            continue

        # 5e. 2-byte Load 8-bit immediate: 0x28xx -> L <u8>
        if hi == 0x28:
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 2],
                    mnemonic="L",
                    operand=str(lo),
                )
            )
            decoded += 1
            pos += 2
            continue

        # 6. 4-byte local temp & parameter addressing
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

        # 6b. 4-byte Jump List (JL): 0x7009 <entry_count_u16_be>
        if word == 0x7009 and pos + 4 <= length:
            count = struct.unpack_from(">H", bytecode, pos + 2)[0]
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 4],
                    mnemonic="JL",
                    operand=str(count),
                )
            )
            decoded += 1
            pos += 4
            continue

        # 7. 4-byte relative jumps (JU / JCN)
        if word in _JUMP_4BYTE and pos + 4 <= length:
            mnemonic = _JUMP_4BYTE[word]
            rel = struct.unpack_from(">h", bytecode, pos + 2)[0]
            target = max(0, pos + 4 + rel)
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 4],
                    mnemonic=mnemonic,
                    operand=f"M{target:04X}",
                )
            )
            decoded += 1
            pos += 4
            continue

        # 8. 4-byte extended/local/instance bit ops:
        #    0x0010..0x0017 (A I), 0x4150..0x4157 (= DIX), 0x4160..0x4167 (= L),
        #    0x0050..0x0057 (A DIX), 0x0060..0x0067 / 0x00E0..0x00E7 (A L)
        if (
            (0x0010 <= word <= 0x0017)
            or (0x4150 <= word <= 0x4157)
            or (0x4160 <= word <= 0x4167)
            or (0x0050 <= word <= 0x0057)
            or (0x0060 <= word <= 0x0067)
            or (0x00E0 <= word <= 0x00E7)
        ) and pos + 4 <= length:
            byte_addr = struct.unpack_from(">H", bytecode, pos + 2)[0]
            bit = word & 0x07
            is_assign = (0x4150 <= word <= 0x4167)
            if 0x0010 <= word <= 0x0017:
                area = "I"
            elif (word & 0x00F0) == 0x0050:
                area = "DIX"
            else:
                area = "L"
            mnemonic = "=" if is_assign else "A"
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 4],
                    mnemonic=mnemonic,
                    operand=f"{area} {byte_addr}.{bit}",
                )
            )
            decoded += 1
            pos += 4
            continue

        # 9. 4-byte FB instance data bit ops: 0x7958..0x795F (A DI), 0x79D8..0x79DF (= DI)
        if ((0x7958 <= word <= 0x795F) or (0x79D8 <= word <= 0x79DF)) and pos + 4 <= length:
            byte_addr = struct.unpack_from(">H", bytecode, pos + 2)[0]
            bit = word & 0x07
            mnemonic = "=" if (word & 0x0080) else "A"
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 4],
                    mnemonic=mnemonic,
                    operand=f"DIX {byte_addr}.{bit}",
                )
            )
            decoded += 1
            pos += 4
            continue

        # 10. 4-byte extended bit logic: 0xFB80..0xFB8F (A/O), 0xFB90..0xFB9F (AN/ON)
        if (0xFB80 <= word <= 0xFB9F) and pos + 4 <= length:
            byte_addr = struct.unpack_from(">H", bytecode, pos + 2)[0]
            bit = word & 0x07
            is_neg = bool(word & 0x0010)
            is_or = bool(word & 0x0008)
            mnemonic = ("ON" if is_neg else "O") if is_or else ("AN" if is_neg else "A")
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 4],
                    mnemonic=mnemonic,
                    operand=f"L {byte_addr}.{bit}",
                )
            )
            decoded += 1
            pos += 4
            continue

        # 11. 2-byte BLD <n>: 0x10 <n>
        if hi == 0x10:
            instructions.append(
                Instruction(offset=pos, raw=bytecode[pos : pos + 2], mnemonic="BLD", operand=str(lo))
            )
            decoded += 1
            pos += 2
            continue

        # 12. 2-byte CALL FC <n> (0x3D <n>) with optional 0x700B <words> parameter block
        if hi == 0x3D:
            if (
                pos + 6 <= length
                and struct.unpack_from(">H", bytecode, pos + 2)[0] == 0x700B
            ):
                words = struct.unpack_from(">H", bytecode, pos + 4)[0]
                skip_bytes = max(0, (words - 2) * 2)
                if pos + 6 + skip_bytes <= length:
                    instructions.append(
                        Instruction(
                            offset=pos,
                            raw=bytecode[pos : pos + 6 + skip_bytes],
                            mnemonic="CALL",
                            operand=f"FC {lo}",
                        )
                    )
                    decoded += 1
                    pos += 6 + skip_bytes
                    continue
            instructions.append(
                Instruction(offset=pos, raw=bytecode[pos : pos + 2], mnemonic="CALL", operand=f"FC {lo}")
            )
            decoded += 1
            pos += 2
            continue

        if hi == 0x75:
            instructions.append(
                Instruction(offset=pos, raw=bytecode[pos : pos + 2], mnemonic="UC", operand=f"FB {lo}")
            )
            decoded += 1
            pos += 2
            continue

        # 13. 2-byte L/T MB/MW: L MB (0x42), T MB (0x0B), L MW (0x12), T MW (0x13 / 0x1B)
        if hi in (0x0B, 0x12, 0x13, 0x1B, 0x42):
            mnemonic = "L" if hi in (0x12, 0x42) else "T"
            area = "MW" if hi in (0x12, 0x13, 0x1B) else "MB"
            instructions.append(
                Instruction(offset=pos, raw=bytecode[pos : pos + 2], mnemonic=mnemonic, operand=f"{area} {lo}")
            )
            decoded += 1
            pos += 2
            continue

        # 13b. 2-byte counter ops: CU C <n> (0x6C <n>), CD C <n> (0x7C <n>)
        if hi in (0x6C, 0x7C):
            mnemonic = "CU" if hi == 0x6C else "CD"
            instructions.append(
                Instruction(offset=pos, raw=bytecode[pos : pos + 2], mnemonic=mnemonic, operand=f"C {lo}")
            )
            decoded += 1
            pos += 2
            continue

        # 14. 2-byte timer ops: SP T <n> (0x14), SD T <n> (0x1C), SE T <n> (0x1D), A T <n> (0xF8 / 0xFC)
        if hi in (0x14, 0x1C, 0x1D, 0xF8, 0xFC):
            mnemonic = {0x14: "SP", 0x1C: "SD", 0x1D: "SE", 0xF8: "A", 0xFC: "A"}[hi]
            instructions.append(
                Instruction(offset=pos, raw=bytecode[pos : pos + 2], mnemonic=mnemonic, operand=f"T {lo}")
            )
            decoded += 1
            pos += 2
            continue

        # 15. 2-byte M-area bit logic (0x80..0xB7, 0x98..0x9F, 0xD8..0xDF)
        if 0x80 <= hi <= 0x87:
            mnemonic = "A"
            operand = f"M {lo}.{hi & 0x07}"
        elif 0x88 <= hi <= 0x8F:
            mnemonic = "O"
            operand = f"M {lo}.{hi & 0x07}"
        elif 0x90 <= hi <= 0x97:
            mnemonic = "S"
            operand = f"M {lo}.{hi & 0x07}"
        elif 0x98 <= hi <= 0x9F:
            mnemonic = "="
            operand = f"M {lo}.{hi & 0x07}"
        elif 0xA0 <= hi <= 0xA7:
            mnemonic = "AN"
            operand = f"M {lo}.{hi & 0x07}"
        elif 0xA8 <= hi <= 0xAF:
            mnemonic = "ON"
            operand = f"M {lo}.{hi & 0x07}"
        elif 0xB0 <= hi <= 0xB7:
            mnemonic = "R"
            operand = f"M {lo}.{hi & 0x07}"
        elif 0xD8 <= hi <= 0xDF:
            mnemonic = "="
            operand = f"M {lo}.{hi & 0x07}"
        # 16. 2-byte I/Q-area bit logic (lo < 0x80 -> I, lo >= 0x80 -> Q)
        elif 0xC0 <= hi <= 0xC7:
            mnemonic = "A"
            area = "Q" if lo >= 0x80 else "I"
            operand = f"{area} {lo & 0x7F}.{hi & 0x07}"
        elif 0xC8 <= hi <= 0xCF:
            mnemonic = "O"
            area = "Q" if lo >= 0x80 else "I"
            operand = f"{area} {lo & 0x7F}.{hi & 0x07}"
        elif 0xD0 <= hi <= 0xD7:
            mnemonic = "S"
            area = "Q" if lo >= 0x80 else "I"
            operand = f"{area} {lo & 0x7F}.{hi & 0x07}"
        elif 0xE0 <= hi <= 0xE7:
            mnemonic = "AN"
            area = "Q" if lo >= 0x80 else "I"
            operand = f"{area} {lo & 0x7F}.{hi & 0x07}"
        elif 0xE8 <= hi <= 0xEF:
            mnemonic = "ON"
            area = "Q" if lo >= 0x80 else "I"
            operand = f"{area} {lo & 0x7F}.{hi & 0x07}"
        elif 0xF0 <= hi <= 0xF7:
            mnemonic = "R"
            area = "Q" if lo >= 0x80 else "I"
            operand = f"{area} {lo & 0x7F}.{hi & 0x07}"
        else:
            mnemonic = ""
            operand = ""

        if mnemonic:
            instructions.append(
                Instruction(
                    offset=pos,
                    raw=bytecode[pos : pos + 2],
                    mnemonic=mnemonic,
                    operand=operand,
                )
            )
            decoded += 1
            pos += 2
            continue

        # 17. Unknown opcode fallback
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
