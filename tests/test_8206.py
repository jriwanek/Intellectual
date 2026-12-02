# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.ecc8206 import Intel8206


def test_8206_16_bit_full_write_and_clean_read():
    dev = Intel8206(data_bits=16)
    data, check = dev.write(0xA55A)
    assert data == 0xA55A
    assert check == dev.generate_check_bits(0xA55A)
    result = dev.read(data, check)
    assert result.data == data
    assert not result.error
    assert not result.correctable


def test_8206_corrects_single_data_bit():
    dev = Intel8206(data_bits=16)
    data, check = dev.write(0x1234)
    result = dev.read(data ^ (1 << 7), check)
    assert result.error
    assert result.correctable
    assert result.corrected
    assert result.data == data
    assert result.error_bit == 7


def test_8206_table5_matrix_corrects_every_data_bit():
    dev = Intel8206(data_bits=16)
    data, check = dev.write(0x1234)
    for bit in range(16):
        result = dev.read(data ^ (1 << bit), check)
        assert result.error
        assert result.correctable
        assert result.corrected
        assert result.data == data
        assert result.error_bit == bit


def test_8206_check_bit_error_is_reported_without_data_change_when_unambiguous():
    dev = Intel8206(data_bits=16)
    data, check = dev.write(0x1234)
    for bit in (0, 1, 2, 5):
        result = dev.read(data, check ^ (1 << bit))
        assert result.error
        assert not result.corrected
        assert result.data == data


def test_8206_detects_double_bit_error_without_correction():
    dev = Intel8206(data_bits=16)
    data, check = dev.write(0x1234)
    result = dev.read(data ^ 0x0005, check)
    assert result.error
    assert not result.correctable
    assert not result.corrected
    assert result.data == (data ^ 0x0005)


def test_8206_check_only_mode_reports_but_does_not_correct():
    dev = Intel8206(data_bits=16)
    data, check = dev.write(0x55AA)
    result = dev.read(data ^ 0x0100, check, correct=False)
    assert result.error and result.correctable
    assert not result.corrected
    assert result.data == (data ^ 0x0100)


def test_8206_write_zero_and_read_modify_write():
    dev = Intel8206(data_bits=16)
    zero, zero_check = dev.write(0xFFFF, write_zero=True)
    assert zero == 0
    assert dev.read(zero, zero_check).data == 0
    old, old_check = dev.write(0xABCD)
    written, check, _ = dev.read_modify_write(old, old_check, 0x1256, byte_marks=(False, True))
    assert written == 0xAB56
    assert dev.read(written, check).data == written


def test_8206_strobe_and_state_round_trip():
    dev = Intel8206(data_bits=8)
    data, check = dev.write(0x5A)
    dev.latch_read_inputs(data ^ 0x01, check)
    dev.set_controls(correct=True)
    result = dev.evaluate_latched_read()
    assert result.data == data
    state = dev.save_state()
    other = Intel8206(data_bits=8)
    other.load_state(state)
    assert other.latched_syndrome == dev.latched_syndrome
    assert other.corrected_data == dev.corrected_data


def test_8206_documented_variant_timing_and_cascade_xor_levels():
    dev = Intel8206(data_bits=16)
    assert dev.detection_delay_ns == 42
    assert dev.correction_delay_ns == 67
    assert dev.timing_parameters(chip_count=2, xor_delay_ns=10) == {
        "detection_ns": 42,
        "correction_ns": 67,
        "xor_levels": 0,
        "external_xor_ns": 0,
    }
    assert dev.timing_parameters(chip_count=3, xor_delay_ns=4)["detection_ns"] == 46
    assert dev.timing_parameters(chip_count=5, xor_delay_ns=4)["correction_ns"] == 75


def test_8206_1_documented_timing_variant_round_trip():
    dev = Intel8206(data_bits=8, variant="8206-1")
    assert dev.detection_delay_ns == 35
    assert dev.correction_delay_ns == 55
    state = dev.save_state()
    other = Intel8206(data_bits=8, variant="8206-1")
    other.load_state(state)
    assert other.variant == "8206-1"


def test_8206_table6_global_syndrome_decoder_covers_all_80_data_bits():
    from emulator.devices.dram820x import Intel8206Cascade

    cascade = Intel8206Cascade(data_bits=16, chip_count=5)
    syndromes = [cascade.data_bit_syndrome(bit) for bit in range(80)]
    assert len(set(syndromes)) == 80
    assert cascade.decode_syndrome(0x37) == 21
    assert cascade.decode_syndrome(0x01) == "CB0"
    assert cascade.decode_syndrome(0x03) == "D"


def test_8206_table6_global_syndrome_correction_selects_correct_chip_and_bit():
    from emulator.devices.dram820x import Intel8206Cascade

    cascade = Intel8206Cascade(data_bits=16, chip_count=5)
    words = (0x1111, 0x2222, 0x3333, 0x4444, 0x5555)
    corrupted = list(words)
    corrupted[4] ^= 1 << 15
    syndrome = cascade.data_bit_syndrome(79)
    corrected, decoded = cascade.correct_global_data(corrupted, syndrome)
    assert decoded == 79
    assert corrected == words
