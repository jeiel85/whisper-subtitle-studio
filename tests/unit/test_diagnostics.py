from whisper_subtitle.diagnostics.system import collect


def test_diagnostics_collects_hardware_safe_fields() -> None:
    result = collect()
    assert "physical_memory_bytes" in result
    assert isinstance(result["gpus"], list)
