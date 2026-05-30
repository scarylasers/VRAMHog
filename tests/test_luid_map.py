from gpu_monitor.gpu_map import build_luid_map

NAMES = ["NVIDIA GeForce RTX 4080 SUPER", "NVIDIA GeForce GTX 1660 Ti"]


def test_matches_by_description():
    adapters = [
        ("NVIDIA GeForce RTX 4080 SUPER", 0x289C46),
        ("NVIDIA GeForce GTX 1660 Ti", 0x25BC3C),
    ]
    assert build_luid_map(NAMES, adapters=adapters) == {0x289C46: 0, 0x25BC3C: 1}


def test_ignores_stale_and_unmatched_entries():
    adapters = [
        ("NVIDIA GeForce RTX 4080 SUPER", 0x289C46),
        ("Microsoft Basic Render Driver", 0x111111),
        ("NVIDIA GeForce GTX 1660 Ti", 0x25BC3C),
    ]
    result = build_luid_map(NAMES, adapters=adapters)
    assert result == {0x289C46: 0, 0x25BC3C: 1}
    assert 0x111111 not in result


def test_substring_tolerance():
    # registry description is a substring of the NVML name -> matches
    adapters = [("geforce rtx 4080 super", 0xAAAA)]
    assert build_luid_map(["NVIDIA GeForce RTX 4080 SUPER"], adapters=adapters) == {
        0xAAAA: 0
    }
    # NVML name is a substring of a longer registry description -> also matches
    adapters2 = [("NVIDIA GeForce RTX 4080 SUPER (rev a1)", 0xBBBB)]
    assert build_luid_map(["NVIDIA GeForce RTX 4080 SUPER"], adapters=adapters2) == {
        0xBBBB: 0
    }


def test_empty_inputs():
    assert build_luid_map([], adapters=[]) == {}
    assert build_luid_map(NAMES, adapters=[]) == {}
