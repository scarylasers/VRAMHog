from gpu_monitor.process_reader import parse_instance


def test_well_formed_instance():
    name = "pid_2292_luid_0x00000000_0x00289c46_phys_0"
    assert parse_instance(name) == (2292, 0x289C46)


def test_second_gpu_luid():
    name = "pid_21244_luid_0x00000000_0x0025bc3c_phys_0"
    assert parse_instance(name) == (21244, 0x25BC3C)


def test_uppercase_hex():
    name = "pid_5_luid_0x00000000_0x0025BC3C_phys_0"
    assert parse_instance(name) == (5, 0x25BC3C)


def test_malformed_returns_none():
    assert parse_instance("not a counter instance") is None
    assert parse_instance("") is None
    assert parse_instance("pid_abc_luid_0x0_0x0") is None
