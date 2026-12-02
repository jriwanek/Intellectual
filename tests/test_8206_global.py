# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.dram820x import Intel8206Cascade
from emulator.devices.ecc8206 import Intel8206


def test_8206_16_bit_matrix_matches_table6_syndromes():
    dev = Intel8206(data_bits=16)
    cascade = Intel8206Cascade(chip_count=2)
    zero = dev.generate_check_bits(0)
    assert zero == 0x03
    for bit in range(16):
        syndrome = dev.generate_check_bits(1 << bit) ^ zero
        assert syndrome == cascade.data_bit_syndrome(bit)


def test_8206_80_bit_generation_matches_documented_single_bit_syndromes():
    cascade = Intel8206Cascade(chip_count=5)
    words = [0] * 5
    for global_bit in range(80):
        words[global_bit // 16] = 1 << (global_bit % 16)
        assert cascade.aggregate_syndrome(words, cascade.generate_system_check_bits(words)) == 0
        assert cascade.generate_system_check_bits(words) ^ 0x03 == cascade.data_bit_syndrome(
            global_bit
        )
        words[global_bit // 16] = 0


def test_8206_aggregate_check_widths():
    for chips, width in ((2, 7), (3, 8), (4, 8), (5, 8)):
        cascade = Intel8206Cascade(chip_count=chips)
        assert cascade.system_check_bits == width
        assert cascade.generate_system_check_bits([0] * chips) == 0x03


def test_8206_aggregate_single_bit_correction_uses_generated_check_word():
    cascade = Intel8206Cascade(chip_count=5)
    words = (0x1234, 0x5678, 0x9ABC, 0xDEF0, 0x1357)
    checks = cascade.generate_system_check_bits(words)
    bad = list(words)
    bad[4] ^= 1 << 7
    syndrome = cascade.aggregate_syndrome(tuple(bad), checks)
    corrected, decoded = cascade.correct_global_data(tuple(bad), syndrome)
    assert decoded == 71
    assert corrected == words
